"""Login cookies, the current tailor, and slowing down password guessing."""

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response
from supabase import Client
from supabase_auth.errors import AuthRetryableError
from supabase_auth.types import Session

from app.database.db import SupabaseGateway
from app.helpers.errors import AppError, not_logged_in, service_unavailable

ACCESS_COOKIE = "tt_access"
REFRESH_COOKIE = "tt_refresh"
ACCESS_PATH = "/api"
REFRESH_PATH = "/api/auth"  # the long-lived token is sent only where it is needed
REFRESH_DAYS = 60


def set_login_cookies(request: Request, response: Response, session: Session) -> None:
    common = {
        "httponly": True,
        "samesite": "lax",
        "secure": request.app.state.settings.cookie_secure,
    }
    response.set_cookie(
        ACCESS_COOKIE, session.access_token, max_age=session.expires_in, path=ACCESS_PATH, **common
    )
    response.set_cookie(
        REFRESH_COOKIE, session.refresh_token, max_age=REFRESH_DAYS * 86400, path=REFRESH_PATH,
        **common,
    )


def clear_login_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path=ACCESS_PATH)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH)


def get_gateway(request: Request) -> SupabaseGateway:
    return request.app.state.gateway


Gateway = Annotated[SupabaseGateway, Depends(get_gateway)]


@dataclass
class Tailor:
    id: uuid.UUID
    db: Client  # sees only this tailor's rows


def read_token(request: Request) -> str | None:
    header = request.headers.get("Authorization")
    if header is not None:  # for a mobile app later
        scheme, _, token = header.partition(" ")
        return token.strip() if scheme.lower() == "bearer" else None
    return request.cookies.get(ACCESS_COOKIE)


def tailor_id_from(gateway: SupabaseGateway, token: str | None) -> uuid.UUID:
    """The tailor's id, taken only from a token that Supabase really signed."""
    if not token:
        raise not_logged_in()
    try:
        claims = gateway.check_token(token)
        if claims.get("role") != "authenticated":
            raise not_logged_in()
        return uuid.UUID(claims["sub"])
    except AuthRetryableError:
        raise service_unavailable() from None
    except Exception:
        # A broken or forged token can fail in many ways inside the library. All mean the same.
        raise not_logged_in() from None


def current_tailor(request: Request, gateway: Gateway) -> Tailor:
    token = read_token(request)
    tailor_id = tailor_id_from(gateway, token)
    return Tailor(id=tailor_id, db=gateway.client(token))


CurrentTailor = Annotated[Tailor, Depends(current_tailor)]


class LoginLimiter:
    """After several wrong passwords, makes that person wait. Kept in memory only."""

    WINDOW_SECONDS = 15 * 60
    PER_EMAIL = 5
    PER_ADDRESS = 50

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._failures: dict[tuple[str, ...], list[float]] = {}

    def _recent(self, key: tuple[str, ...]) -> list[float]:
        start = self._clock() - self.WINDOW_SECONDS
        return [moment for moment in self._failures.get(key, []) if moment > start]

    def check(self, address: str, email: str) -> None:
        with self._lock:
            if (len(self._recent((address, email))) >= self.PER_EMAIL
                    or len(self._recent((address,))) >= self.PER_ADDRESS):
                raise AppError(
                    429, "too_many_logins", "Too many wrong passwords. Try again in 15 minutes."
                )

    def failed(self, address: str, email: str) -> None:
        with self._lock:
            # Forget old entries, so that memory does not keep growing.
            self._failures = {key: left for key in self._failures if (left := self._recent(key))}
            for key in ((address, email), (address,)):
                self._failures.setdefault(key, []).append(self._clock())

    def succeeded(self, address: str, email: str) -> None:
        with self._lock:
            self._failures.pop((address, email), None)
