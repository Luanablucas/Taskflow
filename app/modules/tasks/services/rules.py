transicoes_status = {
 "nao iniciado": ["em andamento"],
 "em andamento": ["nao iniciado", "finalizado"],
 "finalizado": ["em andamento"]
}

def pode_mudar(atual: str, novo:str) -> bool:
    return novo in transicoes_status[atual]

def pode_finalizar(subtarefas) -> bool:
    return all(sub.concluida for sub in subtarefas)