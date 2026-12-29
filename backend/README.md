# Backend

FastAPI service for BreachGrid. The design is in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md).

```
uv sync
uv run breachgrid setup --email you@example.com --name "Your Name"
uv run breachgrid serve
```

`setup` asks you to choose the administrator password. Run `uv run breachgrid --help` for user management and audit checks.

| Setting | Default | Meaning |
|---|---|---|
| `BREACHGRID_DATA_DIR` | `./data` | Where the database file lives |
| `BREACHGRID_HOST` | `127.0.0.1` | Address to listen on |
| `BREACHGRID_PORT` | `8400` | Port to listen on |
| `BREACHGRID_ALLOWED_HOSTS` | `["127.0.0.1","localhost"]` | Host names the service answers to |
| `BREACHGRID_BEHIND_TLS` | `false` | Set to `true` only behind a reverse proxy that provides HTTPS |
| `BREACHGRID_TRUSTED_PROXY` | empty | Address of that proxy, so rate limits see the real client |
| `BREACHGRID_METRICS_PORT` | `0` | Local port for `/metrics`. `0` turns it off |
| `BREACHGRID_WEB_DIR` | `../frontend/dist` | Built web app to serve |

Checks, the same ones CI runs:

```
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports && uv run pytest --cov
```
