# 04 - Segurança

Este documento reúne todos os mecanismos de segurança da API TaskFlow: senhas com bcrypt, JWT, tokens opacos guardados como hash, rotação e revogação do refresh token, bloqueio de conta, rate limit por IP, mensagens neutras, logs sem segredos, CORS e a regra de 404 versus 403 nas tarefas compartilhadas. Para cada um você encontra o que ele protege, como funciona, por que foi feito assim e quais testes o cobrem. Leia antes o documento 02 - Usuários: models e o documento 03 - Usuários: actions e rotas, porque aqui os models e as rotas são citados sem serem explicados de novo.

## Senhas com bcrypt e regras de força

### O que protege

Protege as senhas das pessoas **se o banco vazar**. Muita gente repete a mesma senha em vários sites; um vazamento de senhas puras comprometeria contas em outros lugares também.

### Como funciona

Tudo fica em `app/modules/users/services/passwords.py`:

```python
pwd_context = CryptContext(schemes=["bcrypt"])

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(password: str, hash: str):
    return pwd_context.verify(password, hash)
```

- Um **hash** é uma transformação de mão única: da senha se calcula o hash, mas do hash não dá para voltar à senha.
- No cadastro, na troca e no reset, o banco recebe só `hash_password(senha)`. A senha pura nunca é salva.
- No login e na troca de senha, `verify_password` calcula o hash da senha digitada e compara com o salvo.

O bcrypt tem duas características que o tornam próprio para senhas:

- **É lento de propósito**: calcular um hash leva uma fração de segundo. Para uma pessoa fazendo login, isso não se nota; para um atacante testando milhões de senhas contra um banco vazado, fica caríssimo.
- **Usa sal (salt)**: um valor aleatório misturado em cada hash e guardado dentro do próprio hash. Por isso a mesma senha gera hashes diferentes em duas contas, e o atacante não pode usar uma tabela pronta de "senha → hash". Para conferir, o passlib lê o sal que está dentro do hash salvo e usa o mesmo sal na senha digitada.

**Regras de força** (`validate_password`), checadas nos validators de `SignUp`, `PasswordChange` e `RedefinirSenha`:

- pelo menos uma letra maiúscula;
- pelo menos uma letra minúscula;
- pelo menos um número;
- pelo menos 8 caracteres.

A função lança `ValueError`, que o Pydantic transforma em **422** com a mensagem.

### Por que

- **Nunca guardar a senha pura** é a regra básica; criptografia reversível também foi descartada, porque quem tivesse a chave poderia ler todas as senhas.
- **bcrypt e não sha256** para senhas: sha256 é rápido demais (feito para verificar arquivos, não para resistir a tentativas), e as senhas são curtas e previsíveis. Mais sobre isso na seção de tokens opacos.
- **Regras num lugar só**: as três entradas de senha usam a mesma função, testada sem banco.

### Testes que cobrem

- `test_validate_password_valida_senha` e os quatro `test_validate_password_lanca_erro_para_senha_invalida_*` (em `test_password.py`)
- `test_senha_fraca_retorna_422`, `test_trocar_senha_fraca_retorna_422`
- `test_trocar_senha_retorna_204`, `test_reset_password_valido_troca_a_senha` (a senha nova funciona no login)

## JWT: o access token (a pulseira)

### O que protege

Protege as rotas que exigem login. Em vez de mandar e-mail e senha em toda requisição, a pessoa faz login uma vez e recebe uma "pulseira" que mostra em cada rota.

### Como funciona

Um **JWT** (JSON Web Token) é um texto em três partes separadas por pontos: `cabeçalho.conteúdo.assinatura`. O conteúdo (chamado de *payload*) aqui tem só duas informações:

- `sub` (subject): o id do usuário;
- `exp` (expiration): até quando vale, agora + 60 minutos.

```python
# app/modules/users/services/auth.py
secret_key = settings.SECRET_KEY
algorithm = "HS256"
token_expiration_minutes = 60

def create_access_token(token_data: dict):
    expire_date = datetime.now(timezone.utc) + timedelta(minutes=token_expiration_minutes)
    token_data["exp"] = expire_date
    return jwt.encode(claims=token_data, key=secret_key, algorithm=algorithm)
```

