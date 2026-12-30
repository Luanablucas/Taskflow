# 03 - Usuários: actions e rotas

Este documento percorre cada rota do módulo de usuários (`app/modules/users/routers/main_routers.py`) e a action que ela chama (`app/modules/users/actions/`), na ordem em que uma pessoa usaria a API: cadastro, verificação de e-mail, login, perfil, troca de senha, recuperação de senha, renovação de token e logout. No fim há o fluxo completo de uma sessão e um guia de como mandar o access token pelo Swagger e pelo frontend. Leia antes o documento 02 - Usuários: models, porque os corpos e respostas daqui são os models explicados lá; os mecanismos de segurança citados (bcrypt, JWT, rate limit, bloqueio) estão detalhados no documento 04 - Segurança.

## Como as rotas e as actions se dividem

### O que é

O módulo segue o layout da empresa: o **router** só recebe os dados, chama a **action** e devolve o resultado; a regra de negócio fica na action, uma por arquivo. As actions lançam `HTTPException` direto quando algo dá errado (por exemplo, `raise HTTPException(status_code=409, ...)`).

```python
# app/modules/users/routers/main_routers.py
@router.post("/", name="Criar Usuário", status_code=status.HTTP_201_CREATED, response_model=RegisterMessage, dependencies=[Depends(limitar("cadastro", maximo=5, segundos=3600))])
async def create_user_router(user: SignUp):
    return await create_user(signup_user=user)
```

O prefixo `/users` não aparece no router: ele é colocado no `app/main.py` com `app.include_router(router=users_router, prefix="/users", tags=["Users"])`.

### Peças que se repetem em várias rotas

- `status_code=...`: o status da resposta quando tudo dá certo.
- `response_model=...`: o formato da resposta; o FastAPI corta qualquer campo que não esteja nele.
- `dependencies=[Depends(limitar(...))]`: o rate limit por IP, que roda antes da rota e devolve **429** se o IP passou do limite.
- `Depends(get_current_user)`: torna a rota **protegida**; exige o access token no cabeçalho `Authorization: Bearer ...` e devolve **401** se ele faltar, for inválido ou estiver vencido.
- **422**: se o corpo não bate com o model (campo faltando, e-mail mal formado, senha fraca), o FastAPI responde 422 sozinho, antes de chamar a action.

### Visão geral

| Método | Caminho | Precisa de login? | Rate limit por IP | Action |
|---|---|---|---|---|
| POST | `/users/` | Não | 5 por hora | `create_user` |
| POST | `/users/verify-email` | Não | 10 a cada 15 min | `verify_email` |
| POST | `/users/login` | Não | 20 por minuto | `login` |
| GET | `/users/me` | Sim | sem limite | (direto no router) |
| POST | `/users/me/change-password` | Sim | sem limite | `change_password` |
| POST | `/users/forgot-password` | Não | 5 a cada 15 min | `forgot_password` |
| POST | `/users/reset-password` | Não | 10 a cada 15 min | `reset_password` |
| POST | `/users/refresh` | Não (usa o refresh token) | 20 por minuto | `renovar_token` |
| POST | `/users/logout` | Não (usa o refresh token) | sem limite | `logout` |

