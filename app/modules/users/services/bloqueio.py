import math

# Regras do bloqueio de login por senha errada (usadas em actions/login.py): 5 erros seguidos bloqueiam a conta por 15 minutos.
MAX_TENTATIVAS = 5
MINUTOS_BLOQUEIO = 15

# Calcula quantos minutos faltam para o desbloqueio, para a mensagem do 423.
def minutos_restantes(bloqueado_ate, agora):
    segundos = (bloqueado_ate - agora).total_seconds()
    return math.ceil(segundos / 60)

# Constantes em MAIÚSCULAS são uma convenção do Python para "valor fixo, não mude". E, se um dia o bloqueio mudar para 30 minutos, você troca num lugar só.
# Subtrair duas datas dá um timedelta (a diferença entre elas), e o .total_seconds() converte essa diferença em segundos.
# O math.ceil arredonda para cima. Faltando 14 minutos e 10 segundos, a mensagem diz "15 minutos", e não "14". Senão, a pessoa voltaria cedo demais e levaria outro 423.