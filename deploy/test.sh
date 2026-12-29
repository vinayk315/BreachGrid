#!/bin/sh
# Starts the whole production setup, uses it over HTTPS, then restores a backup into an empty database.
set -eu
cd "$(dirname "$0")"
[ -e .env ] && { echo "Refusing to run: .env exists, so this may be a real installation."; exit 1; }
trap 'docker compose down -v >/dev/null 2>&1; rm -f .env backup.sql' EXIT
sed "s/^DB_PASSWORD=.*/DB_PASSWORD=$(openssl rand -hex 24)/" .env.example > .env

setup() {
  docker compose run --rm -T -e SENTINEL_NEW_PASSWORD="production check run" app \
    python -m sentinel setup --email ci@example.com --name CI
}
sign_in() {
  curl -sk -o /dev/null -w '%{http_code}' https://localhost/api/v1/session \
    -H 'Content-Type: application/json' -d '{"email":"ci@example.com","password":"production check run"}'
}
wait_ready() {
  for _ in $(seq 60); do curl -skf https://localhost/health/ready >/dev/null && return; sleep 1; done
  docker compose logs app proxy; exit 1
}

docker compose build -q
setup
docker compose up -d
wait_ready
[ "$(sign_in)" = 200 ] || { echo "FAIL  sign in over HTTPS"; exit 1; }
echo "ok    sign in over HTTPS"
curl -skI https://localhost/ | grep -qi strict-transport-security && echo "ok    browsers are told to stay on HTTPS"
[ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost/)" = 308 ] && echo "ok    HTTP leads to HTTPS"

docker compose exec -T db pg_dump -U sentinel --clean --if-exists sentinel > backup.sql
started=$(date +%s)
docker compose stop app
docker compose exec -T db psql -qU sentinel -d postgres -c 'DROP DATABASE sentinel WITH (FORCE)' -c 'CREATE DATABASE sentinel'
docker compose exec -T db psql -qU sentinel -v ON_ERROR_STOP=1 sentinel < backup.sql >/dev/null
docker compose start app
wait_ready
[ "$(sign_in)" = 200 ] || { echo "FAIL  sign in after restoring"; exit 1; }
docker compose run --rm -T app python -m sentinel verify-audit
echo "ok    restored from a backup in $(($(date +%s) - started)) s"