## Cadastro: POST /users/

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/` |
| Quem pode chamar | Qualquer pessoa (sem login) |
| Rate limit | 5 pedidos por hora por IP (`limitar("cadastro", maximo=5, segundos=3600)`) |
| Corpo (JSON) | `SignUp`: `name`, `phone` (11 caracteres), `email`, `password` |
| 201 | Usuário criado. Corpo: `{"message": "Usuário criado com sucesso", "email": "..."}` |
| 409 | Já existe conta com esse e-mail (`"Email já existe"`) |
| 422 | Corpo inválido: e-mail mal formado, telefone sem 11 caracteres, senha fraca |
| 429 | O IP passou de 5 cadastros na hora |

Exemplo de corpo:

```json
{
  "name": "Ana",
  "phone": "11999999999",
  "email": "Ana@Email.com",
  "password": "SenhaForte1"
}
```

### Passo a passo (`actions/create_user.py`)

1. Antes da action, o rate limit confere o IP e o Pydantic valida o `SignUp`: o e-mail vira `ana@email.com` e a senha passa pelas regras de senha forte.
2. Procura um usuário com o mesmo e-mail. Se achar, lança **409**.
3. Monta o `User` campo por campo, com `password=hash_password(signup_user.password)` (hash bcrypt). Os campos internos ficam com os valores padrão.
4. Salva o usuário (`await db.save(user)`). Só depois disso o `user.id` existe.
5. Gera o código de verificação com `gerar_token()`, que devolve o par `(token_puro, token_hash)`.
6. Salva um `EmailVerification` com `user_id`, `token_hash` e `expira_em` = agora + 24 horas.
7. Envia o e-mail "Confirme seu e-mail" com o **código puro** no corpo.
8. Devolve o `RegisterMessage`.

```python
# app/modules/users/actions/create_user.py
token_puro, token_hash = gerar_token()
verificacao = EmailVerification(
    user_id=str(user.id),
    token_hash=token_hash,
    expira_em=datetime.now(timezone.utc) + timedelta(hours=24),
)
await db.save(verificacao)
```

### Por que

- **409 conferido antes**, mesmo com o índice único no e-mail: a conferência dá uma mensagem clara no caso normal; o índice é a garantia final se dois cadastros iguais chegarem ao mesmo tempo.
- **Hash, nunca a senha pura**: se o banco vazar, as senhas não aparecem.
- **Código puro só no e-mail, hash no banco**: quem ler o banco não consegue verificar e-mails alheios.
- **O login não exige e-mail verificado**, de propósito: por enquanto `email_verificado` é só informação. Isso evita travar quem ainda não abriu o e-mail.
- Detalhe a saber: se o envio do e-mail falhar, o usuário já está salvo. O `enviar_email` (`app/core/email.py`) usa `smtplib`, que é síncrono: enquanto o e-mail é enviado, a API fica esperando. Em desenvolvimento o servidor SMTP é o Mailpit (no docker-compose), que captura o e-mail sem entregar, e você lê o código na interface dele.

### Testes que cobrem

- `test_cadastro_valido_retorna_201`
- `test_email_duplicado_retorna_409`
- `test_senha_fraca_retorna_422`
- `test_cadastro_envia_email_de_verificacao`
- `test_cadastro_acima_do_limite_retorna_429` (em `test_rate_limit.py`)

Nos testes, a fixture `emails_verificacao` (com `autouse=True`, no `conftest.py`) troca o `enviar_email` por uma função falsa que só guarda o e-mail numa lista, então nenhum e-mail de verdade sai.

## Verificar e-mail: POST /users/verify-email

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/verify-email` |
| Quem pode chamar | Qualquer pessoa com o código (sem login) |
| Rate limit | 10 pedidos a cada 15 minutos por IP |
| Corpo (JSON) | `VerificarEmail`: `{"token": "código do e-mail"}` |
| 204 | E-mail verificado. Sem corpo |
| 400 | Código inexistente, já usado ou vencido (`"Token inválido ou expirado"`) |
| 422 | Corpo sem o campo `token` |
| 429 | O IP passou do limite |

### Passo a passo (`actions/verify_email.py`)

1. Calcula o hash sha256 do código recebido (`calcular_hash(dados.token)`), porque o banco só guarda o hash.
2. Busca o `EmailVerification` com esse `token_hash` (com `tz_info=timezone.utc`).
3. Se não achou, se `usado_em` já está preenchido ou se `expira_em < agora`: registra um aviso no log e lança **400**.
4. Busca o usuário pelo `user_id` e marca `email_verificado = True`.
5. "Queima" o código: preenche `usado_em = agora` e salva.
6. Loga `E-mail verificado: user_id=...` (só o id).

```python
# app/modules/users/actions/verify_email.py
if verificacao is None or verificacao.usado_em is not None or verificacao.expira_em < agora:
    logger.warning("Tentativa de verificação com token inválido, usado ou expirado")
    raise HTTPException(status_code=400, detail="Token inválido ou expirado")
```

