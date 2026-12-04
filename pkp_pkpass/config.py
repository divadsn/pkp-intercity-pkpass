"""Application configuration (env / .env driven)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings for conversion and (optional) Apple pass signing.

    Everything can be configured via environment variables with an ``APPLE_`` /
    ``PKP_``-style prefix implied by the field names (e.g. ``APPLE_TEAM_ID``)
    or through a ``.env`` file in the working directory.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Apple pass signing (optional; see README) -----------------------
    apple_team_id: str = ""
    apple_pass_type_id: str = ""
    # Either the PEM content itself or a path to a .pem file:
    apple_cert_pem: str = ""
    apple_key_pem: str = ""
    apple_wwdr_pem: str = ""
    # When signing is not configured: still emit an unsigned pass (testing /
    # Google Wallet import) instead of failing.
    allow_unsigned: bool = True

    # --- Misc --------------------------------------------------------------
    # Optional directory with custom icon.png / icon@2x.png / icon@3x.png.
    icons_dir: str = ""
    max_upload_mb: int = 10

    @property
    def signing_configured(self) -> bool:
        return bool(self.apple_cert_pem and self.apple_key_pem)


@lru_cache
def get_settings() -> Settings:
    return Settings()
