from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    supabase_url: str
    credentials_master_key: SecretStr
    embeddings_url: str
    embeddings_model: str
    embeddings_api_key: SecretStr = SecretStr("")
    smtp_host: str
    smtp_port: int
    smtp_username: str = ""  # empty means the server needs no login
    smtp_password: SecretStr = SecretStr("")
    email_from: str
    trial_provider: Literal["openai", "gemini", "openrouter"] = "gemini"
    trial_api_key: SecretStr = SecretStr("")  # empty turns the free trial off


settings = Settings()  # type: ignore[call-arg]  # values come from the environment
