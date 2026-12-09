import os 
os.environ["DB_NAME"] = "taskflow_test"  # Define a variável de ambiente TESTING como "1" para indicar que estamos em um ambiente de teste

import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.core.database import db
from app.modules.users.models.user_db import User


@pytest_asyncio.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest_asyncio.fixture
async def drop_users():
    await db._db[User._collection].drop()
    yield
    await db._db[User._collection].drop()