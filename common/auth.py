import asyncio
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

ISSUER = os.getenv("OIDC_ISSUER", "http://localhost:8081/realms/rsoi")
AUDIENCE = os.getenv("OIDC_AUDIENCE", "flight-api")
JWKS_URL = os.getenv("OIDC_JWKS_URL", f"{ISSUER}/protocol/openid-connect/certs")
ALGORITHM = "RS256"
JWKS_TTL = 300
JWKS_REFRESH_INTERVAL = 5
BEARER_CHALLENGE = {"WWW-Authenticate": "Bearer"}
PUBLIC_PATHS = {"/manage/health", "/api/v1/authorize", "/api/v1/callback"}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AuthenticatedUser:
    username: str
    token: str = field(repr=False)
    expires_at: int

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


class TokenVerifier:
    def __init__(self, issuer: str = ISSUER, audience: str = AUDIENCE, jwks_url: str = JWKS_URL):
        self.issuer = issuer
        self.audience = audience
        self.jwks_url = jwks_url
        self.keys: dict[str, jwt.PyJWK] = {}
        self.expires_at = 0.0
        self.refresh_after = 0.0
        self.lock = asyncio.Lock()

    async def fetch_jwks(self):
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(self.jwks_url)
            response.raise_for_status()
            return response.json()["keys"]

    async def signing_key(self, kid: str):
        now = time.monotonic()
        if now < self.expires_at and kid in self.keys:
            return self.keys[kid].key

        async with self.lock:
            now = time.monotonic()
            # Concurrent misses share one refresh. Unknown kids can trigger rotation,
            # with a cooldown to bound requests made for arbitrary token headers.
            if (now >= self.expires_at or kid not in self.keys) and now >= self.refresh_after:
                refreshing_for_unknown_key = now < self.expires_at
                try:
                    keys = {
                        jwk["kid"]: jwt.PyJWK.from_dict(jwk, algorithm=ALGORITHM)
                        for jwk in await self.fetch_jwks()
                        if jwk.get("kty") == "RSA"
                        and jwk.get("use", "sig") == "sig"
                        and jwk.get("alg", ALGORITHM) == ALGORITHM
                        and jwk.get("kid")
                    }
                except (httpx.HTTPError, jwt.PyJWTError, ValueError, TypeError, KeyError, AttributeError):
                    logger.warning("Could not refresh signing keys from Keycloak")
                    self.refresh_after = time.monotonic() + JWKS_REFRESH_INTERVAL
                else:
                    self.keys = keys
                    self.expires_at = time.monotonic() + JWKS_TTL
                    if refreshing_for_unknown_key or kid not in keys:
                        self.refresh_after = time.monotonic() + JWKS_REFRESH_INTERVAL

            if time.monotonic() < self.expires_at and kid in self.keys:
                return self.keys[kid].key
            raise jwt.InvalidTokenError("Unknown signing key")

    async def verify(self, token: str) -> AuthenticatedUser:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if header.get("alg") != ALGORITHM or not isinstance(kid, str) or not kid:
            raise jwt.InvalidTokenError("Invalid signing algorithm or key identifier")

        claims = jwt.decode(
            token,
            await self.signing_key(kid),
            algorithms=[ALGORITHM],
            issuer=self.issuer,
            audience=self.audience,
            options={"require": ["exp", "iss", "aud", "preferred_username", "typ"]},
        )
        username = claims["preferred_username"]
        if claims["typ"] != "Bearer" or not isinstance(username, str) or not username.strip():
            raise jwt.InvalidTokenError("Invalid access token claims")
        if type(claims["exp"]) is not int:
            raise jwt.InvalidTokenError("Invalid expiration")
        return AuthenticatedUser(username, token, claims["exp"])


def install_auth(app: FastAPI, *, public_paths: tuple[str, ...] = ()):
    app.state.token_verifier = TokenVerifier()
    allowed_paths = PUBLIC_PATHS.union(public_paths)

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        if request.scope["path"] not in allowed_paths:
            authorization = request.headers.getlist("Authorization")
            parts = authorization[0].split() if len(authorization) == 1 else []
            try:
                if len(parts) != 2 or parts[0].lower() != "bearer":
                    raise jwt.InvalidTokenError("Expected Bearer authorization")
                request.state.user = await app.state.token_verifier.verify(parts[1])
            except (jwt.InvalidTokenError, TypeError, OverflowError):
                return JSONResponse(
                    {"detail": "Missing or invalid access token"},
                    status_code=401,
                    headers=BEARER_CHALLENGE,
                )
        return await call_next(request)


async def current_user(request: Request) -> AuthenticatedUser:
    return request.state.user


CurrentUser = Annotated[AuthenticatedUser, Depends(current_user)]