**O que é a assinatura**: a API calcula, com a `SECRET_KEY` (que vem do `.env`), uma "impressão digital" do cabeçalho + conteúdo e a cola no fim do token. Quando o token volta, a API recalcula a impressão e compara. Se alguém mudar uma letra do conteúdo (por exemplo, trocar o `sub` pelo id de outra pessoa), a assinatura não bate mais, e só quem tem a `SECRET_KEY` consegue gerar uma assinatura válida. `HS256` é uma assinatura **simétrica**: a mesma chave assina e confere.

Importante: o JWT é **assinado, não criptografado**. O conteúdo é só codificado em base64; qualquer pessoa com o token consegue ler o `sub` e o `exp`. Por isso nada sensível vai ali.

**Conferência em cada rota protegida** (`get_current_user`):

```python
async def get_current_user(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Token inválido")
        token_data = Token(sub=user_id)
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Token inválido")

    user_db = await db.find_one(Model=User, query=User.id == token_data.sub)
    if user_db is None:
        raise HTTPException(status_code=401, detail="Token inválido")
    return user_db
```

1. O `oauth2_scheme` lê o cabeçalho `Authorization: Bearer ...`. Sem ele, o próprio FastAPI responde 401.
2. `jwt.decode` confere a assinatura e o `exp`. Assinatura errada, token malformado ou vencido geram `JWTError` (o erro de vencido é um tipo de `JWTError`).
3. Pega o `sub` e busca o usuário no banco.
4. Devolve o `User` para a rota.

### Por que

- **Só `sub` e `exp`**: o conteúdo é legível; e o resto (nome, e-mail, verificação) pode mudar depois do login, então é melhor ler do banco.
- **60 minutos**: se uma pulseira vazar, ela vale pouco tempo. A sessão longa fica com o refresh token, que pode ser revogado.
- **A `SECRET_KEY` no `.env`**: quem tiver essa chave fabrica tokens de qualquer usuário. Ela nunca vai para o código nem para o Git.
- **Por que `get_current_user` ainda busca o usuário no banco, se o token já é válido?** Porque o JWT não sabe o que aconteceu depois que foi criado. Se o usuário foi apagado, o token dele ainda teria assinatura válida; a busca faz ele parar de funcionar na hora. E a rota recebe o usuário completo e atualizado.
- **A mesma mensagem 401 (`"Token inválido"`) para qualquer falha**: assinatura errada, vencido, sem `sub` ou usuário inexistente. Mensagens diferentes dariam pistas a quem está testando tokens forjados. (Exceção pequena: quando o cabeçalho nem é enviado, quem responde é o `OAuth2PasswordBearer`, com a mensagem padrão do FastAPI, `"Not authenticated"`.)

### Testes que cobrem

- `test_login_valido_retorna_200`
- `test_refresh_valido_devolve_tokens_novos` (o access token novo funciona no `/users/me`)
- Todos os testes que usam as fixtures `headers_a` e `headers_b` dependem do JWT funcionando.

## Tokens opacos guardados como hash sha256

### O que protege

Protege os códigos de reset de senha, de verificação de e-mail e os refresh tokens **se o banco vazar**. Com o código puro, alguém poderia trocar a senha de outra pessoa ou renovar a sessão dela.

### Como funciona

Um **token opaco** é um código aleatório que não carrega informação nenhuma dentro (ao contrário do JWT): ele só faz sentido porque a API o encontra no banco. Tudo fica em `app/modules/users/services/tokens.py`:

```python
def calcular_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

def gerar_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, calcular_hash(token)
```

- `gerar_token` cria 32 bytes aleatórios com o módulo `secrets` (próprio para segurança, ao contrário do `random`), o que dá uns 43 caracteres seguros para URL, e devolve o par `(puro, hash)`.
- O **puro** vai para a pessoa (por e-mail, ou na resposta do login/refresh).
- O **hash** vai para o banco, no campo `token_hash`.
- Quando o código volta, a action calcula `calcular_hash(código_recebido)` e busca no banco por esse hash.

