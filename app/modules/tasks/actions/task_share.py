from app.core.database import db
from app.modules.tasks.models.task import CompartilharTarefa, Compartilhamento
from app.modules.users.models.user_db import User
from app.modules.tasks.services.find_tasks import buscar_tarefa_com_acesso
from fastapi import HTTPException

async def task_share(id: str, dados: CompartilharTarefa, user: User):
    tarefa = await buscar_tarefa_com_acesso(id, user, "dono")
     # Achar a convidada pelo e-mail
    convidado = await db.find_one(Model=User, query=User.email == dados.email)

    # A dona já tem acesso total. Colocá-la na própria lista não faria sentido, e ainda poderia causar confusão (ela apareceria como "leitura" na própria tarefa). É um dado inválido, por isso 400.
    if convidado is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    convidado_id = str(convidado.id)
    if convidado_id == tarefa.owner_id:
        raise HTTPException(status_code=400, detail="Não é possível compartilhar uma tarefa com você mesmo")

#   Pense no caso: a Ana já compartilhou com a Maria como leitura, e agora quer mudar para edição. Se só fizéssemos o append, a Maria apareceria duas vezes na lista, uma com cada permissão. Por isso:
#   a primeira linha é uma list comprehension com filtro: "fique com todos os compartilhamentos, exceto o da Maria". O if no final da comprehension decide quem entra na lista nova. Se a Maria não estava na lista, nada muda;
#   a segunda linha coloca a Maria uma única vez, com a permissão nova.
#   O resultado é que compartilhar de novo atualiza a permissão, sem nunca duplicar. Essa técnica, de "remover e depois colocar", é uma forma simples de fazer um upsert (atualizar, se existir; inserir, se não existir).
    tarefa.compartilhamentos = [c for c in tarefa.compartilhamentos if c.user_id != convidado_id]
    tarefa.compartilhamentos.append(Compartilhamento(user_id=convidado_id, permissao=dados.permissao))

    await db.save(tarefa)
    return tarefa