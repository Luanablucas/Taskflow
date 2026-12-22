from pyodmongo import DbModel, MainBaseModel, Field
from pymongo import IndexModel, ASCENDING, TEXT
from pydantic import model_validator, field_validator, computed_field, EmailStr
from datetime import datetime, timezone
from typing import Literal, ClassVar
from app.modules.tasks.services.normalize import tags_em_minusculas, garantir_utc
from app.utils.string import to_lower_case
from app.modules.tasks.services.rules import esta_atrasada
from bson import ObjectId

TaskStatus = Literal["nao iniciado", "em andamento", "finalizado"]
TaskPriority = Literal["baixa", "media", "alta"]
TaskOrdenacao = Literal["data_termino", "data_inicio", "titulo"]
TaskOrdem = Literal["asc", "desc"]
TaskRecorrencia = Literal["diaria", "semanal", "mensal"]
TaskPermissao = Literal["leitura", "edicao"]

class CriarTarefa(MainBaseModel):
    titulo: str = Field(max_length=120, min_length=3)
    descricao: str = Field(text_index=True)
    nivel_prioridade: TaskPriority
    data_inicio: datetime
    data_termino: datetime
    tags: list[str] = Field(default=[], max_length=5)
    recorrencia: TaskRecorrencia | None = None

    @model_validator(mode="after") #Roda este método automáticamente sempre que um objeto desssa classe ser criado.
    # Com o mode = after o método roda depois que o pydantic já validou os campos individuais
    def validacao_data(self):
        if self.data_inicio > self.data_termino:
            raise ValueError("A data de inicio não pode ser maior que a de fim")
        return self 

    # Coloca o UTC nas datas que chegam sem fuso
    @field_validator("data_inicio", "data_termino", mode="after")
    @classmethod
    def validar_datas(cls, value):
        return garantir_utc(value)

    @field_validator("tags", mode="after")
    @classmethod
    def tags_minusculas(cls, value):
        return tags_em_minusculas(value)

class Subtarefa(MainBaseModel):
    id: str = Field(default_factory=lambda: str (ObjectId()))
    titulo: str = Field(min_length=1, max_length=120)
    concluida: bool = False 

#user_id: com quem a tarefa foi compartilhada.
#permissao: o que essa pessoa pode fazer.
class Compartilhamento(MainBaseModel):
    user_id: str
    permissao: TaskPermissao

class CompartilharTarefa(MainBaseModel):
    email: EmailStr
    permissao: TaskPermissao

    @field_validator("email", mode="after")
    @classmethod
    def email_minusculo(cls, value):
        return to_lower_case(value)

    #Por que email, e não user_id? Quem compartilha sabe o e-mail da colega, mas não o id interno dela no banco. A rota vai converter o e-mail em id (no C3). Na lista, porém, guardamos o id: se a pessoa um dia trocar de e-mail, o compartilhamento continua valendo.
    
class CriarSubtarefa(MainBaseModel):
    titulo: str = Field(min_length=1, max_length=120)

class Task(DbModel, CriarTarefa): #Herda de entrada e da lib de banco. 
    _collection: ClassVar = "task"
    _indexes: ClassVar = [
        IndexModel(
            [("owner_id", ASCENDING), ("status", ASCENDING), ("data_termino", ASCENDING)],
            name="owner_status_termino",
        ),
        IndexModel([("titulo", TEXT), ("descricao", TEXT)], name="texts"),
    ]
    owner_id: str
    status: TaskStatus = "nao iniciado"
    concluida_em: datetime | None = None #O campo começa vazio
    subtarefas: list[Subtarefa] = []
    deletado_em: datetime | None = None
    proxima_ocorrencia_id: str | None = None
    compartilhamentos: list[Compartilhamento] = []
    #Começa vazia: uma tarefa nova não é compartilhada com ninguém. As tarefas antigas do banco também ficam com a lista vazia, pelo valor padrão.

    @computed_field
    @property
    def atrasada(self) -> bool:
        return esta_atrasada(self.data_termino, self.status, datetime.now(timezone.utc))

class EditarTarefa(MainBaseModel):
    titulo: str | None = Field(default=None, min_length=3, max_length=120)
    descricao: str | None = None
    nivel_prioridade: TaskPriority | None = None
    data_inicio: datetime | None = None
    data_termino: datetime | None = None
    tags: list[str] | None = Field(default=None, max_length=5)
    recorrencia: TaskRecorrencia | None = None

    #Todos none, pois são todos opcionais

    @field_validator("data_inicio", "data_termino", mode="after")
    @classmethod
    def validar_datas(cls, value):
        return garantir_utc(value)

    @field_validator("tags", mode="after")
    @classmethod
    def tags_minusculas(cls, value):
        return tags_em_minusculas(value)

class EditarSubtarefa(MainBaseModel):
    titulo: str | None = Field(default=None, min_length=1, max_length=120)
    concluida: bool | None = None







    


    

