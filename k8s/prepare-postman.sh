#!/usr/bin/env bash
set -euo pipefail

: "${SERVICE_URL:?set SERVICE_URL to the deployed Gateway URL}"
: "${OIDC_ISSUER:?set OIDC_ISSUER to the deployed Keycloak issuer}"
environment_file=${1:?pass the path to the generated Postman environment}

curl --fail --silent --show-error --retry 15 --retry-connrefused --retry-delay 1 \
  --max-time 5 "$OIDC_ISSUER/.well-known/openid-configuration" > /dev/null

keycloak_secret=(kubectl -n rsoi-lab5 get secret keycloak-secrets)
KEYCLOAK_CLIENT_SECRET=$("${keycloak_secret[@]}" -o 'jsonpath={.data.client-secret}' | base64 --decode)
KEYCLOAK_TEST_PASSWORD=$("${keycloak_secret[@]}" -o 'jsonpath={.data.test-password}' | base64 --decode)
: "${KEYCLOAK_CLIENT_SECRET:?missing client-secret in keycloak-secrets}"
: "${KEYCLOAK_TEST_PASSWORD:?missing test-password in keycloak-secrets}"
if [[ "${GITHUB_ACTIONS:-}" == true ]]; then
  printf '::add-mask::%s\n' "$KEYCLOAK_CLIENT_SECRET" "$KEYCLOAK_TEST_PASSWORD"
fi

export KEYCLOAK_CLIENT_SECRET KEYCLOAK_TEST_PASSWORD
python3 tools/check_keycloak.py
python3 tools/postman_environment.py "$environment_file"