| Token | Coleção | Validade | Uso único marcado em |
|---|---|---|---|
| Reset de senha | `password_resets` | 30 minutos | `usado_em` |
| Verificação de e-mail | `email_verifications` | 24 horas | `usado_em` |
| Refresh token | `refresh_tokens` | 7 dias | `revogado_em` |

**Validade e uso único**: toda action recusa o código se ele não existe, se já foi usado (ou revogado) ou se `expira_em < agora`. O índice TTL apaga os vencidos, mas o Mongo passa só a cada ~60 segundos (a faxineira), por isso a data também é conferida no código. Cada tipo fica na sua coleção, então um código de reset não serve como código de verificação.

### Por que hash

Pelo mesmo motivo das senhas: quem lê o banco vê só hashes, e um hash não serve para chamar `/reset-password` nem `/refresh`, porque a API vai calcular o hash do que receber (o hash do hash não está no banco).

### Por que sha256 aqui e bcrypt nas senhas

- **Os tokens são longos e aleatórios**: 32 bytes de `secrets` têm tantas combinações possíveis que testar uma por uma é impossível, por mais rápido que seja o sha256. A lentidão do bcrypt serve para proteger segredos **fracos** (senhas que pessoas escolhem); aqui o segredo já é forte.
- **sha256 sem sal dá sempre o mesmo resultado** para o mesmo token. É isso que permite buscar no banco com `token_hash == calcular_hash(recebido)`. Com bcrypt, cada hash tem um sal diferente, e a API teria que puxar todos os documentos e testar um por um.
- **Senhas** são curtas e previsíveis ("Senha123"); com sha256, um atacante testaria bilhões por segundo. Por isso elas usam bcrypt.

### Testes que cobrem

- `test_login_devolve_refresh_token_salvo_como_hash` (procura no banco pelo hash do token recebido)
- `test_reset_password_token_invalido_retorna_400`, `test_reset_password_token_usado_retorna_400`, `test_reset_password_token_expirado_retorna_400`
- `test_verificar_email_token_invalido_retorna_400`, `test_verificar_email_token_usado_retorna_400`, `test_verificar_email_token_expirado_retorna_400`
- `test_codigo_de_reset_nao_verifica_email`
- `test_refresh_token_invalido_retorna_401`, `test_refresh_token_expirado_retorna_401`

## Rotação e revogação do refresh token (o recibo)

### O que protege

Limita o estrago de um refresh token roubado e permite encerrar uma sessão de verdade.

### Como funciona

- **Revogação**: o `RefreshToken` tem o campo `revogado_em`. Enquanto ele é `None`, o token está ativo. No logout, ele recebe a data e hora, e o `/refresh` passa a recusar o token (401).
- **Rotação**: no `/refresh`, o token usado é revogado **antes** de criar o par novo. Cada recibo só pode ser trocado uma vez: você entrega o recibo, recebe uma pulseira nova e um recibo novo, e o recibo velho fica com a recepção.

```python
# app/modules/users/actions/renovar_token.py
refresh.revogado_em = agora
await db.save(refresh)
...
return AuthMessage(
    access_token=create_access_token(token_data=token_data.model_dump()),
    refresh_token=await criar_refresh_token(refresh.user_id),
)
```

- **Sessões independentes**: cada login cria um documento. Revogar o do celular não mexe no do computador.

### Por que

- O JWT não pode ser revogado: vale até o `exp`. Ter um token **registrado no banco** é o que torna o logout possível. A divisão fica: pulseira curta e sem banco (rápida de conferir) + recibo longo e no banco (revogável).
- Com a rotação, um recibo vazado depois de usado não vale nada; e um recibo vazado antes de usado deixa de valer assim que a dona fizer o próximo refresh.
- Limites conhecidos, comentados no código: trocar ou redefinir a senha **não** revoga os refresh tokens que já existem; e o access token já entregue continua valendo até vencer (até 60 minutos) mesmo depois do logout.

### Testes que cobrem

