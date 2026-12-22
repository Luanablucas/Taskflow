from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, Request
from app.core.database import db 
from app.modules.users.models.rate_limit import RateLimit
import logging
import math

logger = logging.getLogger(__name__)


# Rate limit por IP com janela fixa, guardado no Mongo (coleção rate_limits).
# limitar(...) é uma 'fábrica': recebe a configuração (nome da rota, máximo de pedidos, tamanho da janela em segundos)
# e devolve a função verificar, que é a dependência que o FastAPI roda antes da rota. A função de dentro 'lembra'
# dos valores de fora (closure), então cada rota usa a sua própria configuração.
# No router ela entra em dependencies=[Depends(...)] porque a rota não precisa de nenhum valor de volta:
# a dependência só barra com 429 ou deixa passar.
def limitar(nome: str, maximo: int, segundos: int):
    async def verificar(request: Request):
        #O Request do FastAPI traz os dados da conexão, incluindo o IP de quem pediu (request.client.host).
        #Em casos raros, o request.client pode vir vazio. O if/else evita um erro nesses casos: todos os pedidos sem IP dividem o mesmo contador, "desconhecido".
        ip = request.client.host if request.client else "desconhecido"
        #Chave = f"{nome}:{ip}" monta a chave, por exemplo "login:189.40.12.7"
        chave = f"{nome}:{ip}"
        agora= datetime.now(timezone.utc)

        registro = await db.find_one(
            Model=RateLimit, 
            query=RateLimit.chave == chave, tz_info=timezone.utc,
            )
        
        #Antes de contar o pedido, preciso deixar a "página" desse IP em ordem.
        #A página guarda duas coisas: quantos pedidos ele já fez (contador)
        #e até que horas essa contagem vale (expira_em).

        #Caso 1: não existe página para esse IP (é a primeira vez que ele chama essa rota).
        #Então crio uma página nova: contador começa em 0 e vale por X segundos a partir de agora.
        if registro is None:
            registro = RateLimit(chave=chave, expira_em=agora + timedelta(seconds=segundos))

        #Caso 2: a página existe, mas o horário dela já passou (a contagem é antiga e não vale mais).
        #Então zero o contador e marco um novo horário, usando a MESMA página
        #(se eu criasse outra, esse IP ficaria com duas páginas no banco).
        #Obs: o Mongo apaga páginas vencidas sozinho (TTL), mas só a cada ~1 minuto,
        #por isso eu mesma confiro o horário aqui, sem esperar por ele.

        elif registro.expira_em <= agora:
            registro.contador = 0
            registro.expira_em = agora + timedelta(seconds=segundos)

        #Caso 3: a página existe e ainda está valendo.
        #Não preciso fazer nada: sigo com o contador que já estava salvo.

        #Checa antes de somar. Com maximo=10, os pedidos 1 a 10 passam (o contador vai de 0 a 10), e o 11º encontra o contador em 10: 429.
        if registro.contador >= maximo:

            #Calcula quantos segundos faltam para a janela acabar, por exemplo 37.4.
            espera = math.ceil((registro.expira_em - agora).total_seconds())

            #Se alguém estiver atacando, aqui mostra o log de atividades.
            logger.warning("Rate limit excedido: rota=%s ip=%s", nome, ip)
            raise HTTPException(
                status_code=429,
                detail="Muitas tentativas. Tente novamente em instantes",
                #Coloca esse número num cabeçalho da resposta. 
                #O Retry-After é um padrão do HTTP: um app bem feito lê esse cabeçalho e espera sozinho, sem precisar entender a mensagem em português.
                headers={"Retry-After": str(espera)},
            )

        #O pedido foi aceito, então ele conta. Isso só acontece depois da checagem: 
        #Um pedido recusado com 429 não soma ao contador
        registro.contador += 1
        # Limitações conhecidas: ler, somar e salvar são passos separados (não é atômico), então pedidos ao mesmo tempo
        # podem ler o mesmo contador e passar um pouco do limite. E atrás de um proxy (nginx, load balancer) o
        # request.client.host seria o IP do proxy, e todo mundo dividiria o mesmo contador.
        await db.save(registro)

    return verificar

    


