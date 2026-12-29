# Backend

FastAPI service for SENTINEL-X. The design is in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
uv sync
uv run sentinel setup --email you@example.com --name "Your Name"
uv run sentinel serve
```

`setup` asks you to choose the administrator password. Run `uv run sentinel --help` for user management and audit checks.

| Setting | Default | Meaning |
|---|---|---|
| `SENTINEL_DATA_DIR` | `./data` | Where the database file lives |
| `SENTINEL_HOST` | `127.0.0.1` | Address to listen on |
| `SENTINEL_PORT` | `8400` | Port to listen on |
| `SENTINEL_ALLOWED_HOSTS` | `["127.0.0.1","localhost"]` | Host names the service answers to |
| `SENTINEL_BEHIND_TLS` | `false` | Set to `true` only behind a reverse proxy that provides HTTPS |
| `SENTINEL_TRUSTED_PROXY` | empty | Address of that proxy, so rate limits see the real client |
| `SENTINEL_METRICS_PORT` | `0` | Local port for `/metrics`. `0` turns it off |
| `SENTINEL_WEB_DIR` | `../frontend/dist` | Built web app to serve |

Checks, the same ones CI runs:

```
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports && uv run pytest --cov
```