### Por que

- **Uma resposta só (400) para os três casos**: não importa ao cliente se o código não existe, foi usado ou venceu; e a mesma resposta não dá pistas a quem tenta adivinhar.
- **Confere a data no código**: o TTL do Mongo pode demorar até ~60 segundos para apagar um documento vencido.
- **Rate limit de 10 a cada 15 min**: dificulta ficar tentando códigos.
- **Não precisa de login**: a pessoa pode abrir o e-mail em outro aparelho. Quem prova a identidade é o código.

### Testes que cobrem

- `test_usuario_novo_nao_esta_verificado`
- `test_verificar_email_valido_retorna_204`
- `test_verificar_email_token_invalido_retorna_400`
- `test_verificar_email_token_usado_retorna_400`
- `test_verificar_email_token_expirado_retorna_400`
- `test_codigo_de_reset_nao_verifica_email`

## Login: POST /users/login

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/login` |
| Quem pode chamar | Qualquer pessoa (sem login) |
| Rate limit | 20 pedidos por minuto por IP |
| Corpo | **Formulário** (`application/x-www-form-urlencoded`), não JSON: `username` (o e-mail) e `password` |
| 200 | Login feito. Corpo: `AuthMessage` com `access_token`, `token_type` e `refresh_token` |
| 401 | E-mail não cadastrado ou senha errada, sempre `"Email ou senha inválido"` |
| 422 | Faltou `username` ou `password` no formulário |
| 423 | Conta bloqueada: `"Conta bloqueada. Tente novamente em N minutos"` |
| 429 | O IP passou de 20 logins no minuto |

### Por que formulário com `username`

```python
# app/modules/users/routers/main_routers.py
@router.post("/login", name="Login", status_code=status.HTTP_200_OK, response_model=AuthMessage, dependencies=[Depends(limitar("login", maximo=20, segundos=60))])
async def login_router(form: OAuth2PasswordRequestForm = Depends()):
    return await login(form=form)
```

O `OAuth2PasswordRequestForm` é uma classe do FastAPI que lê um **formulário** com os campos `username` e `password`. Esse é o formato do padrão OAuth2 ("password flow"), e é exatamente o que o botão **Authorize** do `/docs` envia. O campo se chama `username` por causa do padrão, mas aqui o valor é o **e-mail**. O `Depends()` vazio diz ao FastAPI para montar o objeto a partir dos campos do formulário.

Alternativa descartada: o model `Login` em JSON (que ainda existe em `user.py`, sem uso). Ele funcionaria para um frontend, mas quebraria o Authorize do Swagger.

Como um frontend manda esse formulário:

```bash
curl -X POST http://localhost:8000/users/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=ana@email.com&password=SenhaForte1"
```

Em JavaScript, o equivalente é mandar um `URLSearchParams` no `body` do `fetch` (e não `JSON.stringify`).

### Passo a passo (`actions/login.py`)

1. Busca o usuário pelo e-mail, com `to_lower_case(form.username)` (o formulário não tem validator, então a action faz a conversão) e `tz_info=timezone.utc` (para `bloqueado_ate` voltar com fuso).
2. Guarda `agora = datetime.now(timezone.utc)`.
3. **E-mail não existe**: lança **401** `"Email ou senha inválido"`.
4. **Conta bloqueada** (`bloqueado_ate` preenchido e ainda no futuro): calcula os minutos restantes com `minutos_restantes` e lança **423**, **sem olhar a senha**.
5. **Senha errada** (`verify_password` deu `False`):
   - soma 1 em `tentativas_falhas` e loga `Login falhou para user_id=... (tentativa N)`;
   - se chegou a 5 (`MAX_TENTATIVAS`), preenche `bloqueado_ate = agora + 15 minutos` (`MINUTOS_BLOQUEIO`), zera `tentativas_falhas` e loga o bloqueio;
   - salva e lança **401** com a mesma mensagem do passo 3.
6. **Senha certa**: zera `tentativas_falhas`, limpa `bloqueado_ate` e salva.
7. Monta `Token(sub=str(user_db.id))` e devolve um `AuthMessage` com:
   - `access_token` = `create_access_token(...)` (JWT de 60 minutos, a pulseira);
   - `refresh_token` = `await criar_refresh_token(...)` (código aleatório de 7 dias, o recibo; só o hash vai para o banco).

```python
# app/modules/users/actions/login.py
if user_db.bloqueado_ate is not None and user_db.bloqueado_ate > agora:
    minutos = minutos_restantes(user_db.bloqueado_ate, agora)
    raise HTTPException(status_code=423, detail=f"Conta bloqueada. Tente novamente em {minutos} minutos")
