from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")
    database_url: str = "postgresql+psycopg://riskdesk:unused@localhost:5432/riskdesk"
    redis_url: str = "redis://localhost:6379/0"
    internal_token: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    openai_base_url: str = DEFAULT_OPENAI_BASE_URL
    transcription_model: str = "gpt-4o-mini-transcribe"
    planner_url: str = "http://localhost:8101"
    research_url: str = "http://localhost:8102"
    quant_url: str = "http://localhost:8103"
    mcp_url: str = "http://localhost:8200/mcp"
    data_dir: str = ".local/data"
    keycloak_url: str = "http://localhost:8080/auth"
    keycloak_public_url: str = "http://localhost:8080/auth"
    keycloak_realm: str = "riskdesk"
    keycloak_client_id: str = "riskdesk-web"
    keycloak_client_secret: str = ""
    app_url: str = "http://localhost:8080"
    session_secret: str = ""
    session_hours: int = 12
    demo_user_id: str = "11111111-1111-4111-8111-111111111111"
    demo_email: str = "demo@portfolio.example"
    lease_seconds: int = 120
    max_run_attempts: int = 3
    max_model_calls: int = 8
    max_tool_calls: int = 8
    market_cache_seconds: int = 900

    @field_validator("openai_base_url")
    @classmethod
    def normalize_openai_base_url(cls, value: str) -> str:
        # Passing None lets the SDK re-read a blank OPENAI_BASE_URL from the
        # environment. Supply the explicit default to every application client.
        return value.strip() or DEFAULT_OPENAI_BASE_URL


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
