from pyodmongo import DbModel, MainBaseModel, Field
from pymongo import IndexModel, ASCENDING, TEXT
from pydantic import model_validator, field_validator, computed_field, EmailStr
from datetime import datetime, timezone
from typing import Literal, ClassVar
from app.modules.tasks.services.normalize import tags_em_minusculas, garantir_utc
from app.utils.string import to_lower_case
from app.modules.tasks.services.rules import esta_atrasada
from bson import ObjectId

# Modelos do módulo de tarefas.
# Regra geral do pyodmongo: DbModel = o que é salvo no Mongo (tem _collection e id);
# MainBaseModel = só "formatos" de entrada/saída, que nunca viram documento sozinhos.
# Por isso há um model de entrada (CriarTarefa), um de banco (Task) e um de edição parcial (EditarTarefa).

# Literal limita o campo a esses valores exatos: se vier outro texto, o FastAPI já responde 422
# sozinho, sem precisarmos escrever um if para cada valor inválido.
TaskStatus = Literal["nao iniciado", "em andamento", "finalizado"]
TaskPriority = Literal["baixa", "media", "alta"]
TaskOrdenacao = Literal["data_termino", "data_inicio", "titulo"]
TaskOrdem = Literal["asc", "desc"]
TaskRecorrencia = Literal["diaria", "semanal", "mensal"]
TaskPermissao = Literal["leitura", "edicao"]

# Formato do corpo do POST /tasks.
# O status sempre começa "nao iniciado" e o dono é sempre quem está logado (vem do token).
class CriarTarefa(MainBaseModel):
    titulo: str = Field(max_length=120, min_length=3)
    # Atenção: esse text_index=True hoje não tem efeito. Como a Task declara _indexes à mão,
    # o pyodmongo deixa de criar o índice de texto automático; quem vale é o índice "texts" lá embaixo.
    descricao: str = Field(text_index=True)
    nivel_prioridade: TaskPriority
    data_inicio: datetime
    data_termino: datetime
    tags: list[str] = Field(default=[], max_length=5) # max_length numa lista limita a quantidade de itens (no máximo 5 tags)
    recorrencia: TaskRecorrencia | None = None 

    # Por que a checagem de "data no passado" NÃO fica aqui? Porque a Task herda esta classe e
    # o pyodmongo revalida a Task toda vez que lê do banco. Uma tarefa criada ontem para hoje
    # passaria a dar erro só de ser lida amanhã. Por isso essa regra mora nas actions de criar/editar.
    # Já "início antes do fim" é verdade para sempre, então pode ficar no model.
    @model_validator(mode="after") # Roda este método automáticamente sempre que um objeto desssa classe ser criado.
    # Com o mode = after o método roda depois que o pydantic já validou os campos individuais
    def validacao_data(self):
        if self.data_inicio > self.data_termino:
            raise ValueError("A data de inicio não pode ser maior que a de fim")
        return self 

    # Coloca o UTC nas datas que chegam sem fuso
    # Isso também vale para as datas lidas do banco (o Mongo devolve datas sem fuso), o que
    # evita o erro do Python ao comparar data "com fuso" com data "sem fuso".
    @field_validator("data_inicio", "data_termino", mode="after")
    @classmethod
    def validar_datas(cls, value):
        return garantir_utc(value)

    # Tags sempre em minúsculas: assim "Trabalho" e "trabalho" viram a mesma tag e o filtro por tag funciona.
    @field_validator("tags", mode="after")
    @classmethod
    def tags_minusculas(cls, value):
        return tags_em_minusculas(value)

# Subtarefa fica EMBUTIDA dentro da tarefa (não tem coleção própria): ela só existe junto da tarefa-mãe,
# então é lida e salva junto, numa única operação. Por isso é MainBaseModel, e não DbModel.
# Como não é documento do Mongo, ela não ganha id automático; geramos um com ObjectId para poder
# editar/excluir uma subtarefa específica pela URL.
class Subtarefa(MainBaseModel):
    id: str = Field(default_factory=lambda: str (ObjectId()))
    titulo: str = Field(min_length=1, max_length=120)
    concluida: bool = False 