```

### Por que

- **Mesmo 401 para e-mail inexistente e senha errada**: assim ninguém usa o login para descobrir quais e-mails têm conta.
- **Bloqueio checado antes da senha**: durante o bloqueio nem a senha certa entra. Se a senha fosse conferida antes, quem está tentando adivinhar descobriria que acertou (a resposta mudaria), e o bloqueio não serviria para nada.
- **Zera o contador ao bloquear**: depois dos 15 minutos, a pessoa volta a ter 5 tentativas.
- **Login certo zera tudo**: o bloqueio é para erros **seguidos**.
- **Logs só com o `user_id`**: a senha digitada nunca vai para o log.

### Testes que cobrem

- `test_login_valido_retorna_200`
- `test_login_invalido_retorna_401`
- `test_email_sem_cadastro_retorna_401`
- `test_sexta_tentativa_errada_retorna_423`
- `test_bloqueio_vale_mesmo_com_senha_certa`
- `test_login_certo_zera_as_tentativas`
- `test_login_errado_nao_loga_a_senha`
- `test_login_devolve_refresh_token_salvo_como_hash`
- `test_login_acima_do_limite_retorna_429` (em `test_rate_limit.py`)
- `test_minutos_restantes_arredonda_para_cima` (em `test_bloqueio.py`)

## Perfil: GET /users/me

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `GET /users/me` |
| Quem pode chamar | Usuária logada (access token no cabeçalho) |
| Rate limit | Não tem |
| Corpo | Nenhum |
| 200 | `UserResponse`: `name`, `phone`, `email`, `email_verificado` |
| 401 | Sem token, token inválido, vencido, ou o usuário não existe mais |

### Passo a passo

1. O `Depends(get_current_user)` roda antes da rota:
   - o `oauth2_scheme` (`OAuth2PasswordBearer`) lê o cabeçalho `Authorization: Bearer ...`; se não houver, responde 401 sozinho;
   - `jwt.decode` confere a assinatura e o `exp`; qualquer erro vira 401 `"Token inválido"`;
   - pega o `sub` (id do usuário) e busca o `User` no banco; se não achar, 401.
2. A rota devolve o `User` inteiro.
3. O `response_model=UserResponse` corta tudo que não está no model: o hash da senha, `tentativas_falhas`, `bloqueado_ate` e `id` nunca saem.

```python
# app/modules/users/routers/main_routers.py
@router.get("/me", name="Obter Usuário Atual", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_current_user_router(current_user = Depends(get_current_user)):
    return current_user
```

### Por que

- **Sem action própria**: não há regra de negócio, só "devolver quem está logada". O trabalho todo é do `get_current_user`, que é reaproveitado por todas as rotas protegidas (inclusive as de tarefas).
- **O `response_model` como filtro**: protege contra vazar o hash por descuido.
- **Busca no banco mesmo com o token válido**: se o usuário for apagado, o token dele para de funcionar na hora (veja o documento 04 - Segurança).

### Testes que cobrem

- `test_usuario_novo_nao_esta_verificado`
- `test_verificar_email_valido_retorna_204` (usa o `/me` para conferir `email_verificado`)
- `test_refresh_valido_devolve_tokens_novos` (o access token novo funciona no `/me`)

## Trocar senha: POST /users/me/change-password

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/me/change-password` |
| Quem pode chamar | Usuária logada (access token) |
| Rate limit | Não tem |
| Corpo (JSON) | `PasswordChange`: `senha_atual`, `nova_senha` |
| 204 | Senha trocada. Sem corpo |
| 400 | `senha_atual` errada (`"Senha atual incorreta"`) |
| 401 | Sem token ou token inválido |
| 422 | `nova_senha` fraca ou campo faltando |

### Passo a passo (`actions/change_password.py`)

1. O `get_current_user` identifica a usuária pelo token e entrega o `User` à action.
2. O Pydantic já conferiu que a `nova_senha` é forte.
3. A action confere `verify_password(dados.senha_atual, user.password)`. Se não bater, **400**.
4. Salva o hash da nova senha.

```python
# app/modules/users/actions/change_password.py
if not verify_password(dados.senha_atual, user.password):
    # 400 (e não 401): o token é válido, a pessoa está autenticada; o que está errado é um dado enviado no body.
    raise HTTPException(status_code=400, detail="Senha atual incorreta")
```

### Por que

- **Pedir a senha atual**: quem roubou só o access token não consegue trocar a senha e tomar a conta.
- **400 e não 401**: o 401 significa "não sei quem você é". Aqui a API sabe (o token é válido); o problema é um dado do corpo.
- **204**: deu certo e não há nada para devolver.
- Limite conhecido (comentado no código): os refresh tokens que já existiam continuam valendo depois da troca. As outras sessões não são encerradas.

### Testes que cobrem

- `test_trocar_senha_retorna_204` (e depois faz login com a senha nova)
- `test_trocar_senha_com_senha_atual_errada_retorna_400`
- `test_trocar_senha_fraca_retorna_422`

## Esqueci a senha: POST /users/forgot-password

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/forgot-password` |
| Quem pode chamar | Qualquer pessoa (sem login) |
| Rate limit | 5 pedidos a cada 15 minutos por IP |
| Corpo (JSON) | `EsqueciSenha`: `{"email": "..."}` |
| 202 | **Sempre**, exista o e-mail ou não: `{"message": "Se o e-mail estiver cadastrado, enviaremos as instruções"}` |
| 422 | E-mail mal formado |
| 429 | O IP passou do limite |

### Passo a passo (`actions/forgot_password.py`)

1. Busca o usuário pelo e-mail (já em minúsculas pelo validator).
2. Se não existe: **sai sem erro** (`return`).
3. Se existe: gera `(token_puro, token_hash)`, salva um `PasswordReset` com `expira_em` = agora + 30 minutos.
4. Loga `Reset de senha solicitado: user_id=...` (nunca o código).
5. Envia o e-mail "Redefinição de senha" com o código puro.
6. O router devolve **202** com a mesma mensagem nos dois casos.

```python
# app/modules/users/routers/main_routers.py
@router.post("/forgot-password", name="Esqueci a Senha", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(limitar("forgot_password", maximo=5, segundos=900))])
async def forgot_password_router(dados: EsqueciSenha):
    await forgot_password(dados=dados)
    return {"message": "Se o e-mail estiver cadastrado, enviaremos as instruções"}