- `test_refresh_valido_devolve_tokens_novos`
- `test_refresh_token_reutilizado_retorna_401`
- `test_logout_retorna_204_e_bloqueia_o_refresh`
- `test_logout_repetido_retorna_204`
- `test_logout_com_token_inventado_retorna_204`
- `test_logout_encerra_so_a_propria_sessao`

## Bloqueio por conta (o cofre que trava)

### O que protege

Protege **uma conta específica** contra alguém tentando adivinhar a senha dela (ataque de força bruta).

### Como funciona

As regras ficam em `app/modules/users/services/bloqueio.py`:

```python
MAX_TENTATIVAS = 5
MINUTOS_BLOQUEIO = 15

def minutos_restantes(bloqueado_ate, agora):
    segundos = (bloqueado_ate - agora).total_seconds()
    return math.ceil(segundos / 60)
```

E a aplicação delas, em `actions/login.py`, nesta ordem:

1. Se `bloqueado_ate` está no futuro: **423** (Locked) com `"Conta bloqueada. Tente novamente em N minutos"`, **sem conferir a senha**.
2. Senha errada: `tentativas_falhas += 1`. No 5º erro seguido, `bloqueado_ate = agora + 15 minutos` e `tentativas_falhas = 0`. A resposta desse 5º erro ainda é 401; a partir da 6ª tentativa vem o 423.
3. Senha certa: `tentativas_falhas = 0` e `bloqueado_ate = None`.

Os minutos restantes usam `math.ceil` (arredonda para cima): faltando 14 min 10 s, a mensagem diz 15. Arredondar para baixo faria a pessoa voltar cedo e levar outro 423.

### Por que

- **Checado antes da senha**: se a senha fosse conferida antes, durante o bloqueio a resposta mudaria quando o atacante acertasse, e ele saberia a senha. Assim, durante o bloqueio, nem a senha certa entra.
- **Sucesso zera**: o bloqueio é para erros **seguidos**; quem erra uma vez por semana nunca é bloqueada.
- **Constantes em maiúsculas num arquivo só**: convenção do Python para "valor fixo"; mudar para 30 minutos é trocar um número.
- **`minutos_restantes` recebe o `agora` como parâmetro**: assim o teste usa uma data fixa e o resultado é sempre o mesmo.
- Uma observação honesta: o 423 só aparece para e-mails que existem (e-mail inexistente sempre dá 401), então ele revela que a conta existe. É uma troca comum: a mensagem útil para a dona da conta vale mais que esse detalhe.

### Testes que cobrem

- `test_sexta_tentativa_errada_retorna_423`
- `test_bloqueio_vale_mesmo_com_senha_certa`
- `test_login_certo_zera_as_tentativas`
- `test_minutos_restantes_arredonda_para_cima` (em `test_bloqueio.py`)

## Rate limit por IP (a atendente com o caderno)

### O que protege

Protege a API contra excesso de pedidos vindos de **um mesmo IP** numa rota: força bruta espalhada por muitas contas, cadastros em massa, uso do forgot-password para encher a caixa de e-mail de alguém, tentativas de adivinhar códigos.

### Como funciona: a analogia

Pense numa atendente de cafeteria com um caderno. Cada IP tem uma página, uma por rota. Na página estão anotados o **contador** (quantos pedidos ele fez) e **até que horas** essa contagem vale. Quando o horário passa, a contagem recomeça. De vez em quando (a cada ~1 minuto) a faxineira passa e joga fora as páginas vencidas (o índice TTL da coleção `rate_limits`).

### Como funciona: o código

`app/modules/users/services/rate_limit.py` usa uma **fábrica** com **closure**:

```python
def limitar(nome: str, maximo: int, segundos: int):
    async def verificar(request: Request):
        ...
    return verificar
```

- `limitar(...)` é a fábrica: recebe a configuração da rota (nome, máximo de pedidos, tamanho da janela em segundos) e **devolve** a função `verificar`.
- `verificar` é a dependência que o FastAPI roda antes da rota. Ela "lembra" de `nome`, `maximo` e `segundos` da função de fora mesmo depois que `limitar` terminou: isso é uma **closure**. Assim cada rota tem a sua configuração, com uma função só.

