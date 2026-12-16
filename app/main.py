from fastapi import FastAPI
from app.modules.tasks.routers.main_routers import router as tasks_router
from app.modules.users.routers.main_routers import router as users_router
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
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

# O middleware é um código que roda em toda requisição, antes da rota. É como um porteiro do prédio inteiro, e não de uma sala só.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

