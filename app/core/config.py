
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    SECRET_KEY: str
    MONGO_URI: str 
    DB_NAME: str = "CRUD"


    model_config = SettingsConfigDict(
        env_file=".env" )

settings = Settings()