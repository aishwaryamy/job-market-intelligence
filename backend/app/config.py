from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Anthropic
    ANTHROPIC_API_KEY: str

    # Database
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/jobmarket"

    # App
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    # Scraper rate limiting (seconds between requests)
    SCRAPER_DELAY: float = 1.5

    # Embedding model dimensions (text-embedding-3-small = 1536)
    EMBEDDING_DIM: int = 1536


settings = Settings()
