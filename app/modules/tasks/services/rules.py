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



    






























































































































    