# user_id: com quem a tarefa foi compartilhada.
# permissao: o que essa pessoa pode fazer.
class Compartilhamento(MainBaseModel):
    user_id: str
    permissao: TaskPermissao

# Corpo do POST /tasks/{id}/compartilhamentos. Só existe "leitura" ou "edicao": "dono" não pode
# ser dado a ninguém, porque a tarefa tem um único dono (o owner_id).
class CompartilharTarefa(MainBaseModel):
    email: EmailStr
    permissao: TaskPermissao

    # Minúsculo para bater com o e-mail salvo no cadastro, que também é guardado em minúsculas.
    @field_validator("email", mode="after")
    @classmethod
    def email_minusculo(cls, value):
        return to_lower_case(value)

    
class CriarSubtarefa(MainBaseModel):
    titulo: str = Field(min_length=1, max_length=120)

# Herdar de CriarTarefa evita repetir os campos e os validadores (datas, tags) no model do banco.
class Task(DbModel, CriarTarefa): # Herda de entrada e da lib de banco. 
    _collection: ClassVar = "task"
    # Índices = "sumários" que o Mongo mantém para achar documentos sem ler a coleção inteira.
    # ClassVar avisa ao pydantic que isso é configuração da classe, e não um campo da tarefa.
    _indexes: ClassVar = [
        # Índice composto na mesma ordem da consulta mais comum: "as minhas tarefas" (owner_id),
        # filtradas por status e ordenadas/filtradas por prazo (data_termino, ex.: atrasadas).
        IndexModel(
            [("owner_id", ASCENDING), ("status", ASCENDING), ("data_termino", ASCENDING)],
            name="owner_status_termino",
        ),
        # Índice de texto: é ele que permite a busca com text() no título e na descrição.
        # O Mongo só aceita UM índice de texto por coleção, por isso os dois campos vão no mesmo.
        IndexModel([("titulo", TEXT), ("descricao", TEXT)], name="texts"),
    ]
    owner_id: str # guardado como texto (str(user.id)); por isso todas as comparações de dono usam str(user.id)
    status: TaskStatus = "nao iniciado" # toda tarefa nova começa aqui; mudar status só pela rota própria (com a tabela de transições)
    concluida_em: datetime | None = None #O campo começa vazio
    subtarefas: list[Subtarefa] = []
    # Soft delete: em vez de apagar o documento, marcamos a data. None = tarefa ativa.
    # Assim dá para restaurar depois (rota /restore), e todas as buscas filtram deletado_em == None.
    deletado_em: datetime | None = None
    # Só usado em tarefas recorrentes: guarda o id da próxima ocorrência já criada.
    # Serve de "trava" para não criar outra cópia se a tarefa for reaberta e finalizada de novo.
    proxima_ocorrencia_id: str | None = None
    compartilhamentos: list[Compartilhamento] = []
    #Começa vazia: uma tarefa nova não é compartilhada com ninguém. As tarefas antigas do banco também ficam com a lista vazia, pelo valor padrão.

    # Campo calculado: não é salvo no banco, é recalculado toda vez que a tarefa vira JSON.
    # Se fosse salvo, ficaria desatualizado (uma tarefa "em dia" hoje pode estar atrasada amanhã).
    # A regra em si fica em rules.py, que é uma função pura e fácil de testar.
    @computed_field
    @property
    def atrasada(self) -> bool:
        return esta_atrasada(self.data_termino, self.status, datetime.now(timezone.utc))

# Corpo do PATCH /tasks/{id}: edição parcial. Só os campos enviados mudam (a action usa exclude_none).
# Não tem status aqui de propósito: status só muda pela rota /status, que respeita as transições.
# Também não herda de CriarTarefa, porque lá os campos são obrigatórios e aqui são todos opcionais.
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







    


    

