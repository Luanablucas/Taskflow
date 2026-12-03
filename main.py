from fastapi import FastAPI, status, Depends
from api.task.actions import create_task
from api.task.actions import get_tasks
from api.task.actions import get_task
from api.task.actions import task_edit
from api.task.actions import task_delete
from api.user.actions import create_user
from api.user.actions import login
from typing import Literal
from api.task.models import CriarTarefa
from api.user.models import SignUp, Login
from api.middleware.access_token import verify_access_token

app = FastAPI() #criando objeto da classe fastAPI, podendo ser qualquer variável.

@app.post("/", status_code=status.HTTP_201_CREATED)
async def create_task_router(dados: CriarTarefa): 
    return await create_task(task=dados)

@app.get("/tarefas", status_code=status.HTTP_200_OK) 
async def show_task_router():
    return await get_tasks()

@app.get("/tarefas/{id}", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: str):
    return await get_task(id = id)

@app.put("/tarefas/{id}", status_code=status.HTTP_200_OK)
async def edit_task_router(id: str, status: Literal["nao   iniciado", "em andamento", "finalizado"]):
    return await task_edit(id=id, status=status)

@app.delete("/tarefas/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_router(id: str):
    return await task_delete(id=id)

@app.post("/user", status_code=status.HTTP_201_CREATED)
async def create_user_router(user: SignUp):
    return await create_user(user=user)

@app.post("/user/login", status_code=status.HTTP_200_OK)
async def login_router(user: Login):
    return await login(user=user)

