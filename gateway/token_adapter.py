import os
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from common.auth import ISSUER

router = APIRouter()
TOKEN_URL = os.getenv("KEYCLOAK_TOKEN_URL", f"{ISSUER}/protocol/openid-connect/token")
TOKEN_HOST = urlsplit(ISSUER).netloc
TOKEN_RESPONSE_HEADERS = {"Cache-Control": "no-store", "Pragma": "no-cache"}
MAX_FORM_BYTES = 16_384


def oauth_error(error: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": error}, status_code=status, headers=TOKEN_RESPONSE_HEADERS)


@router.post("/oauth/token")
async def exchange_password(request: Request):
    content_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if content_type != "application/x-www-form-urlencoded":
        return oauth_error("invalid_request", 415)

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_FORM_BYTES:
            return oauth_error("invalid_request", 413)
        body.extend(chunk)
    try:
        form = parse_qs(body.decode("utf-8"), max_num_fields=12, strict_parsing=True)
    except ValueError:
        return oauth_error("invalid_request")

    if form.get("grant_type") != ["password"]:
        return oauth_error("unsupported_grant_type")
    fields = {"username": "username", "password": "password", "clientId": "client_id", "clientSecret": "client_secret"}
    if any(len(form.get(key, [])) != 1 for key in fields):
        return oauth_error("invalid_request")

    data = {target: form[source][0] for source, target in fields.items()}
    data.update(grant_type="password", scope="openid profile email")
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            upstream = await client.post(TOKEN_URL, data=data, headers={"Host": TOKEN_HOST})
    except httpx.RequestError:
        return oauth_error("temporarily_unavailable", 503)

    headers = TOKEN_RESPONSE_HEADERS | {"Content-Type": upstream.headers.get("Content-Type", "application/json")}
    if "WWW-Authenticate" in upstream.headers:
        headers["WWW-Authenticate"] = upstream.headers["WWW-Authenticate"]
    return Response(upstream.content, status_code=upstream.status_code, headers=headers)
