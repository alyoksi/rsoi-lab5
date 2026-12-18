import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from common.auth import AUDIENCE, ISSUER, TokenVerifier


@pytest.fixture(scope="session")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def issue_token(signing_key):
    def issue(*, kid="test-key", algorithm="RS256", key=signing_key, **overrides):
        claims = {
            "iss": ISSUER,
            "aud": [AUDIENCE, "account"],
            "exp": int(time.time()) + 60,
            "preferred_username": "test-user",
            "typ": "Bearer",
        } | overrides
        return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": kid})

    return issue


@pytest.fixture
def verifier(signing_key):
    verifier = TokenVerifier()
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key()))

    async def fetch_jwks():
        return [jwk | {"kid": "test-key", "alg": "RS256", "use": "sig"}]

    verifier.fetch_jwks = fetch_jwks
    return verifier
