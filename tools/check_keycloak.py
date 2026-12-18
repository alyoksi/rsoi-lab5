import base64
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def main():
    issuer = os.getenv("OIDC_ISSUER", "http://localhost:8081/realms/rsoi")
    client_id = os.getenv("KEYCLOAK_CLIENT_ID", "flight-api")
    data = {
        "grant_type": "password",
        "scope": "openid profile email",
        "client_id": client_id,
        "client_secret": os.environ["KEYCLOAK_CLIENT_SECRET"],
        "username": os.getenv("KEYCLOAK_TEST_USERNAME", "test-user"),
        "password": os.environ["KEYCLOAK_TEST_PASSWORD"],
    }
    request = Request(f"{issuer}/protocol/openid-connect/token", data=urlencode(data).encode())
    try:
        with urlopen(request, timeout=10) as response:
            access_token = json.load(response)["access_token"]
    except HTTPError as exc:
        error = json.load(exc).get("error") if exc.headers.get_content_type() == "application/json" else "unknown_error"
        raise SystemExit(f"Keycloak token endpoint returned HTTP {exc.code} ({error})") from None
    except URLError as exc:
        raise SystemExit(f"Keycloak is unreachable: {exc.reason}") from None

    # This diagnostic only inspects the token received directly from Keycloak.
    # The services validate the signature and claims independently.
    payload = access_token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    audience = claims.get("aud", [])
    if isinstance(audience, str):
        audience = [audience]
    if claims.get("iss") != issuer or client_id not in audience:
        raise SystemExit(f"Unexpected token claims: iss={claims.get('iss')!r}, aud={audience!r}; expected {issuer!r}, {client_id!r}")
    print(f"Keycloak access token: iss={issuer}, aud={audience}, scope={claims.get('scope', '')}")


if __name__ == "__main__":
    main()
