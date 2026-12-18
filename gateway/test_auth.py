import asyncio
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI
from fastapi.testclient import TestClient

import main
import token_adapter
from common import auth


@pytest.fixture
def protected_client(verifier):
    app = FastAPI()
    auth.install_auth(app)
    app.state.token_verifier = verifier

    @app.get("/api/v1/test")
    def who_am_i(user: auth.CurrentUser):
        return {"username": user.username}

    with TestClient(app) as client:
        yield client


def test_valid_token_uses_verified_username(protected_client, issue_token):
    response = protected_client.get(
        "/api/v1/test",
        headers={"Authorization": f"Bearer {issue_token()}", "X-User-Name": "someone-else"},
    )
    assert response.status_code == 200
    assert response.json() == {"username": "test-user"}


@pytest.mark.parametrize(
    "headers",
    ({}, {"Authorization": "Basic dGVzdA=="}, {"Authorization": "Bearer damaged"}),
)
def test_missing_or_malformed_authorization_returns_401(protected_client, headers):
    response = protected_client.get("/api/v1/test", headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "claims",
    (
        {"exp": 1},
        {"exp": {"value": 9999999999}},
        {"exp": None},
        {"iss": "https://another-issuer.example"},
        {"aud": "another-api"},
        {"preferred_username": ""},
        {"typ": "ID"},
    ),
)
def test_invalid_claims_return_401(protected_client, issue_token, claims):
    response = protected_client.get("/api/v1/test", headers={"Authorization": f"Bearer {issue_token(**claims)}"})
    assert response.status_code == 401


def test_invalid_signature_and_disallowed_algorithm_return_401(protected_client, issue_token):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tokens = [
        issue_token(key=other_key),
        issue_token(key=b"wrong-algorithm-signing-secret-123", algorithm="HS256"),
    ]
    for token in tokens:
        assert protected_client.get("/api/v1/test", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_jwks_cache_refreshes_on_key_rotation_and_expiry(monkeypatch, verifier, issue_token, signing_key):
    now = [100.0]
    monkeypatch.setattr(auth, "time", SimpleNamespace(monotonic=lambda: now[0]))
    rotated_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    original = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key()))
    rotated = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(rotated_key.public_key()))
    keysets = iter([
        [original | {"kid": "test-key"}],
        [original | {"kid": "test-key"}, rotated | {"kid": "rotated"}],
        [rotated | {"kid": "rotated"}],
    ])
    fetches = []

    async def fetch_jwks():
        fetches.append(now[0])
        return next(keysets)

    verifier.fetch_jwks = fetch_jwks

    async def scenario():
        old_token = issue_token()
        rotated_token = issue_token(key=rotated_key, kid="rotated")
        await verifier.verify(old_token)
        await verifier.verify(old_token)
        assert len(fetches) == 1
        await asyncio.gather(verifier.verify(rotated_token), verifier.verify(rotated_token))
        for kid in ("bad-one", "bad-two"):
            with pytest.raises(jwt.InvalidTokenError):
                await verifier.verify(issue_token(kid=kid))
        assert len(fetches) == 2
        now[0] += auth.JWKS_TTL
        with pytest.raises(jwt.InvalidTokenError):
            await verifier.verify(old_token)
        await verifier.verify(rotated_token)
        assert len(fetches) == 3

    asyncio.run(scenario())


@pytest.fixture
def load_service(tmp_path, monkeypatch):
    def load(service):
        monkeypatch.setenv("DB_URL", f"sqlite:///{tmp_path / service}.sqlite3")
        path = Path(__file__).resolve().parents[1] / service / "main.py"
        spec = importlib.util.spec_from_file_location(service, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load


@pytest.mark.parametrize(
    ("service", "method", "path"),
    (
        ("gateway", "POST", "/api/v1/tickets"),
        ("flight-service", "GET", "/api/v1/flights"),
        ("ticket-service", "POST", "/api/v1/tickets"),
        ("ticket-service", "DELETE", "/internal/tickets/bad-uuid"),
        ("bonus-service", "GET", "/api/v1/privilege"),
    ),
)
def test_every_service_requires_authentication(load_service, service, method, path):
    app = main.app if service == "gateway" else load_service(service).app
    with TestClient(app) as client:
        assert client.get("/manage/health").status_code == 200
        assert client.request(method, path).status_code == 401


def test_ticket_owner_comes_from_jwt_on_create_and_rollback(load_service, verifier, issue_token):
    app = load_service("ticket-service").app
    app.state.token_verifier = verifier
    owner = {"Authorization": f"Bearer {issue_token()}"}
    other_user = {"Authorization": f"Bearer {issue_token(preferred_username='other-user')}"}
    ticket_uid = str(uuid4())
    ticket_path = f"/api/v1/tickets/{ticket_uid}"
    rollback_path = f"/internal/tickets/{ticket_uid}"

    with TestClient(app) as client:
        purchase = {"ticketUid": ticket_uid, "username": "other-user", "flightNumber": "AFL031", "price": 1500}
        assert client.post("/api/v1/tickets", json=purchase, headers=owner).status_code == 200
        assert client.get(ticket_path, headers=other_user).status_code == 404
        assert client.delete(rollback_path, headers=other_user).status_code == 204
        assert client.get(ticket_path, headers=owner).status_code == 200
        assert client.delete(rollback_path, headers=owner).status_code == 204
        assert client.get(ticket_path, headers=owner).status_code == 404


def test_oauth_adapter_translates_password_grant_and_relays_keycloak_result(monkeypatch):
    def keycloak(request):
        assert request.url == token_adapter.TOKEN_URL
        assert request.headers["Host"] == token_adapter.TOKEN_HOST
        assert parse_qs(request.content.decode()) == {
            "client_id": ["flight-api"],
            "client_secret": ["unit-test-secret"],
            "grant_type": ["password"],
            "scope": ["openid profile email"],
            "username": ["test-user"],
            "password": ["password with + &"],
        }
        return httpx.Response(200, json={"access_token": "keycloak-token", "token_type": "Bearer"})

    original_client = httpx.AsyncClient
    transport = httpx.MockTransport(keycloak)
    monkeypatch.setattr(token_adapter.httpx, "AsyncClient", lambda **kwargs: original_client(transport=transport, **kwargs))

    with TestClient(main.app) as client:
        response = client.post("/oauth/token", data={
            "clientId": "flight-api",
            "clientSecret": "unit-test-secret",
            "grant_type": "password",
            "scope": "openid",
            "username": "test-user",
            "password": "password with + &",
        })
    assert response.status_code == 200
    assert response.json()["access_token"] == "keycloak-token"
    assert response.headers["Cache-Control"] == "no-store"
