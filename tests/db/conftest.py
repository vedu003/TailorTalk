"""Starts a throwaway Postgres in Docker, runs our migrations in it, and removes it at the end.

It never touches the real Supabase project.
"""

import json
import subprocess
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import dict_row

from app.core.config import Settings
from app.main import create_app
from tests.fake_supabase import FakeSupabase

HERE = Path(__file__).parent
MIGRATIONS = sorted((HERE.parent.parent / "supabase" / "migrations").glob("*.sql"))


def docker(*args):
    return subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def wait_until_ready(url, seconds=40):
    deadline = time.monotonic() + seconds
    while True:
        try:
            psycopg.connect(url, connect_timeout=2).close()
            return
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


class Database:
    def __init__(self, url):
        self.url = url

    @contextmanager
    def admin(self):
        with psycopg.connect(self.url, row_factory=dict_row) as conn:
            yield conn

    @contextmanager
    def as_role(self, role, user_id=None):
        """Act like a request from the app: limited role, plus the tailor's id from the token."""
        with psycopg.connect(self.url, row_factory=dict_row) as conn:
            claims = json.dumps({"sub": str(user_id)}) if user_id else ""
            conn.execute("select set_config('request.jwt.claims', %s, true)", [claims])
            conn.execute(f"set local role {role}")
            yield conn

    def tailor(self, user_id):
        return self.as_role("authenticated", user_id)

    def new_tailor(self, name="Test tailor"):
        user_id = uuid.uuid4()
        with self.admin() as conn:
            conn.execute("insert into auth.users (id) values (%s)", [user_id])
        with self.tailor(user_id) as conn:
            conn.execute("insert into public.tailors (name) values (%s)", [name])
        return user_id


@pytest.fixture(scope="session")
def db():
    container = docker(
        "run", "-d", "--rm", "-e", "POSTGRES_PASSWORD=test", "-p", "127.0.0.1::5432",
        "-p", "127.0.0.1::3000",  # for PostgREST, which shares this container's network
        "--tmpfs", "/var/lib/postgresql/data", "postgres:17", "-c", "fsync=off",
    )
    try:
        port = docker("port", container, "5432/tcp").splitlines()[0].rsplit(":", 1)[1]
        url = f"postgresql://postgres:test@127.0.0.1:{port}/postgres"
        wait_until_ready(url)
        with psycopg.connect(url) as conn:
            for path in [HERE / "supabase_stub.sql", *MIGRATIONS]:
                conn.execute(path.read_text(encoding="utf-8"))
        database = Database(url)
        database.container = container
        yield database
    finally:
        docker("rm", "-f", container)


@pytest.fixture
def tailor_a(db):
    return db.new_tailor("Tailor A")


@pytest.fixture
def tailor_b(db):
    return db.new_tailor("Tailor B")


class SupabaseWithDatabase(FakeSupabase):
    """Pretend login, but the real data service (PostgREST) on a real database."""

    def __init__(self, db):
        super().__init__()
        self.db = db
        self.rest = None  # address of PostgREST
        self.http = httpx.Client()

    def answer(self, request):
        path = request.url.path
        if path.startswith("/rest/v1/"):
            query = request.url.query.decode()
            headers = {k: v for k, v in request.headers.items() if k != "host"}
            answer = self.http.request(
                request.method, f"{self.rest}/{path.removeprefix('/rest/v1/')}?{query}",
                content=request.content, headers=headers,
            )
            return httpx.Response(answer.status_code, content=answer.content,
                                  headers={"content-type": answer.headers.get("content-type", "")})
        response = super().answer(request)
        if path == "/auth/v1/signup" and response.is_success:
            user = self.users[json.loads(request.content)["email"]]
            with self.db.admin() as conn:
                conn.execute("insert into auth.users (id) values (%s)", [user["id"]])
        return response


@pytest.fixture(scope="session")
def live_supabase(db):
    supabase = SupabaseWithDatabase(db)
    container = docker(
        "run", "-d", "--rm", "--network", f"container:{db.container}",
        "-e", "PGRST_DB_URI=postgresql://postgres:test@localhost:5432/postgres",
        "-e", "PGRST_DB_SCHEMAS=public", "-e", "PGRST_DB_ANON_ROLE=anon",
        "-e", "PGRST_JWT_SECRET=" + json.dumps(supabase.public_key()),
        "postgrest/postgrest:v14.1",
    )
    try:
        port = docker("port", db.container, "3000/tcp").splitlines()[0].rsplit(":", 1)[1]
        supabase.rest = f"http://127.0.0.1:{port}"
        deadline = time.monotonic() + 30
        while True:
            try:
                # 401 means it is ready and refuses a visitor who is not logged in.
                if supabase.http.get(f"{supabase.rest}/orders").status_code == 401:
                    break
            except httpx.TransportError:
                pass
            assert time.monotonic() < deadline, docker("logs", container)
            time.sleep(0.2)
        yield supabase
    finally:
        supabase.http.close()
        docker("rm", "-f", container)


@pytest.fixture
def new_shop(live_supabase):
    """Each call signs up a new tailor on their own phone."""
    settings = Settings(_env_file=None, supabase_url="http://supabase.test",
                        supabase_publishable_key="test-key", voice_pipeline="fake")
    app = create_app(settings, live_supabase.transport())

    def make():
        phone = TestClient(app, headers={"X-Requested-With": "TailorTalk"})
        login = {"email": f"{uuid.uuid4().hex}@example.com", "password": "made-up-pass"}
        assert phone.post("/api/auth/signup", json=login).status_code == 200
        assert phone.put("/api/profile", json={"name": "Test tailor"}).status_code == 200
        return phone

    return make
