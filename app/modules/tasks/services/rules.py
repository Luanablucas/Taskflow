from dateutil.relativedelta import relativedelta

# Regras de negócio "puras": funções que só recebem valores e devolvem uma resposta,
# sem banco, sem FastAPI e sem HTTPException. Assim dá para testar tudo sem subir o Mongo
# (tests/utils/test_rules.py). Quem transforma o "False" em erro HTTP são as actions.
# IMPORTANTE: este arquivo não pode importar task.py, porque task.py já importa daqui
# (esta_atrasada). Um importaria o outro = import circular. Por isso as funções recebem
# os campos soltos (status, subtarefas, owner_id...) em vez da Task inteira.

# Tabela de transições: para cada status atual, a lista de status para onde ele pode ir.
# Ex.: não dá para pular de "nao iniciado" direto para "finalizado"; e uma finalizada só
# pode ser reaberta para "em andamento". Uma tabela é mais fácil de ler e mudar do que vários ifs.
transicoes_status = {
 "nao iniciado": ["em andamento"],
 "em andamento": ["nao iniciado", "finalizado"],
 "finalizado": ["em andamento"]
}

# Mudar para o mesmo status também dá False (ele não está na própria lista), e a action devolve 409.
def pode_mudar(atual: str, novo:str) -> bool:
    return novo in transicoes_status[atual]

# all() devolve True só se TODAS estiverem concluídas. Com lista vazia, all() dá True:
# uma tarefa sem subtarefas pode ser finalizada normalmente.
def pode_finalizar(subtarefas) -> bool:
    return all(sub.concluida for sub in subtarefas)

# Recebe o "agora" como parâmetro (em vez de chamar datetime.now() aqui dentro) para que o teste
# possa escolher a data que quiser e o resultado seja sempre o mesmo.
# Finalizada nunca conta como atrasada, mesmo que o prazo já tenha passado.
def esta_atrasada(data_termino, status, agora) -> bool:
    return data_termino < agora and status != "finalizado"

# Dicionário que liga cada frequência ao "tamanho do pulo"

INTERVALOS_RECORRENCIA = {
    "diaria": relativedelta(days=1),
    "semanal": relativedelta(weeks=1),
    "mensal": relativedelta(months=1), 
}
# Por que relativedelta e não timedelta? timedelta não sabe o que é "1 mês" (os meses têm
# tamanhos diferentes). O relativedelta avança o mês do calendário e, se o dia não existir,
# usa o último dia do mês: 31/01 + 1 mês = 28/02 (ou 29/02 em ano bissexto).

# Função que recebe uma data e uma recorrência, exemplo (mensal)

def proxima_data(data, recorrencia):

    # Busca no dicionário o pulo daquela frequência. Com "mensal", devolve relativedelta(months=1).
    return data + INTERVALOS_RECORRENCIA[recorrencia]

#Dicionário para definir os tipos de acesso.
# Os números criam uma ordem: quem tem um nível maior pode tudo o que os menores podem.
# Assim "precisa de pelo menos edição" vira uma simples comparação de números (>=).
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

# Ex.: tem_acesso("edicao", "leitura") -> 2 >= 1 -> True; tem_acesso("leitura", "dono") -> 1 >= 3 -> False.
def tem_acesso(acesso, minimo) -> bool:
    return NIVEIS_DE_ACESSO[acesso] >= NIVEIS_DE_ACESSO[minimo]



    






























































































































    