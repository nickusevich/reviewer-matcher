# app/core/config.py
"""Application configuration."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # Database
    database_url: str = Field(default="", description="PostgreSQL database connection URL")

    # Embedding
    embedding_model: str = Field(
        default="openai/text-embedding-3-small", description="Embedding model to use"
    )
    embedding_dimension: int = Field(default=1536, description="Dimension of embedding vectors")
    openrouter_api_key: str | None = Field(default=None, description="OpenRouter API key")

    # Search
    default_batch_size: int = Field(default=50, description="Default batch size for processing")
    max_search_iterations: int = Field(default=10, description="Maximum search iterations")

    # Cache
    cache_ttl_seconds: int = Field(default=3600, description="Cache time-to-live in seconds")
    redis_host: str = Field(default="reviewer_redis", description="Redis host address")
    redis_port: int = Field(default=6379, description="Redis port number")

    # API
    api_host: str = Field(default="0.0.0.0", description="API host address")
    api_port: int = Field(default=8000, description="API port number")

    # Logging
    log_level: str = Field(default="INFO", description="Log level: DEBUG, INFO, WARNING, ERROR")


settings = Settings()
