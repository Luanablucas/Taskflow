
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    SECRET_KEY: str
    MONGO_URI: str 
    DB_NAME: str = "CRUD"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    EMAIL_FROM: str = "nao-responda@taskflow.dev"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]


    model_config = SettingsConfigDict(
        env_file=".env" )

settings = Settings()
