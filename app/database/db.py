"""Connections to Supabase.

Every request gets a NEW Supabase client that carries only that tailor's token, so Row Level
Security applies. A client remembers who logged in, so sharing one could show one tailor
another tailor's data.
"""

from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx
from supabase import Client, ClientOptions, create_client

from app.core.config import Settings


class SupabaseGateway:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self._url = settings.supabase_url
        self._key = settings.supabase_publishable_key.get_secret_value()
        # Only the network connections are shared, because opening one is slow. Tokens travel in
        # each request's own headers, and this never stores cookies.
        self._http = httpx.Client(
            transport=transport,
            timeout=15,
            cookies=CookieJar(DefaultCookiePolicy(allowed_domains=[])),
        )
        # Used only to check tokens. It never logs in, and it remembers Supabase's public keys
        # for ten minutes, so that they are not downloaded for every request.
        self._token_checker = self.client()

    def client(self, access_token: str | None = None) -> Client:
        headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
        options = ClientOptions(
            headers=headers,
            persist_session=False,
            auto_refresh_token=False,
            flow_type="implicit",  # email links must also work on another phone or browser
            httpx_client=self._http,
        )
        return create_client(self._url, self._key, options)

    def check_token(self, access_token: str) -> dict:
        """The token's contents, once its signature and expiry are proved. Raises if they are not."""
        return self._token_checker.auth.get_claims(access_token)["claims"]

    def close(self) -> None:
        self._http.close()
