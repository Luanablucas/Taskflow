# 01 - Configuração e banco

Este documento cobre a "infraestrutura" da API: o arquivo que cria o app (main.py), as configurações lidas do .env (config.py), a conexão com o MongoDB (database.py), o envio de e-mail (email.py), o utilitário de texto (string.py) e os arquivos Docker. Também explica os conceitos do pyodmongo que aparecem em todos os models: DbModel, MainBaseModel, _collection, _indexes, índice TTL e tz_info. Leia antes o documento 00 - Visão geral.

## app/main.py - o ponto de entrada

### O que é / o que faz

É o arquivo que cria o objeto app, aquele que o uvicorn procura quando você roda uvicorn app.main:app. Ele liga os routers dos módulos, configura o CORS e configura os logs.

### Como funciona

1. Cria o app:

```python
app = FastAPI()
```

2. Pendura o router de cada módulo com um prefixo e uma tag (app/main.py):

```python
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
```

- prefix: toda rota do router de tarefas ganha /tasks na frente. No router está escrito @router.get("/{id}"), mas o caminho final é /tasks/{id}.
- tags: só agrupam as rotas no Swagger (/docs), em "Tasks" e "Users".

3. Adiciona o middleware de CORS:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

4. Configura os logs uma única vez:

```python
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
```

### O que é um middleware e por que o CORS precisa dele

Middleware é um código que roda em toda requisição, antes da rota. É como o porteiro do prédio inteiro, e não de uma sala só.

