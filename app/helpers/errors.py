"""Errors the page can understand. They always look like
{"error": {"code": "...", "message": "...", "fields": {}}}

The page translates by code. The message is plain English for developers. Neither ever contains
technical details or anything the tailor typed.
"""

import logging

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from postgrest.exceptions import APIError
from starlette.exceptions import HTTPException
from storage3.utils import StorageException
from supabase_auth.errors import AuthError, AuthRetryableError

log = logging.getLogger("tailortalk")


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, fields: dict[str, str] | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or {}


def error_response(error: AppError) -> JSONResponse:
    body = {"code": error.code, "message": error.message, "fields": error.fields}
    return JSONResponse({"error": body}, status_code=error.status)


def not_logged_in() -> AppError:
    return AppError(401, "not_logged_in", "Please log in.")


def not_found() -> AppError:
    """Also for another tailor's record, so that nobody learns that it exists."""
    return AppError(404, "not_found", "This record was not found.")


def service_unavailable() -> AppError:
    return AppError(503, "service_unavailable", "The service cannot be reached. Try again soon.")


def server_error() -> AppError:
    return AppError(500, "server_error", "Something went wrong. Please try again.")


# Supabase login error code -> (status, our code, message)
AUTH_ERRORS = {
    "invalid_credentials": (401, "wrong_login", "The email or password is wrong."),
    "email_not_confirmed": (403, "email_not_confirmed", "Open the link in the email we sent you."),
    "user_already_exists": (409, "email_taken", "This email already has an account."),
    "email_exists": (409, "email_taken", "This email already has an account."),
    "weak_password": (422, "weak_password", "Choose a stronger password."),
    "same_password": (422, "same_password", "Choose a password you have not used before."),
    "email_address_invalid": (422, "invalid_email", "This email address is not valid."),
    "email_address_not_authorized": (
        403, "email_not_allowed", "Emails cannot be sent to this address yet."),
    "signup_disabled": (403, "signup_closed", "New accounts are closed."),
    "over_request_rate_limit": (429, "too_many_requests", "Too many tries. Wait a little."),
    "over_email_send_rate_limit": (429, "too_many_requests", "Too many tries. Wait a little."),
}


def from_auth_error(error: AuthError) -> AppError:
    if error.code in AUTH_ERRORS:
        return AppError(*AUTH_ERRORS[error.code])
    if isinstance(error, AuthRetryableError):
        return service_unavailable()
    if getattr(error, "status", None) == 429:
        return AppError(*AUTH_ERRORS["over_request_rate_limit"])
    log.error("login service error code=%s status=%s", error.code, getattr(error, "status", None))
    return server_error()


def from_database_error(error: APIError) -> AppError:
    code = str(error.code or "")
    if code in ("PGRST301", "PGRST302", "PGRST303"):  # the login token was refused
        return not_logged_in()
    if code.startswith("PT") and code[2:].isdigit():  # raised on purpose by our SQL functions
        # Only our own short codes, such as "order_not_found", are passed on.
        return AppError(int(code[2:]), str(error.details), "The record could not be used.")
    log.error("database error code=%s", code)
    return server_error()


def add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(request: Request, error: AppError):
        return error_response(error)

    @app.exception_handler(AuthError)
    def auth_error(request: Request, error: AuthError):
        return error_response(from_auth_error(error))

    @app.exception_handler(APIError)
    def database_error(request: Request, error: APIError):
        return error_response(from_database_error(error))

    @app.exception_handler(StorageException)
    def storage_error(request: Request, error: StorageException):
        log.error("photo storage error code=%s status=%s", getattr(error, "code", None),
                  getattr(error, "status", None))
        return error_response(service_unavailable())

    @app.exception_handler(httpx.RequestError)
    def network_error(request: Request, error: httpx.RequestError):
        return error_response(service_unavailable())

    @app.exception_handler(RequestValidationError)
    def bad_input(request: Request, error: RequestValidationError):
        # Name the wrong fields, but never repeat what was typed.
        fields = {
            ".".join(str(part) for part in problem["loc"][1:]) or "body": problem["type"]
            for problem in error.errors()
        }
        return error_response(
            AppError(422, "invalid_fields", "Please check the marked fields.", fields)
        )

    @app.exception_handler(HTTPException)
    def http_error(request: Request, error: HTTPException):
        codes = {404: "not_found", 405: "method_not_allowed"}
        return error_response(
            AppError(error.status_code, codes.get(error.status_code, "bad_request"),
                     "This request is not possible.")
        )
