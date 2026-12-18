from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_insensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "APIGuard"
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000

    DATABASE_URL: str = "mysql+pymysql://apiguard:apiguard@mysql:3306/apiguard"

    MODEL_DIR: str = "app/ml/artifacts"
    MODEL_CONTAMINATION: float = 0.05
    MODEL_N_ESTIMATORS: int = 200
    MODEL_TRAIN_WINDOW: int = 10000
    AUTO_TRAIN_ENABLED: bool = True
    AUTO_TRAIN_MIN_LOGS: int = 500
    AUTO_RETRAIN_INTERVAL: int = 500
    INGEST_RATE_LIMIT_REQUESTS: int = 120
    INGEST_RATE_LIMIT_WINDOW_SECONDS: int = 60
    AUTH_RATE_LIMIT_REQUESTS: int = 20
    AUTH_RATE_LIMIT_WINDOW_SECONDS: int = 60
    CORS_ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"

    RULE_FLAG_THRESHOLD: int = 2
    AUTO_GENERATE_TEST_CASES: bool = True

    PAGINATION_DEFAULT_SIZE: int = 20
    PAGINATION_MAX_SIZE: int = 200
    LOG_LEVEL: str = "INFO"

    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REMEMBER_TOKEN_EXPIRE_MINUTES: int = 10080
    COOKIE_NAME: str = "apiguard_access_token"

    @property
    def app_name(self) -> str:
        return self.APP_NAME

    @property
    def database_url(self) -> str:
        return self.DATABASE_URL


settings = Settings()