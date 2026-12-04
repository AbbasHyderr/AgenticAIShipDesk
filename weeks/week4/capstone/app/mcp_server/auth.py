"""HTTP bearer auth for Streamable MCP (resource-server role).

Curriculum asks for OAuth with iss validation. In production the MCP server is a
*resource server*: it verifies bearer tokens; an external AS issues them.

This module:
1. Verifies `Authorization: Bearer <token>` against MCP_API_TOKEN (teaching stand-in).
2. Publishes AuthSettings so clients discover issuer + resource metadata.
3. Documents how a real JWT path would validate `iss` (RFC 9207 mix-up mitigation).

Stdio transport is local-subprocess only and does not use HTTP auth.
"""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass

from pathlib import Path

from dotenv import load_dotenv
from pydantic import AnyHttpUrl

for _parent in Path(__file__).resolve().parents:
    if (_parent / "weeks").is_dir() and (_parent / ".env.example").is_file():
        load_dotenv(_parent / ".env")
        break


@dataclass(frozen=True)
class AuthConfig:
    api_token: str
    issuer_url: str
    resource_url: str
    required_scopes: tuple[str, ...] = ("shipment:read",)


def load_auth_config() -> AuthConfig:
    token = os.environ.get("MCP_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "MCP_API_TOKEN is required for HTTP transport. "
            "Set MCP_API_TOKEN in the track-root .env (see .env.example). "
            "Do not ship an unauthenticated HTTP MCP endpoint."
        )
    return AuthConfig(
        api_token=token,
        issuer_url=os.environ.get("MCP_ISSUER_URL", "http://127.0.0.1:8000/oauth").strip(),
        resource_url=os.environ.get(
            "MCP_RESOURCE_URL", "http://127.0.0.1:8000/mcp"
        ).strip(),
    )


def validate_issuer_claim(token_iss: str | None, expected_issuer: str) -> bool:
    """RFC 9207-style iss check (teaching helper for JWT verification).

    A real verifier would decode/verify the JWT signature, then refuse tokens
    whose `iss` does not exactly match the configured authorization server.
    """
    if not token_iss:
        return False
    return token_iss.rstrip("/") == expected_issuer.rstrip("/")


def build_token_verifier(config: AuthConfig):
    """Return an MCP SDK TokenVerifier bound to the static teaching token."""
    from mcp.server.auth.provider import AccessToken, TokenVerifier

    class StaticBearerVerifier:
        async def verify_token(self, token: str) -> AccessToken | None:
            if not secrets.compare_digest(token, config.api_token):
                return None
            # Teaching note: a JWT path would call validate_issuer_claim(payload["iss"], ...)
            return AccessToken(
                token=token,
                client_id="shipment-mcp-client",
                scopes=list(config.required_scopes),
                resource=config.resource_url,
            )

    # Structural Protocol — no explicit subclass required
    verifier: TokenVerifier = StaticBearerVerifier()  # type: ignore[assignment]
    return verifier


def build_auth_settings(config: AuthConfig):
    from mcp.server.auth.settings import AuthSettings

    return AuthSettings(
        issuer_url=AnyHttpUrl(config.issuer_url),
        resource_server_url=AnyHttpUrl(config.resource_url),
        required_scopes=list(config.required_scopes),
        validate_token_resource=True,
    )