Passo a passo do `verificar`:

1. Pega o IP: `request.client.host`, ou `"desconhecido"` se o `request.client` vier vazio.
2. Monta a **chave** `f"{nome}:{ip}"`, por exemplo `"login:189.40.12.7"`.
3. Busca a página dessa chave no Mongo (`RateLimit`, com `tz_info=timezone.utc`).
4. Deixa a página em ordem (**os 3 casos**):
   - **Caso 1, não existe página**: primeira vez desse IP nessa rota. Cria uma com `contador = 0` e `expira_em = agora + segundos`.
   - **Caso 2, a página existe mas venceu** (`expira_em <= agora`): zera o contador e marca um novo horário **na mesma página** (criar outra deixaria o IP com duas páginas). Isso é feito no código porque o TTL só passa a cada ~1 minuto.
   - **Caso 3, a página existe e está valendo**: não faz nada, segue com o contador salvo.
5. **Checa antes de somar**: se `contador >= maximo`, calcula a espera e lança **429**:

```python
if registro.contador >= maximo:
    espera = math.ceil((registro.expira_em - agora).total_seconds())
    logger.warning("Rate limit excedido: rota=%s ip=%s", nome, ip)
    raise HTTPException(
        status_code=429,
        detail="Muitas tentativas. Tente novamente em instantes",
        headers={"Retry-After": str(espera)},
    )
```

6. Se passou: `contador += 1` e salva.

Detalhes:

- Com `maximo=10`, os pedidos 1 a 10 passam (o contador vai de 0 a 10) e o 11º encontra o contador em 10: 429.
- Um pedido recusado com 429 **não** soma ao contador (a soma vem depois da checagem).
- O cabeçalho **`Retry-After`** é um padrão do HTTP que diz quantos segundos esperar. Um frontend bem feito lê esse número e espera sozinho, sem entender a mensagem em português. O `math.ceil` arredonda para cima (37,4 s vira 38): arredondar para baixo faria o cliente voltar um pouquinho cedo e levar outro 429.
- Isso é uma **janela fixa**: a contagem começa no primeiro pedido e vale um bloco fixo de tempo. É simples; a desvantagem é que alguém pode gastar o limite no fim de uma janela e de novo no começo da próxima.
- Cada pedido conta, inclusive os que dão certo e os que dão erro (o login com senha errada conta igual ao certo).

### Limites por rota

Lidos de `app/modules/users/routers/main_routers.py`:

| Rota | Nome na chave | Máximo | Janela | Motivo (comentário do código) |
|---|---|---|---|---|
| `POST /users/` | `cadastro` | 5 | 3600 s (1 hora) | Evitar cadastros em massa |
| `POST /users/login` | `login` | 20 | 60 s (1 minuto) | Somado ao bloqueio por conta |
| `POST /users/forgot-password` | `forgot_password` | 5 | 900 s (15 min) | Não encher a caixa de e-mail de alguém |
| `POST /users/reset-password` | `reset_password` | 10 | 900 s (15 min) | Dificultar adivinhar códigos |
| `POST /users/verify-email` | `verify_email` | 10 | 900 s (15 min) | Igual ao reset |
| `POST /users/refresh` | `refresh` | 20 | 60 s (1 minuto) | Uso normal de renovação |
| `GET /users/me`, `POST /users/me/change-password`, `POST /users/logout` | sem limite | - | - | - |

### Por que a chave é "rota:ip"

Para cada rota ter o seu próprio contador. Errar o login muitas vezes não deve impedir a mesma pessoa de usar o `/refresh`.

### Por que no Mongo e não em memória

Um dicionário Python em memória seria mais simples, mas:

- some quando a API reinicia (um atacante ganharia contadores zerados a cada deploy);
- se a API rodar em mais de um processo ou servidor, cada um teria o seu próprio caderno, e o limite real seria multiplicado;
- cresceria para sempre sem uma limpeza; no Mongo, o TTL faz essa limpeza.

### Por que `dependencies=[Depends(...)]` e não um parâmetro

```python
@router.post("/login", ..., dependencies=[Depends(limitar("login", maximo=20, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
```

