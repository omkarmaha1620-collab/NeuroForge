from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", extra="ignore", protected_namespaces=()
    )
    database_url: str = "sqlite:///./neuroforge.db"
    cookie_secure: bool = False
    runner_enabled: bool = False
    external_worker: bool = False
    runner_image: str = "neuroforge-runner:local"
    max_repairs: int = Field(2, ge=0, le=5)
    run_timeout: int = Field(20, ge=3, le=90)
    token_limit: int = Field(16000, ge=1000, le=80000)
    model_base_url: str = "https://api.openai.com/v1"
    model_name: str = "gpt-4.1-mini"
    model_key: str = ""
    model_timeout: float = Field(900, ge=1, le=1800)
    model_probe_timeout: float = Field(120, ge=1, le=300)
    model_temperature: float = Field(0, ge=0, le=2)
    model_output_tokens: int = Field(4096, ge=256, le=16000)
    model_context_tokens: int = Field(8192, ge=1024, le=131072)
    model_retries: int = Field(1, ge=0, le=3)
    syntax_repairs: int = Field(3, ge=0, le=5)
    allow_local_model: bool = False
    github_token: str = ""
    github_repositories: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    github_callback: str = ""
    operator_id: str = ""

    @property
    def model_ready(self):
        return bool(self.model_key or self.allow_local_model)


settings = Settings()
