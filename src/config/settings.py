from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )
    LLM_BASE_URL: str = "http://127.0.0.1:8080"
    LLM_MODEL_NAME: str = "Qwen/Qwen3.5-4B"
    LLM_TEMPERATURE: float = 0.1

def get_settings() -> Settings:
    return Settings()

settings = get_settings()