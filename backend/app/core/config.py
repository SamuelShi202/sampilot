from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "DocPilot Backend"
    app_env: str = "development"
    app_debug: bool = True
    app_log_level: str = "DEBUG"
    cors_origins: str = "http://localhost:5173"

    volcengine_api_key: str = ""
    volcengine_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    volcengine_model: str = "doubao-1-5-pro-32k-250115"
    volcengine_timeout_seconds: int = 45
    volcengine_max_retries: int = 2
    volcengine_retry_backoff_seconds: float = 1.0
    volcengine_router_timeout_seconds: int = 12
    volcengine_router_max_retries: int = 0
    volcengine_router_retry_backoff_seconds: float = 0.2

    chroma_host: str = "chroma"
    chroma_port: int = 8000
    chroma_collection: str = "docpilot_chunks"

    mongodb_uri: str = "mongodb://mongo:27017"
    mongodb_db: str = "docpilot"

    redis_host: str = "redis"
    redis_port: int = 6379

    jwt_secret: str = "change-me"
    jwt_exp_minutes: int = 60
    
    user_name: str = ""
    user_password: str = ""

    # Attachment settings for chat (ephemeral POC storage)
    attachment_max_size_mb: int = 50
    attachment_allowed_extensions: str = "pdf,txt,doc,docx,md"


settings = Settings()