Uma dependência pode entrar como parâmetro da função (como `user = Depends(get_current_user)`, que devolve o usuário para a rota usar) ou na lista `dependencies=[...]`. O rate limit não devolve nada útil: ele só barra com 429 ou deixa passar. Na lista `dependencies`, ele roda do mesmo jeito, mas a função da rota não ganha um parâmetro inútil.

### Limitações conhecidas (comentadas no código)

- Ler, somar e salvar são passos separados (não é **atômico**): pedidos chegando ao mesmo tempo podem ler o mesmo contador e passar um pouco do limite.
- Atrás de um proxy (nginx, load balancer), `request.client.host` seria o IP do proxy, e todo mundo dividiria o mesmo contador.

### Testes que cobrem (`tests/utils/test_rate_limit.py`)

- `test_login_acima_do_limite_retorna_429` (o 21º login dá 429 e `Retry-After` entre 1 e 60)
- `test_limite_de_uma_rota_nao_bloqueia_outra` (esgotar o login não bloqueia o `/refresh`)
- `test_janela_vencida_libera_de_novo` (caso 2: muda o `expira_em` para o passado e o login volta a passar)
- `test_cadastro_acima_do_limite_retorna_429` (o 6º cadastro na hora dá 429)

Nos testes, todos os pedidos vêm do IP `127.0.0.1`, por isso a fixture `limpar_rate_limit` (com `autouse=True`, no `conftest.py`) apaga a coleção `rate_limits` antes de cada teste. Os testes de login usam um e-mail que não existe para o bloqueio de conta não atrapalhar (sem conta, todo erro é 401).

## Bloqueio por conta x rate limit por IP

Os dois parecem iguais ("tentou demais, barrou"), mas protegem contra ataques diferentes.

| | Bloqueio por conta | Rate limit por IP |
|---|---|---|
| Analogia | O cofre que trava depois de 5 combinações erradas | O segurança da porta que não deixa a mesma pessoa entrar 21 vezes no minuto |
| Conta o quê | Senhas erradas seguidas de **uma conta** | Pedidos de **um IP** numa rota |
| Onde fica | `User.tentativas_falhas` e `User.bloqueado_ate` | Coleção `rate_limits` |
| Status | 423 com os minutos restantes | 429 com `Retry-After` |
| Ataque que barra | Muitas senhas contra **uma** conta (vindo de vários IPs, inclusive) | **Uma** senha comum (ex.: "Senha123") testada em mil contas diferentes, a partir de um IP |
| O que não barra sozinho | Uma senha por conta em mil contas (nenhuma chega a 5 erros) | Um ataque distribuído por muitos IPs contra uma conta |

Juntos, eles cobrem os dois lados: o atacante que insiste numa conta trava o cofre; o atacante que passeia por muitas contas é barrado na porta.

## Mensagens neutras

### O que protege

Impede a **enumeração de contas**: descobrir quais e-mails estão cadastrados (o primeiro passo de muitos ataques e de golpes de phishing direcionado).

### Como funciona

| Rota | Comportamento |
|---|---|
| `POST /users/login` | E-mail inexistente e senha errada: o mesmo 401 `"Email ou senha inválido"` |
| `POST /users/forgot-password` | Sempre 202 `"Se o e-mail estiver cadastrado, enviaremos as instruções"` |
| `POST /users/logout` | Sempre 204, exista o token ou não |
| `/reset-password`, `/verify-email` | Um único 400 `"Token inválido ou expirado"` para inexistente, usado ou vencido |
| `/refresh` | Um único 401 para inexistente, revogado ou vencido |
| Rotas protegidas | Um único 401 `"Token inválido"` para qualquer falha do JWT |

### Por que

Cada resposta diferente é uma pista. Se o forgot-password devolvesse 404 para e-mail desconhecido, bastaria um script para testar uma lista de e-mails.

Exceções conscientes: o cadastro devolve 409 `"Email já existe"` (não há como cadastrar sem avisar que o e-mail já tem dono; o rate limit de 5 por hora reduz o uso disso para enumerar), e o 423 do bloqueio só aparece para contas existentes.

