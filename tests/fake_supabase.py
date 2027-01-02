"""A small pretend Supabase that lives in memory, so the tests need no internet.

It answers the same web addresses as the real one, so the real Supabase library is tested too.
"""

import json
import time
import uuid
from datetime import UTC, datetime

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec


class FakeSupabase:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.confirm_email = False
        self.down = False
        self.users = {}           # email -> {"id", "password"}
        self.refresh_tokens = {}  # token -> email
        self.tailors = {}         # id -> row
        self.logouts = []         # scopes asked for
        self.reset_emails = []
        self.key_downloads = 0
        self.orders = []          # rows for the orders list
        self.customers = []       # rows that a search looks through
        self.saves = []           # what was sent to save_order
        self.files = {}           # path in the photo storage -> content
        self.storage_down = False
        self.save_error = None    # (status, code, details) to answer instead

    def transport(self):
        return httpx.MockTransport(self.answer)

    def token(self, user_id, seconds=3600, key=None, **changes):
        claims = {"sub": user_id, "role": "authenticated", "aud": "authenticated",
                  "exp": int(time.time()) + seconds, **changes}
        return jwt.encode(claims, key or self.key, algorithm="ES256", headers={"kid": "k1"})

    def public_key(self):
        public = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(self.key.public_key()))
        return {**public, "kid": "k1", "alg": "ES256"}

    def user_json(self, email):
        now = datetime.now(UTC).isoformat()
        return {"id": self.users[email]["id"], "aud": "authenticated", "email": email,
                "app_metadata": {}, "user_metadata": {}, "created_at": now, "updated_at": now}

    def session_json(self, email):
        refresh = uuid.uuid4().hex
        self.refresh_tokens[refresh] = email
        return {"access_token": self.token(self.users[email]["id"]), "refresh_token": refresh,
                "token_type": "bearer", "expires_in": 3600, "expires_at": int(time.time()) + 3600,
                "user": self.user_json(email)}

    @staticmethod
    def error(status, code):
        return httpx.Response(status, json={"code": code, "message": code},
                              headers={"X-Supabase-Api-Version": "2024-01-01"})

    def signed_in_user(self, request):
        token = request.headers["Authorization"].removeprefix("Bearer ")
        try:
            return jwt.decode(token, self.key.public_key(), ["ES256"], audience="authenticated")["sub"]
        except jwt.InvalidTokenError:
            return None

    def answer_storage(self, request, path):
        """Like the real one with our rules: a tailor reaches only the folder with their own id."""
        if self.storage_down:
            return httpx.Response(500, json={"statusCode": "500", "error": "Internal", "message": "down"})
        user_id = self.signed_in_user(request)
        bucket = "order-photos"
        if path == f"sign/{bucket}":
            answer = [
                {"error": None, "path": one, "signedURL": f"/object/sign/{bucket}/{one}?token=t"}
                if one in self.files and one.split("/")[0] == user_id
                else {"error": "Either the object does not exist or you do not have access to it",
                      "path": one, "signedURL": None}
                for one in json.loads(request.content)["paths"]]
            return httpx.Response(200, json=answer)
        if request.method == "DELETE" and path == bucket:
            mine = [one for one in json.loads(request.content)["prefixes"]
                    if one in self.files and one.split("/")[0] == user_id]
            for one in mine:
                del self.files[one]
            return httpx.Response(200, json=[{"name": one} for one in mine])
        if request.method == "POST":
            name = path.removeprefix(f"{bucket}/")
            assert name.split("/")[0] == user_id, "the storage rules would refuse this"
            assert name not in self.files or request.headers["x-upsert"] == "true"
            boundary = request.headers["Content-Type"].split("boundary=")[1].encode()
            [part] = [one for one in request.content.split(b"--" + boundary) if b'name="file"' in one]
            head, content = part.split(b"\r\n\r\n", 1)
            assert b"image/jpeg" in head  # the bucket accepts nothing else
            self.files[name] = content.removesuffix(b"\r\n")
            return httpx.Response(200, json={"Key": f"{bucket}/{name}", "Id": str(uuid.uuid4())})
        raise AssertionError(f"unexpected storage call: {request.method} {path}")

    def answer(self, request):
        if self.down:
            raise httpx.ConnectError("no network")
        path = request.url.path
        if path.startswith("/storage/v1/object/"):
            return self.answer_storage(request, path.removeprefix("/storage/v1/object/"))
        body = json.loads(request.content) if request.content else {}

        if path == "/auth/v1/.well-known/jwks.json":
            self.key_downloads += 1
            return httpx.Response(200, json={"keys": [self.public_key()]})

        if path == "/auth/v1/signup":
            email = body["email"]
            if email in self.users:
                return self.error(422, "user_already_exists")
            self.users[email] = {"id": str(uuid.uuid4()), "password": body["password"]}
            result = self.user_json(email) if self.confirm_email else self.session_json(email)
            return httpx.Response(200, json=result)

        if path == "/auth/v1/token":
            if request.url.params["grant_type"] == "password":
                user = self.users.get(body["email"])
                if not user or user["password"] != body["password"]:
                    return self.error(400, "invalid_credentials")
                return httpx.Response(200, json=self.session_json(body["email"]))
            email = self.refresh_tokens.pop(body["refresh_token"], None)
            if not email:
                return self.error(400, "refresh_token_not_found")
            return httpx.Response(200, json=self.session_json(email))

        if path == "/auth/v1/recover":
            self.reset_emails.append(body["email"])
            return httpx.Response(200, json={})

        user_id = self.signed_in_user(request)
        if not user_id:
            return self.error(401, "bad_jwt")

        if path == "/auth/v1/logout":
            self.logouts.append(request.url.params["scope"])
            return httpx.Response(204)

        if path == "/auth/v1/user":
            email = next(e for e, user in self.users.items() if user["id"] == user_id)
            if request.method == "PUT":
                self.users[email]["password"] = body["password"]
            return httpx.Response(200, json=self.user_json(email))

        if path == "/rest/v1/tailors":
            if request.method == "POST":
                assert body["id"] == user_id, "Row Level Security would refuse this"
                self.tailors[user_id] = body
                return httpx.Response(201, json=[body])
            row = self.tailors.get(user_id)  # Row Level Security: only the token's own row
            columns = request.url.params["select"].split(",")
            return httpx.Response(200, json=[{c: row[c] for c in columns}] if row else [])

        if path == "/rest/v1/orders" and request.method == "GET":
            if "client_request_id" in request.url.params:  # no order is ever really saved here
                return httpx.Response(200, json=[])
            params = request.url.params
            status = params.get("status", "").removeprefix("eq.")
            found = [o for o in self.orders if not status or o["status"] == status]
            start = int(params.get("offset", 0))
            return httpx.Response(200, json=found[start:start + int(params.get("limit", 1000))])

        if path == "/rest/v1/rpc/search_customers":
            found = [c for c in self.customers if body["p_latin"] and body["p_latin"] in c["name_latin"]
                     or body["p_digits"] and body["p_digits"] in (c["phone"] or "")]
            return httpx.Response(200, json=found)

        if path == "/rest/v1/rpc/save_order":
            if self.save_error:
                status, code, details = self.save_error
                return httpx.Response(status, json={"code": code, "details": details,
                                                    "message": "secret detail", "hint": None})
            self.saves.append(body)
            return httpx.Response(200, json=str(uuid.uuid4()))

        raise AssertionError(f"unexpected call: {request.method} {path}")