```

### Por que

- **Sempre 202, mesma mensagem**: se a resposta fosse 404 para e-mail desconhecido, qualquer um descobriria quem tem conta.
- **202 (Accepted)**: significa "pedido aceito", sem prometer que algo aconteceu. Combina com a mensagem neutra.
- **Rate limit de 5 a cada 15 min**: impede usar a rota para encher a caixa de e-mail de alguém.
- **30 minutos**: o código de reset dá acesso à conta; quanto menor a janela, menor o risco se o e-mail for lido por outra pessoa.

### Testes que cobrem

- `test_forgot_password_envia_email`
- `test_forgot_password_email_inexistente_retorna_202_sem_email`
- `test_forgot_password_nao_loga_o_token`

## Redefinir senha: POST /users/reset-password

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/reset-password` |
| Quem pode chamar | Qualquer pessoa com o código (sem login) |
| Rate limit | 10 pedidos a cada 15 minutos por IP |
| Corpo (JSON) | `RedefinirSenha`: `token`, `nova_senha` |
| 204 | Senha trocada. Sem corpo |
| 400 | Código inexistente, já usado ou vencido (`"Token inválido ou expirado"`) |
| 422 | `nova_senha` fraca ou campo faltando |
| 429 | O IP passou do limite |

### Passo a passo (`actions/reset_password.py`)