### Testes que cobrem

- `test_login_invalido_retorna_401`, `test_email_sem_cadastro_retorna_401`
- `test_forgot_password_email_inexistente_retorna_202_sem_email`
- `test_logout_com_token_inventado_retorna_204`

## Logs sem segredos

### O que protege

Protege senhas e tokens de vazarem pelos **logs**, que são lidos por mais gente, copiados para outras ferramentas e guardados por muito tempo.

### Como funciona

Cada arquivo cria o seu logger com `logging.getLogger(__name__)`, e o `main.py` configura o formato uma vez só. Os logs registram eventos com o `user_id`, nunca a senha ou o código:

```python
# app/modules/users/actions/login.py
logger.warning("Login falhou para user_id=%s (tentativa %d)", user_db.id, user_db.tentativas_falhas)

# app/modules/users/actions/forgot_password.py
logger.info("Reset de senha solicitado: user_id=%s", user_db.id)
```

Outros eventos registrados: bloqueio de conta, verificação de e-mail, senha redefinida, token renovado, logout, tentativas com código inválido e rate limit excedido (com rota e IP).

### Por que

Logs servem para investigar ("quem tentou entrar nesta conta?"); para isso basta o id. Um log com senha ou código seria um segundo lugar de onde roubar credenciais.

### Testes que cobrem

- `test_login_errado_nao_loga_a_senha`
- `test_forgot_password_nao_loga_o_token`

Os dois usam a fixture `caplog` do pytest e conferem que a mensagem esperada aparece e o segredo não.

## CORS

### O que protege

Protege as pessoas que usam o navegador: impede que um site qualquer (`site-do-mal.com`), aberto no navegador delas, chame a API em nome delas e leia as respostas.

### Como funciona

**CORS** (Cross-Origin Resource Sharing, "compartilhamento entre origens") é uma regra **do navegador**. Uma "origem" é o esquema + endereço + porta (ex.: `http://localhost:3000`). Por padrão, o navegador não deixa o JavaScript de uma origem ler respostas de outra. A API pode liberar origens específicas respondendo com o cabeçalho `access-control-allow-origin`.

Antes de pedidos "não simples" (por exemplo, com o cabeçalho `Authorization` ou JSON), o navegador manda um **preflight**: um pedido `OPTIONS` perguntando "posso mandar um GET com esses cabeçalhos a partir desta origem?". Se a resposta não trouxer a liberação, o navegador nem manda o pedido de verdade.

A configuração fica em `app/main.py`:

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
```

- `CORS_ORIGINS` vem do `core/config.py`, com padrão `["http://localhost:3000"]` (o frontend). No `.env`, é escrita em formato JSON.
- Só os métodos que a API usa e só os cabeçalhos necessários: `Authorization` (para o token) e `Content-Type` (para o JSON).
- O middleware roda em toda requisição, antes das rotas: um porteiro do prédio inteiro.

### Por que só origens configuradas

Liberar `*` (qualquer origem) deixaria qualquer site usar a API pelo navegador. Com a lista, só o frontend oficial consegue. Observação: o CORS não protege contra scripts fora do navegador (curl, Python), que não seguem essa regra; contra esses, valem o JWT, o rate limit e o bloqueio.

### Testes que cobrem (`tests/utils/test_cors.py`)

- `test_cors_permite_origem_configurada` (preflight de `http://localhost:3000` recebe o cabeçalho)
- `test_cors_bloqueia_origem_desconhecida` (preflight de `http://site-do-mal.com` não recebe o cabeçalho)

## 404 x 403 nas tarefas compartilhadas

Nas tarefas, quem **não tem nenhum acesso** a uma tarefa recebe **404** (como se ela não existisse), e quem **tem algum acesso, mas não o suficiente** (por exemplo, uma convidada com "leitura" tentando editar) recebe **403**. Assim, quem não tem acesso não consegue nem descobrir que a tarefa existe. A regra fica em `app/modules/tasks/services/find_tasks.py` e usa a escada de níveis de acesso (leitura < edição < dono). A explicação completa está no documento 08 (compartilhamento de tarefas).

