import json
import os
import sys
from pathlib import Path


def main(output: Path):
    template = Path(__file__).resolve().parents[1] / "v1/postman/environment.json"
    environment = json.loads(template.read_text(encoding="utf-8"))
    service_url = os.getenv("SERVICE_URL", f"http://127.0.0.1:{os.getenv('GATEWAY_PORT', '8080')}")
    settings = {
        "serviceUrl": service_url,
        "identityProviderUrl": os.getenv("IDENTITY_PROVIDER_URL", service_url),
        "username": os.getenv("KEYCLOAK_TEST_USERNAME", "test-user"),
        "password": os.environ["KEYCLOAK_TEST_PASSWORD"],
        "clientId": os.getenv("KEYCLOAK_CLIENT_ID", "flight-api"),
        "clientSecret": os.environ["KEYCLOAK_CLIENT_SECRET"],
    }
    for variable in environment["values"]:
        variable["value"] = settings[variable["key"]]

    # The generated environment contains credentials even on a disposable runner.
    fd = os.open(output, os.O_CREAT | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        os.fchmod(file.fileno(), 0o600)
        file.truncate()
        json.dump(environment, file, ensure_ascii=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