1. Calcula o hash do código recebido e busca o `PasswordReset` com esse hash.
2. Guarda `agora` numa variável (usada para conferir a validade e para preencher `usado_em`, com o mesmo instante).
3. Se não achou, já foi usado ou venceu: loga um aviso e lança **400**.
4. Busca o usuário pelo `user_id` e salva o hash bcrypt da nova senha.
5. Queima o código (`usado_em = agora`) e salva.
6. Loga `Senha redefinida: user_id=...`.

### Por que

- **Uso único**: quem achar um e-mail antigo não consegue trocar a senha de novo.
- **Não pede a senha antiga**: a pessoa esqueceu; quem prova a identidade é o código que chegou no e-mail dela.
- Limite conhecido (comentado no código): as sessões abertas (refresh tokens) continuam valendo depois do reset.

### Testes que cobrem

- `test_reset_password_valido_troca_a_senha`
- `test_reset_password_token_invalido_retorna_400`
- `test_reset_password_token_usado_retorna_400`
- `test_reset_password_token_expirado_retorna_400`

Nos testes, o código é lido do e-mail falso guardado pela fixture `emails_enviados`, e o vencimento é simulado mudando o `expira_em` direto no banco para 1 minuto atrás (em vez de esperar 30 minutos).

## Renovar token: POST /users/refresh

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/refresh` |
| Quem pode chamar | Quem tem um refresh token válido (não precisa do access token) |
| Rate limit | 20 pedidos por minuto por IP |
| Corpo (JSON) | `RenovarToken`: `{"refresh_token": "..."}` |
| 200 | Par novo: `AuthMessage` com `access_token`, `token_type` e um `refresh_token` **diferente** |
| 401 | Refresh token inexistente, já revogado (usado ou deslogado) ou vencido (`"Refresh token inválido ou expirado"`) |
| 422 | Corpo sem `refresh_token` |
| 429 | O IP passou do limite |

### Passo a passo (`actions/renovar_token.py`)

1. Calcula o hash do refresh token recebido e busca o `RefreshToken` com esse hash.
2. Se não achou, se `revogado_em` está preenchido ou se `expira_em < agora`: loga um aviso e lança **401**.
3. **Revoga o token usado**: `revogado_em = agora`, salva.
4. Loga `Token renovado: user_id=...`.
5. Cria um access token novo e um refresh token novo para o mesmo `user_id`, e devolve os dois.

```python
# app/modules/users/actions/renovar_token.py
# O token usado morre. Ele é REVOGADO antes de criar o novo.
refresh.revogado_em = agora
await db.save(refresh)
```

### Por que

- **Rotação**: cada recibo só pode ser trocado uma vez. Na recepção, você entrega o recibo e recebe uma pulseira nova **e um recibo novo**; o recibo velho fica com a recepção. Se alguém roubou um recibo que você já usou, ele não vale mais nada.
- **Não pede a senha**: quem prova a identidade é o próprio refresh token. É isso que permite ao frontend renovar a sessão sem perguntar a senha a cada hora.
- **Mesmo 401 para os três casos**: a resposta não diz se o token existe, foi revogado ou venceu.

### Testes que cobrem

- `test_refresh_valido_devolve_tokens_novos`
- `test_refresh_token_invalido_retorna_401`
- `test_refresh_token_reutilizado_retorna_401`
- `test_refresh_token_expirado_retorna_401`
- `test_limite_de_uma_rota_nao_bloqueia_outra` (em `test_rate_limit.py`)

## Logout: POST /users/logout

### Rota

| Item | Valor |
|---|---|
| Método e caminho | `POST /users/logout` |
| Quem pode chamar | Quem tem o refresh token (não exige o access token) |
| Rate limit | Não tem |
| Corpo (JSON) | `EncerrarSessao`: `{"refresh_token": "..."}` |
| 204 | **Sempre**: token válido, já revogado ou inventado |
| 422 | Corpo sem `refresh_token` |

### Passo a passo (`actions/logout.py`)

1. Calcula o hash do refresh token e busca o `RefreshToken`.
2. Se não achou ou se já está revogado: **sai sem erro**.
3. Se está ativo: `revogado_em = agora`, salva (o `db.save` atualiza o documento existente, porque ele já tem `id`).
4. Loga `Logout: user_id=...`.
5. O router responde **204**.

### Por que

- **Idempotente**: chamar duas vezes dá o mesmo resultado. Sair de uma sessão que já foi encerrada não é um erro do ponto de vista de quem chama.
- **Sempre 204**: a rota não revela se um token existia.
- **Não exige o access token**: o logout pode acontecer quando a pulseira já venceu; basta o recibo.
- **Revoga só o recibo daquela sessão**: as outras sessões (outro aparelho) continuam.
- Atenção: o logout revoga o **refresh token**. O access token que já foi entregue continua valendo até vencer (no máximo 60 minutos), porque um JWT não pode ser cancelado. Por isso o frontend deve apagar o access token da memória no logout.

### Testes que cobrem

- `test_logout_retorna_204_e_bloqueia_o_refresh`
- `test_logout_repetido_retorna_204`
- `test_logout_com_token_inventado_retorna_204`
- `test_logout_encerra_so_a_propria_sessao`

## Fluxo de vida de uma sessão

Este é o caminho completo, do cadastro ao logout, juntando as rotas acima.

1. **Cadastro** (`POST /users/`): a API cria o usuário com `email_verificado=False`, guarda o hash de um código de verificação (24 h) e manda o código puro por e-mail.
2. **E-mail com código**: a pessoa abre o e-mail (em desenvolvimento, na interface do Mailpit) e copia o código.
3. **Verificar** (`POST /users/verify-email` com `{"token": "<código>"}`): resposta 204; o `/me` passa a mostrar `email_verificado: true`. Este passo é opcional para fazer login.
4. **Login** (`POST /users/login`, formulário com `username` e `password`): a pessoa recebe dois tokens:
   - a **pulseira** (`access_token`, JWT de 60 minutos);
   - o **recibo** (`refresh_token`, código aleatório de 7 dias; no banco fica só o hash dele).
5. **Usa a pulseira nas rotas**: em toda rota protegida (`/users/me`, `/tasks/...`), o frontend manda o cabeçalho `Authorization: Bearer <access_token>`. O `get_current_user` confere a assinatura, a validade e se o usuário ainda existe.
6. **A pulseira vence depois de 60 minutos**: as rotas protegidas passam a responder 401 `"Token inválido"`.
7. **Troca do recibo** (`POST /users/refresh` com `{"refresh_token": "<recibo>"}`): a API revoga o recibo usado e devolve um par novo (pulseira nova + recibo novo). O frontend guarda os dois novos e repete o pedido que tinha dado 401. O recibo antigo, se usado de novo, dá 401.
8. **Logout** (`POST /users/logout` com `{"refresh_token": "<recibo atual>"}`): a API revoga o recibo (204). A partir daí, ele não renova mais nada. O frontend apaga a pulseira e o recibo que tinha guardado.

Se a pessoa ficar mais de 7 dias sem usar o refresh, o recibo vence (e o TTL o apaga do banco). Aí só fazendo login de novo.

Exemplo da sequência com `curl`:

```bash
# 1. Cadastro
curl -X POST http://localhost:8000/users/ -H "Content-Type: application/json" \
  -d '{"name": "Ana", "phone": "11999999999", "email": "ana@email.com", "password": "SenhaForte1"}'

