from pyodmongo import DbModel, MainBaseModel, Field
from pydantic import model_validator, field_validator
from datetime import datetime, timezone
from typing import Literal, ClassVar
from app.utils.string import to_lower_case

TaskStatus = Literal["nao iniciado", "em andamento", "finalizado"]
TaskPriority = Literal["baixa", "media", "alta"]

class CriarTarefa(MainBaseModel):
    titulo: str = Field(max_length=120, min_length=3)
    descricao: str
    nivel_prioridade: TaskPriority
    data_inicio: datetime
    data_termino: datetime
    tags: list[str] = Field(default=[], max_length=5)

    @model_validator(mode="after") #Roda este método automáticamente sempre que um objeto desssa classe ser criado.
    # Com o mode = after o método roda depois que o pydantic já validou os campos individuais
    def validacao_data(self):
        if self.data_inicio > self.data_termino:
            raise ValueError("A data de inicio não pode ser maior que a de fim")
        return self 

    # Coloca o UTC nas datas que chegam sem fuso
    @field_validator("data_inicio", "data_termino", mode="after")
    @classmethod
    def garantir_utc(cls, value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value

    @field_validator("tags", mode="after")
    @classmethod
    def tags_minusculas(cls, value):
        return [to_lower_case(tag) for tag in value]
       
        
class Task(DbModel, CriarTarefa): #herda de entrada e da lib de banco. 
    _collection: ClassVar = "task"
    owner_id: str
    status: TaskStatus = "nao iniciado"
    concluida_em: datetime | None = None #O campo começa vazio



    

