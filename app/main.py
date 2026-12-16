from fastapi import FastAPI
from app.modules.tasks.routers.main_routers import router as tasks_router
from app.modules.users.routers.main_routers import router as users_router
import logging

app = FastAPI() #criando objeto da classe fastAPI, podendo ser qualquer variável.

app.include_router(
    router=tasks_router,
    prefix="/tasks",
    tags=["Tasks"]
)

app.include_router(
    router=users_router,
    prefix="/users",
    tags=["Users"]
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