## Ameaça, defesa e onde está no código

| Ameaça | Defesa | Onde está no código |
|---|---|---|
| Banco vaza e expõe senhas | Hash bcrypt lento e com sal | `users/services/passwords.py` (`hash_password`, `verify_password`) |
| Senhas fracas fáceis de adivinhar | Regras de força (maiúscula, minúscula, número, 8+) | `users/services/passwords.py` (`validate_password`), validators em `users/models/user.py` |
| Banco vaza e expõe códigos de reset, verificação e refresh | Só o hash sha256 é guardado | `users/services/tokens.py` (`gerar_token`, `calcular_hash`) |
| Código antigo reaproveitado | Validade + uso único (`usado_em`, `revogado_em`) | `users/actions/reset_password.py`, `verify_email.py`, `renovar_token.py` |
| Código de um tipo usado no lugar de outro | Uma coleção por tipo de código | `users/models/password_reset.py`, `email_verification.py`, `refresh_token.py` |
| Token forjado ou alterado | Assinatura HS256 com `SECRET_KEY` | `users/services/auth.py` (`create_access_token`, `get_current_user`) |
| Access token roubado | Validade curta (60 min), só `sub` + `exp` dentro | `users/services/auth.py` (`token_expiration_minutes`) |
| Token de usuário apagado | `get_current_user` busca o usuário no banco | `users/services/auth.py` |
| Refresh token roubado | Rotação (uso único) e revogação no logout | `users/actions/renovar_token.py`, `users/actions/logout.py` |
| Força bruta contra uma conta | Bloqueio: 5 erros, 15 min, 423, checado antes da senha | `users/actions/login.py`, `users/services/bloqueio.py` |
| Muitos pedidos de um IP (senha em mil contas, spam de e-mail, cadastro em massa) | Rate limit por IP com janela fixa, 429 + `Retry-After` | `users/services/rate_limit.py`, `users/models/rate_limit.py`, limites em `users/routers/main_routers.py` |
| Descobrir quais e-mails têm conta | Mensagens neutras (401 igual, 202 sempre, 204 sempre) | `users/actions/login.py`, `users/routers/main_routers.py` (forgot e logout) |
| Segredos vazando pelos logs | Logs só com `user_id` | `logger` nas actions de `users/actions/` |
| Cliente mandando campos internos (`id`, `tentativas_falhas`, hash) | Model de entrada separado do model do banco | `users/models/user.py` (`SignUp`) x `users/models/user_db.py` (`User`) |
| Hash da senha saindo na resposta | `response_model=UserResponse` | `users/routers/main_routers.py`, `users/models/user.py` |
| Cadastro duplicado em pedidos simultâneos | Índice único no e-mail | `users/models/user_db.py` |
| Site malicioso usando a API pelo navegador | CORS só com origens configuradas | `app/main.py`, `app/core/config.py` (`CORS_ORIGINS`) |
| Descobrir que uma tarefa alheia existe | 404 para quem não tem acesso, 403 para acesso insuficiente | `tasks/services/find_tasks.py` (veja o documento 08) |

## Resumo em 5 pontos

- Segredos nunca ficam puros no banco: senhas usam bcrypt (lento e com sal, porque senhas são fracas) e códigos aleatórios usam sha256 (rápido e sem sal, porque os códigos já são fortes e precisam ser buscados pelo hash).
- O access token é um JWT curto (60 min) com só `sub` e `exp`, assinado com a `SECRET_KEY`; o `get_current_user` confere assinatura e validade, busca o usuário no banco e responde sempre o mesmo 401.
- O refresh token é o recibo revogável: fica no banco como hash, vale 7 dias, é trocado a cada uso (rotação) e revogado no logout.
- Bloqueio por conta (5 erros, 15 min, 423, checado antes da senha) e rate limit por IP (janela fixa no Mongo, 429 com `Retry-After`) se completam: o cofre protege uma conta, o segurança da porta protege contra um IP insistente.
- Mensagens neutras, logs só com `user_id`, CORS restrito às origens configuradas e 404 em vez de 403 para quem não tem acesso fecham as portas por onde um atacante tiraria informação.
