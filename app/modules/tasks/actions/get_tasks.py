from app.core.database import db
from app.modules.tasks.models.task import Task

async def get_tasks():  #Sem query, o PyODMongo busca todos os documentos da coleção task.
    tarefas = await db.find_many(Model=Task) #exibir tarefa
    return tarefas