# 3. Verificar (código copiado do e-mail)
curl -X POST http://localhost:8000/users/verify-email -H "Content-Type: application/json" \
  -d '{"token": "CODIGO_DO_EMAIL"}'

# 4. Login (formulário)
curl -X POST http://localhost:8000/users/login \
  -d "username=ana@email.com&password=SenhaForte1"

# 5. Rota protegida com a pulseira
curl http://localhost:8000/users/me -H "Authorization: Bearer ACCESS_TOKEN"

# 7. Trocar o recibo por um par novo
curl -X POST http://localhost:8000/users/refresh -H "Content-Type: application/json" \
  -d '{"refresh_token": "REFRESH_TOKEN"}'

# 8. Logout
curl -X POST http://localhost:8000/users/logout -H "Content-Type: application/json" \
  -d '{"refresh_token": "REFRESH_TOKEN_ATUAL"}'
```

## Como usar o access token

### No Swagger (`/docs`)

O `oauth2_scheme` foi criado com `tokenUrl="/users/login"`:

```python
# app/modules/users/services/auth.py
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/users/login")
```

Por causa disso, o `/docs` mostra um botão **Authorize** (com um cadeado) no topo, e um cadeado ao lado de cada rota protegida. Passo a passo:

1. Crie uma conta em `POST /users/` (pelo próprio `/docs`, "Try it out").
2. Clique em **Authorize**.
3. Preencha `username` com o **e-mail** e `password` com a senha. Deixe `client_id` e `client_secret` em branco.
4. Clique em **Authorize** e depois em **Close**.
5. Agora as rotas com cadeado já mandam o cabeçalho `Authorization: Bearer ...` sozinhas.

Por trás, o Swagger faz um `POST /users/login` em formulário (por isso a rota usa o `OAuth2PasswordRequestForm`) e guarda o `access_token` da resposta. Ele não usa o `refresh_token`: quando a pulseira vencer (60 minutos), clique em **Logout** dentro do Authorize e faça o Authorize de novo. Lembre também que o login pelo Authorize conta no rate limit (20 por minuto) e no bloqueio de conta, se a senha estiver errada.

### Num cabeçalho de requisição (frontend)

Toda rota protegida espera o cabeçalho:

```text
Authorization: Bearer eyJhbGciOiJIUzI1NiIs...
```

- A palavra `Bearer`, um espaço e o `access_token` (não o refresh token).
- Sem o cabeçalho, ou com um token inválido ou vencido, a resposta é **401**.

Exemplo em JavaScript (com `fetch`):

```javascript
const resposta = await fetch("http://localhost:8000/users/me", {
  headers: { Authorization: `Bearer ${accessToken}` },
});
if (resposta.status === 401) {
  // a pulseira venceu: chamar /users/refresh com o refresh token,
  // guardar o par novo e repetir este pedido
}
```

Exemplo nos testes (`tests/utils/conftest.py`), que é exatamente o mesmo formato:

```python
return {"Authorization": f"Bearer {token}"}
```

Para o navegador aceitar mandar esse cabeçalho de outro endereço (o frontend em `http://localhost:3000`), a API libera o cabeçalho `Authorization` e as origens configuradas no CORS (veja o documento 04 - Segurança).

## Resumo em 5 pontos

- O router só recebe, chama a action e devolve; cada action mora no seu arquivo e lança `HTTPException` direto. O prefixo `/users` é colocado no `main.py`.
- O login usa formulário (`username` = e-mail, `password`) por causa do padrão OAuth2 e do botão Authorize; ele checa o bloqueio antes da senha e devolve a pulseira (access, 60 min) e o recibo (refresh, 7 dias).
- Rotas que não podem revelar se algo existe respondem sempre igual: login (401 igual), forgot-password (sempre 202), logout (sempre 204), códigos e refresh (um só erro para inexistente, usado ou vencido).
- O `/refresh` faz rotação (o recibo usado é revogado e um novo é entregue) e o `/logout` revoga o recibo da sessão; o access token já entregue vale até vencer.
- No Swagger, use o botão Authorize com o e-mail no campo `username`; no frontend, mande `Authorization: Bearer <access_token>` em toda rota protegida e use o `/refresh` quando vier 401.
