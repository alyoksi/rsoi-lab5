#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
namespace=rsoi-lab5
k=(kubectl --namespace "$namespace")
image_registry="docker.io/${DOCKERHUB_USERNAME:?set DOCKERHUB_USERNAME}"
image_tag=${IMAGE_TAG:?set IMAGE_TAG}

public=false
service_url="http://127.0.0.1:${GATEWAY_PORT:-18085}"
keycloak_url="http://localhost:${KEYCLOAK_PORT:-18081}"
gateway_ingress=(--set ingress.enabled=false)
keycloak_ingress=(--set ingress.enabled=false)

if [[ -n "${LAB5_API_HOST:-}${LAB5_KEYCLOAK_HOST:-}" ]]; then
  if [[ ! "${LAB5_API_HOST:-}" =~ ^[a-zA-Z0-9.-]+$ || ! "${LAB5_KEYCLOAK_HOST:-}" =~ ^[a-zA-Z0-9.-]+$ ]]; then
    echo "Set both LAB5_API_HOST and LAB5_KEYCLOAK_HOST to DNS hostnames without a scheme or port." >&2
    exit 1
  fi
  public=true
  api_tls_secret=${LAB5_API_TLS_SECRET:-lab5-api-tls}
  keycloak_tls_secret=${LAB5_KEYCLOAK_TLS_SECRET:-lab5-id-tls}
  service_url="https://$LAB5_API_HOST"
  keycloak_url="https://$LAB5_KEYCLOAK_HOST"
  gateway_ingress=(
    --set ingress.enabled=true
    --set-string "ingress.host=$LAB5_API_HOST"
    --set-string "ingress.tlsSecret=$api_tls_secret"
  )
  keycloak_ingress=(
    --set ingress.enabled=true
    --set-string "host=$LAB5_KEYCLOAK_HOST"
    --set-string "ingress.tlsSecret=$keycloak_tls_secret"
  )
fi

if [[ -z "$(kubectl get namespace "$namespace" --ignore-not-found -o name)" ]]; then
  kubectl create namespace "$namespace"
fi
if [[ "$public" == true ]]; then
  "${k[@]}" get secret "$api_tls_secret" "$keycloak_tls_secret" -o name
fi

bash k8s/create-db-secret.sh "$namespace"
if [[ -z "$("${k[@]}" get secret keycloak-secrets --ignore-not-found -o name)" ]]; then
  if [[ -n "$("${k[@]}" get pvc data-keycloak-db-0 --ignore-not-found -o name)" ]]; then
    echo "Restore the original keycloak-secrets Secret for PVC data-keycloak-db-0." >&2
    exit 1
  fi
  db_password=$(openssl rand -hex 24)
  admin_password=$(openssl rand -hex 24)
  client_secret=$(openssl rand -hex 32)
  test_password=$(openssl rand -hex 24)
  printf 'db-password=%s\nadmin-password=%s\nclient-secret=%s\ntest-password=%s\n' \
    "$db_password" "$admin_password" "$client_secret" "$test_password" |
    "${k[@]}" create secret generic keycloak-secrets --from-env-file=/dev/stdin
fi

"${k[@]}" apply -f k8s/postgres.yaml
"${k[@]}" rollout status statefulset/postgres --timeout=5m

helm upgrade --install keycloak helm/keycloak --namespace "$namespace" --wait --timeout 7m \
  --set-string "hostname=$keycloak_url" --set-file realm=keycloak/rsoi-realm.json "${keycloak_ingress[@]}"

oidc_issuer="$keycloak_url/realms/rsoi"
for service in flight-service ticket-service bonus-service gateway; do
  ingress=()
  if [[ "$service" == gateway ]]; then
    ingress=("${gateway_ingress[@]}")
  fi
  helm upgrade --install "$service" helm/service --namespace "$namespace" --wait --timeout 5m \
    -f "helm/values/$service.yaml" \
    --set-string "imageRegistry=$image_registry" --set-string "imageTag=$image_tag" \
    --set-string "oidc.issuer=$oidc_issuer" "${ingress[@]}"
done

printf 'Gateway %s\nOIDC issuer %s\n' "$service_url" "$oidc_issuer"
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  printf 'service_url=%s\noidc_issuer=%s\npublic=%s\n' \
    "$service_url" "$oidc_issuer" "$public" >> "$GITHUB_OUTPUT"
fi
