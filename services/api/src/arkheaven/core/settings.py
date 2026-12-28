from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    supabase_url: str
    embeddings_url: str
    embeddings_model: str
    embeddings_api_key: SecretStr = SecretStr("")


settings = Settings()  # type: ignore[call-arg]  # values come from the environment
