#!/usr/bin/env bash
set -euo pipefail

for database in flights tickets privileges; do
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --set=db="$database" <<'SQL'
CREATE DATABASE :"db" OWNER program;
SQL
done
