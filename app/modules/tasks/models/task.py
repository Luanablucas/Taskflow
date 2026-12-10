from pyodmongo import DbModel, MainBaseModel
from pydantic import model_validator
from datetime import datetime
from typing import Literal, ClassVar

TaskStatus = Literal["nao iniciado", "em andamento", "finalizado"]
TaskPriority = Literal["baixa", "media", "alta"]

class CriarTarefa(MainBaseModel):
    titulo: str
    descricao: str
    nivel_prioridade: TaskPriority
    data_inicio: datetime
    data_termino: datetime
    status: TaskStatus

    @model_validator(mode="after") #Roda este método automáticamente sempre que um objeto desssa classe ser criado.
    # Com o mode = after o método roda depois que o pydantic já validou os campos individuais
    def validacao_data(self):
        if self.data_inicio > self.data_termino:
            raise ValueError("A data de inicio não pode ser maior que a de fim")
        return self 

class Task(DbModel, CriarTarefa): #herda de entrada e da lib de banco. 
    _collection: ClassVar = "task"
    owner_id: str



    