CORS (Cross-Origin Resource Sharing) é uma regra do navegador: por segurança, um site num endereço (por exemplo, o frontend em http://localhost:3000) não pode chamar uma API em outro endereço (http://localhost:8000) a menos que a API diga "essa origem pode". Antes do pedido de verdade, o navegador manda um OPTIONS (o "preflight") perguntando; a API responde com o cabeçalho access-control-allow-origin se a origem estiver liberada.

- Sem o CORS, um frontend separado simplesmente não conseguiria usar a API pelo navegador.
- Por que liberar só o necessário: só as origens de CORS_ORIGINS, só os métodos que a API usa e só os cabeçalhos Authorization (para o token JWT) e Content-Type (para mandar JSON). A alternativa descartada seria allow_origins=["*"], que deixaria qualquer site do mundo chamar a API pelo navegador de quem está logado.
- Observação: o CORS só vale para navegadores. Ferramentas como curl, Postman e os testes ignoram essa regra.

### Por que logging.basicConfig aqui

Cada arquivo cria seu próprio registrador com logging.getLogger(__name__). O basicConfig, chamado uma vez no main, define o formato e o nível para todos. O %(name)s no formato mostra de qual arquivo veio a mensagem (por exemplo app.modules.users.actions.login). Com level=logging.INFO aparecem os logger.info e os logger.warning.

### Testes que cobrem

- test_cors_permite_origem_configurada e test_cors_bloqueia_origem_desconhecida (tests/utils/test_cors.py).
- Todos os testes de API passam pelo app, então os prefixos /tasks e /users são exercitados o tempo todo.

## app/core/config.py - as configurações

### O que é / o que faz

Define a classe Settings, que reúne todas as configurações da aplicação, e cria uma instância única chamada settings.

```python
class Settings(BaseSettings):
    SECRET_KEY: str
    MONGO_URI: str
    DB_NAME: str = "CRUD"
    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 1025
    EMAIL_FROM: str = "nao-responda@taskflow.dev"
    CORS_ORIGINS: list[str] = ["http://localhost:3000"]

    model_config = SettingsConfigDict(
        env_file=".env" )

settings = Settings()
```

### Como funciona

1. O BaseSettings (do pacote pydantic-settings) procura cada campo pelo mesmo nome nas variáveis de ambiente do sistema e no arquivo .env (por causa do env_file=".env").
2. Ele converte o tipo sozinho: SMTP_PORT vira int, CORS_ORIGINS vira lista (por isso no .env ela é escrita em JSON, por exemplo CORS_ORIGINS=["https://meusite.com"]).
3. Campos sem valor padrão (SECRET_KEY e MONGO_URI) são obrigatórios: se não estiverem definidos, a API nem sobe (erro de validação ao criar Settings()).
4. Variável de ambiente do sistema tem prioridade sobre o .env. É isso que os testes usam: definem os.environ["DB_NAME"] = "taskflow_test" e o valor do .env é ignorado.
5. settings = Settings() roda uma vez, quando o arquivo é importado pela primeira vez. Todos os outros arquivos fazem from app.core.config import settings e usam o mesmo objeto.

### Por que foi feito assim

- Segredos (SECRET_KEY) e endereços (MONGO_URI) mudam de máquina para máquina e não podem ir para o Git. Por isso ficam no .env, que está no .gitignore.
- A alternativa descartada seria escrever os valores direto no código ou usar os.getenv espalhado pelos arquivos, sem conversão de tipo nem erro claro quando falta algo.

## app/core/database.py - a conexão com o MongoDB

### O que é / o que faz

Cria o objeto db, a conexão única com o Mongo, compartilhada pela API inteira.

```python
db = AsyncDbEngine(mongo_uri=settings.MONGO_URI, db_name=settings.DB_NAME)
```

### Como funciona

- O AsyncDbEngine é do pyodmongo e roda por cima do Motor, o driver assíncrono do MongoDB. "Assíncrono" quer dizer que as operações usam await: enquanto a API espera o banco responder, ela pode atender outras requisições.
- Todos os arquivos fazem from app.core.database import db e usam os métodos dele: db.save(objeto), db.find_one(Model=..., query=...), db.find_many(..., paginate=True).
- Um único objeto: abrir uma conexão nova a cada pedido seria lento; o cliente do Mongo mantém um "pool" de conexões reaproveitadas.

### O que é db._db[...]

Dentro do AsyncDbEngine existe o atributo _db, que é o banco "cru" do Motor (o pyodmongo o cria com self._db = self._client[db_name]). db._db["task"] devolve a coleção task do Motor, com todos os métodos do driver.

O código usa esse acesso direto em dois lugares:

- No painel de estatísticas, porque o pyodmongo não tem um atalho para aggregation (app/modules/tasks/actions/get_stats.py):

```python
resultado = await db._db[Task._collection].aggregate(pipeline).to_list(length=None)
```

- Nos testes, para apagar coleções (drop()), mudar datas no banco (update_many) e ler índices (index_information()).

O sublinhado no começo do nome (_db) é uma convenção do Python para "interno, use com cuidado". Funciona, mas se uma versão nova do pyodmongo mudar esse nome, esses trechos quebram.

## DbModel x MainBaseModel

O pyodmongo oferece duas classes base, e o projeto usa as duas com papéis bem separados.

| | DbModel | MainBaseModel |
|---|---|---|
| O que representa | Um documento salvo no Mongo | Um "formato" de dados de entrada ou saída |
| Tem coleção? | Sim (_collection) | Não |
| Campos automáticos | id, created_at, updated_at | Nenhum |
| Pode usar db.save / db.find_one? | Sim | Não |
| Exemplos | User, Task, RefreshToken, PasswordReset, EmailVerification, RateLimit | SignUp, UserResponse, AuthMessage, CriarTarefa, EditarTarefa, Subtarefa, Compartilhamento |

Por que separar:

- O formato de entrada protege o banco: o SignUp só tem name, phone, email e password, então o cliente não consegue mandar tentativas_falhas ou email_verificado no corpo do cadastro.
- O formato de saída protege a resposta: o UserResponse não tem password, então o hash nunca sai.
- Subtarefa e Compartilhamento são MainBaseModel porque ficam embutidos dentro da tarefa; não têm coleção própria.

Observação: todo DbModel ganha created_at e updated_at, preenchidos pelo próprio pyodmongo a cada save.

## _collection e _indexes

São configurações da classe, declaradas com ClassVar para o Pydantic entender que não são campos do documento.

- _collection: o nome da coleção no Mongo. Exemplo: em User, _collection: ClassVar = "users"; em Task, "task".
- _indexes: a lista de índices que o pyodmongo cria na coleção. Índice é como o sumário de um livro: o Mongo acha os documentos sem ler a coleção inteira.

Como o pyodmongo decide os índices (confirmado no código do pyodmongo, engines.py):

- Se a classe declara _indexes, ele usa só essa lista.
- Se não declara, ele monta a lista a partir dos Field(index=True), Field(unique=True) e Field(text_index=True) dos campos.
- Os índices são criados (create_indexes) a cada db.save daquela coleção; se já existem, o Mongo não faz nada.

Exemplos:

- User não declara _indexes, então o Field(index=True, unique=True) do e-mail vira um índice único: o próprio Mongo impede dois usuários com o mesmo e-mail.
- Task declara _indexes à mão (índice composto owner_id + status + data_termino e índice de texto em titulo + descricao). Por isso o Field(text_index=True) que aparece em descricao não tem efeito (veja o documento 10 - Limitações conhecidas).

## Índice TTL

TTL significa "time to live" (tempo de vida). Um índice TTL faz o Mongo apagar documentos sozinho quando uma data passa. É a "faxineira que passa a cada ~1 minuto".

```python
_indexes: ClassVar = [
    IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
]
```

- expireAfterSeconds=0 quer dizer "apague assim que passar o horário guardado em expira_em".
- É usado em PasswordReset, EmailVerification, RefreshToken e RateLimit: códigos e contadores vencidos não ficam acumulando no banco.
- O processo do Mongo que apaga roda mais ou menos a cada 60 segundos. Então um documento vencido pode continuar existindo por até ~1 minuto. Por isso o código também compara a data por conta própria (por exemplo, reset.expira_em < agora no reset_password). O TTL é a limpeza; a comparação no código é a regra.

## tz_info e datas

O MongoDB guarda datas em UTC, mas devolve as datas "sem fuso" (naive, no vocabulário do Python). Comparar uma data sem fuso com datetime.now(timezone.utc), que tem fuso, dá erro no Python: "can't compare offset-naive and offset-aware datetimes".

Duas soluções aparecem no projeto:

- Nas actions de usuários, a busca é feita com tz_info=timezone.utc, que faz o pyodmongo devolver as datas já com fuso:

```python
refresh = await db.find_one(
    Model=RefreshToken,
    query=RefreshToken.token_hash == token_hash,
    tz_info=timezone.utc,
)
```

- Nas tarefas, o validator garantir_utc (services/normalize.py) coloca UTC em qualquer data que chegue sem fuso, seja do cliente, seja do banco.

Outro detalhe: o Mongo guarda datas com precisão de milissegundos. Uma data com microssegundos não volta exatamente igual depois de salva. Os testes levam isso em conta (veja o documento 09 - Testes).

## app/core/email.py - envio de e-mail

### O que é / o que faz

A função enviar_email(para, assunto, corpo) envia um e-mail de texto simples por SMTP.

```python
def enviar_email(para: str, assunto: str, corpo: str):
    mensagem = EmailMessage()
    mensagem["From"] = settings.EMAIL_FROM
    mensagem["To"] = para
    mensagem["Subject"] = assunto
    mensagem.set_content(corpo)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as servidor:
        servidor.send_message(mensagem)
```

### Como funciona

1. O EmailMessage (biblioteca padrão do Python) monta a mensagem no formato correto, com remetente, destinatário e assunto.
2. O smtplib.SMTP abre a conexão com o servidor de e-mail (em desenvolvimento, o Mailpit em localhost:1025).
3. O with fecha a conexão sozinho no final, mesmo se der erro no meio.

### Por que foi feito assim

- O Mailpit captura os e-mails sem entregá-los: dá para testar cadastro e reset de senha sem e-mail real, olhando tudo em http://localhost:8025.
- smtplib vem com o Python, então não foi preciso instalar nada.
- Limitação: o smtplib é síncrono (não tem await). Enquanto o e-mail está sendo enviado, a API inteira fica parada esperando. Em produção é comum enviar e-mails em segundo plano. Veja o documento 10 - Limitações conhecidas.

### Quem usa

- create_user (código de verificação de e-mail) e forgot_password (código de reset de senha).
- Nos testes a função é trocada por uma falsa (monkeypatch), então nenhum e-mail é enviado.

## app/utils/string.py

```python
def to_lower_case(value: str) -> str:
    return value.lower()
```

- O que faz: devolve o texto em minúsculas.
- Onde é usado: nos validators de e-mail (SignUp, EsqueciSenha, CompartilharTarefa), no login, nas tags das tarefas e no filtro por tag.
- Por quê: "Ana@Email.com" e "ana@email.com" precisam ser o mesmo usuário; sem isso daria para criar duas contas só mudando maiúsculas.
- Teste que cobre: test_to_lower_case_deixa_minuscula (tests/utils/test_string.py).

## Dockerfile

```dockerfile
FROM python:3.13-slim
WORKDIR /crud
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
RUN groupadd dev && useradd --gid dev luana
USER luana
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Passo a passo:

1. Parte de uma imagem pequena do Python 3.13.
2. Copia o requirements.txt primeiro e instala as dependências. Fazer isso antes de copiar o código aproveita o cache do Docker: se só o código mudar, a instalação não roda de novo.
3. Copia só a pasta app (os testes não vão para a imagem).
4. Cria um usuário comum e roda a API com ele, e não como root: se alguém invadir o container, tem menos poder.
5. Sobe o uvicorn em 0.0.0.0 (aceita conexões de fora do container) na porta 8000, sem --reload (isso é só para desenvolvimento).

Observação: o .dockerignore exclui o .env da imagem, de propósito. Ao rodar o container, as variáveis (SECRET_KEY, MONGO_URI...) precisam ser passadas de fora, por exemplo com docker run --env-file .env.

## docker-compose.yml

```yaml
services:
  mongodb:
    image: mongo:8
    container_name: mongodb
    ports:
      - 27017:27017
    volumes:
      - mongo-data:/data/db
  mailpit:
    image: axllent/mailpit
    container_name: mailpit
    ports:
    - 1025:1025
    - 8025:8025

volumes:
  mongo-data:
```

- mongodb: o banco, na porta padrão 27017. O volume mongo-data guarda os dados fora do container, então eles sobrevivem a um docker compose down.
- mailpit: 1025 é a porta SMTP (por onde a API envia), 8025 é a interface web.
- A API não está no compose: em desenvolvimento ela roda direto na máquina com uvicorn --reload.

## Resumo em 5 pontos

- main.py cria o app, liga os routers com os prefixos /tasks e /users, configura o CORS (necessário para um frontend em outro endereço) e os logs.
- config.py lê o .env com pydantic-settings; SECRET_KEY e MONGO_URI são obrigatórias, e variável de ambiente vence o .env (é assim que os testes usam taskflow_test).
- database.py cria um único db (AsyncDbEngine sobre o Motor); db._db[...] é o acesso cru ao Motor, usado no stats e nos testes.
- DbModel vira documento (com _collection, _indexes, id, created_at, updated_at); MainBaseModel é só formato. Índices TTL apagam documentos vencidos a cada ~60s, por isso o código também compara datas, e tz_info=timezone.utc devolve datas com fuso.
- email.py usa smtplib, que é síncrono e trava a API durante o envio; em desenvolvimento os e-mails vão para o Mailpit (http://localhost:8025).
