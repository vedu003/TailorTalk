"""Sign up, log in, log out, stay logged in, and reset a forgotten password."""

import contextlib

from fastapi import APIRouter, Request, Response
from supabase_auth.errors import AuthError, AuthRetryableError

from app.core.auth import (
    REFRESH_COOKIE,
    Gateway,
    clear_login_cookies,
    read_token,
    set_login_cookies,
    tailor_id_from,
)
from app.database.models import AuthStatus, ForgotPassword, LogIn, ResetPassword, SignUp
from app.helpers.errors import AppError, error_response, not_logged_in, service_unavailable

router = APIRouter(prefix="/api/auth", tags=["login"])


@router.post("/signup")
def signup(form: SignUp, request: Request, response: Response, gateway: Gateway) -> AuthStatus:
    result = gateway.client().auth.sign_up(
        {"email": form.email, "password": form.password.get_secret_value()}
    )
    if result.session is None:  # "Confirm email" is on in Supabase
        return AuthStatus(status="confirm_email")
    set_login_cookies(request, response, result.session)
    return AuthStatus(status="logged_in")


@router.post("/login")
def login(form: LogIn, request: Request, response: Response, gateway: Gateway) -> AuthStatus:
    limiter = request.app.state.login_limiter
    address = request.client.host if request.client else "unknown"
    limiter.check(address, form.email)
    try:
        result = gateway.client().auth.sign_in_with_password(
            {"email": form.email, "password": form.password.get_secret_value()}
        )
    except AuthError as error:
        if error.code == "invalid_credentials":
            limiter.failed(address, form.email)
        raise
    limiter.succeeded(address, form.email)
    set_login_cookies(request, response, result.session)
    return AuthStatus(status="logged_in")


@router.post("/refresh")
def refresh(request: Request, response: Response, gateway: Gateway):
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise not_logged_in()
    try:
        result = gateway.client().auth.refresh_session(token)
    except AuthRetryableError:
        raise service_unavailable() from None  # keep the cookies: the login may still be good
    except AuthError as error:
        status = getattr(error, "status", None) or 0
        if status == 429 or status >= 500:
            raise
        failed = error_response(not_logged_in())
        clear_login_cookies(failed)
        return failed
    set_login_cookies(request, response, result.session)
    return AuthStatus(status="logged_in")


@router.post("/logout")
def logout(request: Request, response: Response, gateway: Gateway) -> AuthStatus:
    """Always logs out this phone, even if Supabase cannot be reached."""
    clear_login_cookies(response)
    client = gateway.client()
    with contextlib.suppress(AuthError):
        token = read_token(request)
        refresh_token = request.cookies.get(REFRESH_COOKIE)
        try:
            tailor_id_from(gateway, token)
        except AppError:
            # The short-lived token has run out. Get a new one, so the login can be ended.
            token = None
            if refresh_token:
                token = client.auth.refresh_session(refresh_token).session.access_token
        if token:
            client.auth.admin.sign_out(token, "local")
    return AuthStatus(status="logged_out")


@router.post("/forgot-password")
def forgot_password(form: ForgotPassword, gateway: Gateway) -> AuthStatus:
    """Gives the same answer whether or not the email has an account."""
    gateway.client().auth.reset_password_for_email(form.email)
    return AuthStatus(status="email_sent")


@router.post("/reset-password")
def reset_password(form: ResetPassword, response: Response, gateway: Gateway) -> AuthStatus:
    token = form.access_token.get_secret_value()
    try:
        tailor_id_from(gateway, token)
    except AppError as error:
        if error.status != 401:
            raise
        raise AppError(400, "reset_link_expired", "This link has expired. Ask for a new one.") from None
    client = gateway.client()
    client.auth.set_session(token, "")
    client.auth.update_user({"password": form.password.get_secret_value()})
    # Log out every phone, in case someone else knew the old password.
    with contextlib.suppress(AuthError):
        client.auth.admin.sign_out(token, "global")
    clear_login_cookies(response)
    return AuthStatus(status="password_changed")
