from dateutil.relativedelta import relativedelta

transicoes_status = {
 "nao iniciado": ["em andamento"],
 "em andamento": ["nao iniciado", "finalizado"],
 "finalizado": ["em andamento"]
}

def pode_mudar(atual: str, novo:str) -> bool:
    return novo in transicoes_status[atual]

def pode_finalizar(subtarefas) -> bool:
    return all(sub.concluida for sub in subtarefas)

def esta_atrasada(data_termino, status, agora) -> bool:
    return data_termino < agora and status != "finalizado"

# Dicionário que liga cada frequência ao "tamanho do pulo"

INTERVALOS_RECORRENCIA = {
    "diaria": relativedelta(days=1),
    "semanal": relativedelta(weeks=1),
    "mensal": relativedelta(months=1), 
}

# Função que recebe uma data e uma recorrência, exemplo (mensal)

def proxima_data(data, recorrencia):

    # Busca no dicionário o pulo daquela frequência. Com "mensal", devolve relativedelta(months=1).
    return data + INTERVALOS_RECORRENCIA[recorrencia]

#Dicionário para definir os tipos de acesso.
NIVEIS_DE_ACESSO = {"leitura": 1, "edicao": 2, "dono": 3}

#  if owner_id == user_id: return "dono": se a pessoa é a dona, nem olha a lista. O return encerra a função ali mesmo.
#  O for: percorre a lista de compartilhamentos, procurando um com o user_id da pessoa. Se achar, devolve a permissão dele ("leitura" ou "edicao").
#  return None: se o for terminou sem achar nada, a pessoa não tem acesso. Só chega aqui quem não é dono e não está na lista.

def nivel_de_acesso(owner_id, compartilhamentos, user_id):
    if owner_id == user_id:
        return "dono"
    for compartilhamento in compartilhamentos:
        if compartilhamento.user_id == user_id:
            return compartilhamento.permissao
    return None

def tem_acesso(acesso, minimo) -> bool:
    return NIVEIS_DE_ACESSO[acesso] >= NIVEIS_DE_ACESSO[minimo]



    






























































































































    