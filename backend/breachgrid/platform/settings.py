"""Settings, read from BREACHGRID_* environment variables. Unsafe combinations refuse to start."""

import os
from ipaddress import ip_address
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).resolve().parents[3]


AI_MODELS = {"ollama": "qwen2.5:3b", "anthropic": "claude-haiku-5-5"}
AI_URLS = {"ollama": "http://127.0.0.1:11434", "anthropic": "https://api.anthropic.com"}


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _require_https(address: str) -> None:
    url = urlsplit(address)
    if not url.hostname or (
        url.scheme != "https" and not (url.scheme == "http" and is_loopback(url.hostname))
    ):
        raise ValueError(f"{address} must use https, unless it is on this computer")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BREACHGRID_", extra="ignore")

    data_dir: Path = Path("data")
    database_url: SecretStr = SecretStr("")  # empty uses the SQLite file in data_dir
    host: str = "127.0.0.1"
    port: int = Field(default=8400, ge=1, le=65535)
    # The last name lets a container on this computer, such as Wazuh, send alerts.
    allowed_hosts: list[str] = ["127.0.0.1", "localhost", "host.docker.internal"]
    behind_tls: bool = False
    trusted_proxy: str = ""
    metrics_port: int = Field(default=0, ge=0, le=65535)  # 0 turns metrics off
    public_url: str = ""  # the address people type, needed for company sign-in
    sso_issuer: str = ""  # empty turns company sign-in off
    sso_client_id: str = ""
    sso_client_secret: SecretStr = SecretStr("")
    sso_name: str = "your company account"
    password_sign_in: bool = True
    ai_provider: Literal["", "ollama", "anthropic"] = ""  # empty turns the AI analyst off
    ai_model: str = ""
    ai_url: str = ""
    ai_api_key: SecretStr = SecretStr("")
    web_dir: Path = REPOSITORY / "frontend" / "dist"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "breachgrid.db"

    @model_validator(mode="after")
    def refuse_unsafe_setups(self) -> Self:
        if not is_loopback(self.host) and not self.behind_tls:
            raise ValueError(
                f"refusing to listen on {self.host} without TLS. Put a reverse proxy with HTTPS in front "
                "and set BREACHGRID_BEHIND_TLS=true"
            )
        if "*" in self.allowed_hosts:
            raise ValueError("BREACHGRID_ALLOWED_HOSTS must list real host names, not *")
        if self.trusted_proxy == "*":
            raise ValueError("BREACHGRID_TRUSTED_PROXY must be one address, not *")
        if os.environ.get("WEB_CONCURRENCY", "1") != "1":
            raise ValueError(
                "v0.1 keeps live events in memory and must run as one process: unset WEB_CONCURRENCY"
            )
        if self.sso_issuer:
            if not (self.sso_client_id and self.sso_client_secret.get_secret_value() and self.public_url):
                raise ValueError(
                    "company sign-in needs BREACHGRID_SSO_CLIENT_ID, _CLIENT_SECRET and BREACHGRID_PUBLIC_URL"
                )
            for url in (self.sso_issuer, self.public_url):
                _require_https(url)
        elif not self.password_sign_in:
            raise ValueError(
                "BREACHGRID_PASSWORD_SIGN_IN=false needs BREACHGRID_SSO_ISSUER, or nobody could sign in"
            )
        if self.ai_provider:
            self.ai_model = self.ai_model or AI_MODELS[self.ai_provider]
            self.ai_url = (self.ai_url or AI_URLS[self.ai_provider]).rstrip("/")
            _require_https(self.ai_url)
            if self.ai_provider == "anthropic" and not self.ai_api_key.get_secret_value():
                raise ValueError("BREACHGRID_AI_PROVIDER=anthropic needs BREACHGRID_AI_API_KEY")
        return self
