# Ponto de entrada da API: cria o app, pendura os routers de cada módulo e configura CORS e logs.
# É este objeto 'app' que o servidor (uvicorn) procura para rodar a API.
from fastapi import FastAPI
from app.modules.tasks.routers.main_routers import router as tasks_router
from app.modules.users.routers.main_routers import router as users_router
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
import logging

app = FastAPI() #criando objeto da classe fastAPI, podendo ser qualquer variável.

# Cada módulo (tasks, users) tem o seu próprio router. Aqui eles são ligados ao app com um prefixo:
# todas as rotas de tarefas começam com /tasks e as de usuários com /users. Assim o main não precisa conhecer cada rota.
# As tags só agrupam as rotas na documentação (/docs).
app.include_router(
    router=tasks_router,
    prefix="/tasks",
    tags=["Tasks"]
)

app.include_router(
    router=users_router,
    prefix="/users",
    tags=["Users"]
)

# O middleware é um código que roda em toda requisição, antes da rota. É como um porteiro do prédio inteiro, e não de uma sala só.
# CORS: por segurança, o navegador bloqueia um site (ex.: o frontend em localhost:3000) de chamar uma API que está em outro endereço.
# Aqui liberamos só as origens de settings.CORS_ORIGINS, só os métodos que a API usa e só os cabeçalhos necessários
# (Authorization para mandar o token JWT, Content-Type para mandar JSON). Sem isso, um frontend separado não conseguiria usar a API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

# Configura os logs uma vez só, para a aplicação inteira. Cada arquivo cria o seu com logging.getLogger(__name__),
# e o %(name)s no formato mostra de qual arquivo veio a mensagem. Nível INFO: aparecem os logger.info e os logger.warning.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

