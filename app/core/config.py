from pydantic_settings import BaseSettings, SettingsConfigDict

# Configurações da aplicação, lidas das variáveis de ambiente ou do arquivo .env.
# O BaseSettings (pydantic-settings) procura cada campo pelo mesmo nome e já converte o tipo (ex.: SMTP_PORT vira int).
class Settings(BaseSettings):
    SECRET_KEY: str
    MONGO_URI: str 
    DB_NAME: str = "CRUD"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    EMAIL_FROM: str = "nao-responda@taskflow.dev"
    # Endereços de frontend que podem chamar a API pelo navegador (usado no CORS do main.py).
    # Por ser uma lista, no .env ela é escrita em formato JSON, por exemplo: CORS_ORIGINS=["https://meusite.com"].
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]


    model_config = SettingsConfigDict(
        env_file=".env" )

# Instância única, criada quando o arquivo é importado: todos os outros arquivos fazem 'from app.core.config import settings'
# e usam o mesmo objeto, sem precisar ler o .env de novo.
settings = Settings()
