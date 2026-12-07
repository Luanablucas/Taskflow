from fastapi import FastAPI, status, Depends
from app.modules.tasks.actions.create_task import create_task
from app.modules.tasks.actions.get_tasks import get_tasks
from app.modules.tasks.actions.get_task import get_task
from app.modules.tasks.actions.task_edit import task_edit
from app.modules.tasks.actions.task_delete import task_delete
from app.modules.users.actions.create_user import create_user
from app.modules.users.actions.login import login
from typing import Literal
from app.modules.tasks.models.task import CriarTarefa
from app.modules.users.models.user import SignUp, Login
from app.middleware.access_token import verify_access_token
from pyodmongo import Id

app = FastAPI() #criando objeto da classe fastAPI, podendo ser qualquer variável.

@app.post("/", status_code=status.HTTP_201_CREATED)
async def create_task_router(dados: CriarTarefa): 
    return await create_task(task=dados)

@app.get("/tarefas", status_code=status.HTTP_200_OK) 
async def show_task_router():
    return await get_tasks()

@app.get("/tarefas/{id}", status_code=status.HTTP_200_OK)
async def show_one_task_router(id: Id):
    return await get_task(id = id)

@app.put("/tarefas/{id}", status_code=status.HTTP_200_OK)
async def edit_task_router(id: Id, status: Literal["nao   iniciado", "em andamento", "finalizado"]):
    return await task_edit(id=id, status=status)

@app.delete("/tarefas/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_router(id: Id):
    return await task_delete(id=id)

@app.post("/user", status_code=status.HTTP_201_CREATED)
async def create_user_router(user: SignUp):
    return await create_user(user=user)

@app.post("/user/login", status_code=status.HTTP_200_OK)
async def login_router(user: Login):
    return await login(user=user)

