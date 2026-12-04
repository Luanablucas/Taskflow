from pyodmongo import AsyncDbEngine
from app.core.config import settings

db = AsyncDbEngine(mongo_uri=settings.MONGO_URI, db_name=settings.DB_NAME)    