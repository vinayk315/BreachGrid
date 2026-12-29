"""Settings, read from SENTINEL_* environment variables. Unsafe combinations refuse to start."""

import os
from ipaddress import ip_address
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY = Path(__file__).resolve().parents[3]


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINEL_", extra="ignore")

    data_dir: Path = Path("data")
    host: str = "127.0.0.1"
    port: int = Field(default=8400, ge=1, le=65535)
    # The last name lets a container on this computer, such as Wazuh, send alerts.
    allowed_hosts: list[str] = ["127.0.0.1", "localhost", "host.docker.internal"]
    behind_tls: bool = False
    trusted_proxy: str = ""
    metrics_port: int = Field(default=0, ge=0, le=65535)  # 0 turns metrics off
    web_dir: Path = REPOSITORY / "frontend" / "dist"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "sentinel.db"

    @model_validator(mode="after")
    def refuse_unsafe_setups(self) -> Self:
        if not is_loopback(self.host) and not self.behind_tls:
            raise ValueError(
                f"refusing to listen on {self.host} without TLS. Put a reverse proxy with HTTPS in front "
                "and set SENTINEL_BEHIND_TLS=true"
            )
        if "*" in self.allowed_hosts:
            raise ValueError("SENTINEL_ALLOWED_HOSTS must list real host names, not *")
        if self.trusted_proxy == "*":
            raise ValueError("SENTINEL_TRUSTED_PROXY must be one address, not *")
        if os.environ.get("WEB_CONCURRENCY", "1") != "1":
            raise ValueError(
                "v0.1 keeps live events in memory and must run as one process: unset WEB_CONCURRENCY"
            )
        return self
