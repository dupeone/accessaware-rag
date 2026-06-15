from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://accessaware:accessaware@localhost:5432/accessaware"

    retrieval_seed_limit: int = 8
    retrieval_keyword_limit: int = 8

    auth_mode: str = "demo"
    demo_auth_enabled: bool = True

    provider_policy_mode: str = "observe"
    ai_provider_mode: str = "external"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
