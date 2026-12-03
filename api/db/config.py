from pyodmongo import AsyncDbEngine

db = AsyncDbEngine(mongo_uri="mongodb://localhost:27017", db_name="CRUD")    
   