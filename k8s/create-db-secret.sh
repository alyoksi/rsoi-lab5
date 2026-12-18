#!/usr/bin/env bash
set -euo pipefail

namespace=${1:-rsoi-lab5}
k=(kubectl --namespace "$namespace")
existing=$("${k[@]}" get secret booking-db --ignore-not-found -o name)
if [[ -n "$existing" ]]; then
  echo "Secret booking-db already exists in $namespace."
  exit 0
fi
claim=$("${k[@]}" get pvc data-postgres-0 --ignore-not-found -o name)
if [[ -n "$claim" ]]; then
  echo "Restore the original booking-db Secret for existing PVC data-postgres-0." >&2
  exit 1
fi

admin_password=$(openssl rand -hex 24)
settings=("admin-password=$admin_password")
for db in flights tickets privileges; do
  password=$(openssl rand -hex 24)
  settings+=("$db-password=$password" "$db-url=postgresql://$db:$password@postgres:5432/$db")
done
printf '%s\n' "${settings[@]}" | "${k[@]}" create secret generic booking-db --from-env-file=/dev/stdin
