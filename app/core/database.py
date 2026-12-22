from pyodmongo import AsyncDbEngine
from app.core.config import settings

# Conexão única com o Mongo, compartilhada pela API inteira (todos importam este 'db').
# O AsyncDbEngine do pyodmongo roda por cima do Motor (driver assíncrono do Mongo): por isso as operações usam await
# e a API pode atender outras requisições enquanto espera o banco responder.
db = AsyncDbEngine(mongo_uri=settings.MONGO_URI, db_name=settings.DB_NAME)    