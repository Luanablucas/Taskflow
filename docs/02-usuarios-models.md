# 02 - Usuários: models

Este documento explica todos os models do módulo de usuários (a pasta `app/modules/users/models/`): os formatos de entrada e saída da API e os documentos que ficam salvos no MongoDB. Para cada model você vai ver o que é, como funciona, por que foi feito assim e quais testes o cobrem. Antes de ler, vale ter lido o documento de visão geral do projeto (estrutura de pastas e stack); depois deste, leia o documento 03 - Usuários: actions e rotas, que mostra esses models em uso.

## Dois tipos de model: MainBaseModel e DbModel

### O que é

O pyodmongo (a biblioteca que conversa com o MongoDB, rodando por cima do driver assíncrono Motor) oferece duas classes base, e o projeto usa as duas:

- **MainBaseModel**: um model Pydantic "comum". Serve para validar e dar forma aos dados que chegam no corpo (body) de uma requisição ou que saem na resposta. Não vira coleção no banco.
- **DbModel**: um model que representa um documento salvo no Mongo. Ganha automaticamente os campos `id`, `created_at` e `updated_at`, e pode ser usado com `db.save(...)` e `db.find_one(...)`. Ele declara duas coisas especiais com `ClassVar` (atributo da classe, não um campo do documento):
  - `_collection`: o nome da coleção no Mongo.
  - `_indexes`: a lista de índices que o Mongo deve criar para essa coleção.

Os arquivos ficam assim:

| Arquivo | Tipo | Para que serve |
|---|---|---|
| `user.py` | MainBaseModel (vários) | Formatos de entrada e saída das rotas de usuário |
| `user_db.py` | DbModel `User` | O usuário salvo no banco (coleção `users`) |
| `password_reset.py` | DbModel `PasswordReset` | Pedidos de "esqueci a senha" (coleção `password_resets`) |
| `email_verification.py` | DbModel `EmailVerification` | Códigos de verificação de e-mail (coleção `email_verifications`) |
| `refresh_token.py` | DbModel `RefreshToken` | Sessões abertas, ou seja, os "recibos" (coleção `refresh_tokens`) |
| `rate_limit.py` | DbModel `RateLimit` | Contadores do rate limit por IP (coleção `rate_limits`) |

### Por que entrada e banco são models separados

A regra é: **o cliente nunca escolhe campos internos**. Se a rota de cadastro recebesse direto o `User` do banco, qualquer pessoa poderia mandar no JSON:

```json
{
  "name": "Ana",
  "phone": "11999999999",
  "email": "ana@email.com",
  "password": "SenhaForte1",
  "email_verificado": true,
  "tentativas_falhas": 0,
  "bloqueado_ate": null,
  "id": "um-id-que-eu-escolhi"
}
```

E o Pydantic aceitaria: a pessoa marcaria o próprio e-mail como verificado, escolheria o próprio `id`, zeraria o contador de bloqueio. Pior: o campo `password` do `User` guarda o **hash**, então quem mandasse um texto qualquer ali estaria gravando um "hash" escolhido por ela.

Com um model de entrada separado (`SignUp`), só existem os campos que a pessoa pode mesmo preencher: `name`, `phone`, `email` e `password`. A action `create_user` monta o `User` à mão, campo por campo, e calcula o hash ela mesma. Os campos internos (`tentativas_falhas`, `bloqueado_ate`, `email_verificado`) começam com o valor padrão definido no `User`.

O comentário do próprio código diz isso:

```python
# app/modules/users/models/user.py
# Body do cadastro. É separado do User do banco para o cliente não conseguir mandar campos internos
# (tentativas_falhas, bloqueado_ate, email_verificado...).
class SignUp(MainBaseModel):
```

A mesma lógica vale na saída: em vez de devolver o `User` inteiro, as rotas usam models de resposta (`RegisterMessage`, `AuthMessage`, `UserResponse`) que escolhem a dedo o que sai.

Alternativa descartada: usar um único model para tudo. É menos código, mas mistura "o que o cliente pode mandar", "o que o banco guarda" e "o que a API mostra", que são três coisas diferentes.

## Índices TTL: a faxineira do Mongo

Quatro dos cinco DbModels (`PasswordReset`, `EmailVerification`, `RefreshToken` e `RateLimit`) têm o mesmo índice:

```python
# app/modules/users/models/password_reset.py
_indexes: ClassVar = [
    IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
]
```

### O que é

Um **índice TTL** (Time To Live, "tempo de vida") é um índice especial do Mongo que apaga documentos sozinho. Com `expireAfterSeconds=0` sobre o campo `expira_em`, a regra é: "apague o documento quando o horário de `expira_em` já tiver passado".

### Como funciona

O Mongo tem uma tarefa de fundo que passa pela coleção mais ou menos a cada 60 segundos e apaga o que venceu. É a faxineira que passa a cada ~1 minuto: ela limpa, mas não fica parada na porta esperando cada coisa vencer.

### Por que

- Sem o TTL, pedidos de reset, códigos e tokens vencidos se acumulariam para sempre no banco.
- Como a faxineira pode atrasar até ~1 minuto, **o código nunca confia só no TTL**: toda action que usa esses documentos também compara `expira_em` com a hora atual (por exemplo, `reset.expira_em < agora` no `reset_password`). Assim um código vencido há 20 segundos, que ainda não foi apagado, também é recusado.

Dois detalhes técnicos que aparecem no código:

- `find_one(..., tz_info=timezone.utc)`: faz as datas voltarem do banco com fuso horário (UTC). Sem isso, a data viria "sem fuso" e o Python se recusaria a compará-la com `datetime.now(timezone.utc)`.
- O Mongo guarda datas com precisão de milissegundos. Uma data salva e lida de volta pode perder os microssegundos; por isso as comparações são sempre de "antes/depois", nunca de igualdade exata.

## user.py: os formatos de entrada e saída

Todos os models deste arquivo são `MainBaseModel`. O próprio arquivo explica:

```python
# app/modules/users/models/user.py
# Formatos de entrada e saída da API: o que chega no body e o que é devolvido na resposta.
# São MainBaseModel, e não DbModel: não viram coleção no Mongo, só validam e moldam os dados.
```

### SignUp (corpo do cadastro)

**O que é**: o corpo do `POST /users/`.

```python
class SignUp(MainBaseModel):
    name: str
    # Exatamente 11 caracteres (DDD + celular). Obs: só confere o tamanho, não se são todos números.
    phone: str = Field(max_length=11, min_length=11)
    email: EmailStr
    password: str
```

**Como funciona**, campo a campo:

- `name`: texto livre, sem validação extra.
- `phone`: precisa ter exatamente 11 caracteres (`min_length=11` e `max_length=11`), o tamanho de DDD + celular. Atenção: só o tamanho é conferido; `"abcdefghijk"` passaria.
- `email`: `EmailStr` é um tipo do Pydantic que confere se o texto tem formato de e-mail. Se não tiver, a resposta é 422.
- `password`: texto, que passa pelas regras de senha forte (veja abaixo).

Além dos tipos, há dois **validators** (funções que o Pydantic roda automaticamente para validar ou transformar um campo):

```python
@field_validator("email", mode="after")
@classmethod
def validate_email(cls, value):
    return to_lower_case(value)

@field_validator("password", mode="after")
@classmethod
def validate_password_register(cls, value):
    return validate_password(value)
```

- `mode="after"` quer dizer "rode depois da validação de tipo". No e-mail, o `EmailStr` já confirmou o formato; o validator só passa o texto para minúsculas com `to_lower_case` (de `app/utils/string.py`).
- Na senha, o validator chama `validate_password` de `services/passwords.py`.

**As regras de senha forte** (`app/modules/users/services/passwords.py`), na ordem em que são checadas:

1. Pelo menos uma letra maiúscula.
2. Pelo menos uma letra minúscula.
3. Pelo menos um número.
4. Pelo menos 8 caracteres.

```python
def validate_password(password: str):
    if not any(c.isupper() for c in password):
        raise ValueError("A senha deve conter pelo menos uma letra maiúscula.")
    ...
    if len(password) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")
    return password
```

A função lança `ValueError`, e não `HTTPException`. Isso é de propósito: ela roda dentro de um `field_validator`, e o Pydantic transforma um `ValueError` numa resposta **422** com a mensagem. Se ela lançasse `HTTPException`, ficaria presa ao FastAPI e não poderia ser testada sozinha.

**Por que assim**:

- E-mail em minúsculas: `Ana@Email.com` e `ana@email.com` são o mesmo endereço. Guardando sempre em minúsculas, o login (que também passa o `username` para minúsculas) compara o mesmo texto, e ninguém cria duas contas mudando só as maiúsculas.
- Regras de senha num arquivo de services: as mesmas regras são usadas em três lugares (`SignUp`, `PasswordChange` e `RedefinirSenha`). Escritas uma vez só, não ficam diferentes entre si, e podem ser testadas sem banco nem HTTP.

**Testes que cobrem**:

- `test_cadastro_valido_retorna_201`, `test_senha_fraca_retorna_422` (em `tests/utils/test_users_api.py`).
- `test_validate_password_valida_senha`, `test_validate_password_lanca_erro_para_senha_invalida_numero`, `test_validate_password_lanca_erro_para_senha_invalida_maiuscula`, `test_validate_password_lanca_erro_para_senha_invalida_minuscula`, `test_validate_password_lanca_erro_para_senha_invalida_tamanho` (em `tests/utils/test_password.py`, testes puros, sem banco).
- `test_to_lower_case_deixa_minuscula` (em `tests/utils/test_string.py`).

### RegisterMessage (resposta do cadastro)

```python
class RegisterMessage(MainBaseModel):
    message: str
    email: EmailStr
```

**O que é**: a resposta do `POST /users/` (status 201). Só uma mensagem e o e-mail cadastrado (já em minúsculas).

**Por que**: a resposta nunca devolve a senha, nem o hash. Não há nenhum motivo para o cliente receber esses dados de volta.

**Teste**: `test_cadastro_valido_retorna_201`.


### Token (o conteúdo do JWT)

```python
# O que vai dentro do JWT: só o 'sub' (subject = id do usuário). O JWT é assinado, mas não é criptografado:
# qualquer um consegue ler o conteúdo dele, por isso nada sensível entra aqui. O 'exp' é colocado em create_access_token.
class Token(MainBaseModel):
    sub: str
```

**O que é**: o formato dos dados que vão dentro do access token (o JWT). `sub` vem de "subject" e guarda o id do usuário.

**Como funciona**: no login e no refresh, a action monta `Token(sub=str(user_db.id))`, transforma em dicionário com `.model_dump()` e entrega para `create_access_token`, que acrescenta o `exp` (validade). No `get_current_user`, o `sub` lido do JWT é validado de novo com `Token(sub=user_id)`.

**Por que só o id**: o JWT pode ser lido por qualquer pessoa que tenha o token (o conteúdo é só codificado em base64, não é escondido). Então nada sensível entra ali, nem e-mail, nem nome, nem nível de acesso. Veja o documento 04 - Segurança.

### AuthMessage (resposta do login e do refresh)

```python
class AuthMessage(MainBaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: str
```

**O que é**: a resposta de `POST /users/login` e de `POST /users/refresh`. Exemplo:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "refresh_token": "q3Z8...43 caracteres..."
}
```

**Campo a campo**:

- `access_token`: o JWT, a **pulseira do show**. Vale 60 minutos e é mostrada em toda rota protegida.
- `token_type`: sempre `"bearer"`. É o padrão do OAuth2 e diz ao cliente como usar o token: no cabeçalho `Authorization: Bearer <access_token>`. "Bearer" quer dizer "portador": quem porta o token tem o acesso.
- `refresh_token`: um código aleatório, o **recibo da recepção**. Vale 7 dias e serve só para trocar por um par novo no `/users/refresh` quando a pulseira vencer.

**Por que dois tokens**: a pulseira curta limita o estrago se vazar; o recibo, por estar registrado no banco, pode ser cancelado no logout. Explicação completa no documento 04 - Segurança.

**Testes**: `test_login_valido_retorna_200`, `test_login_devolve_refresh_token_salvo_como_hash`, `test_refresh_valido_devolve_tokens_novos`.

### UserResponse (resposta do /me) e o response_model

```python
class UserResponse(MainBaseModel):
    name: str
    phone: str
    email: EmailStr
    email_verificado: bool
```

**O que é**: o formato da resposta do `GET /users/me`.

**Como funciona**: a rota devolve o `User` inteiro que veio do banco:

```python
# app/modules/users/routers/main_routers.py
@router.get("/me", name="Obter Usuário Atual", status_code=status.HTTP_200_OK, response_model=UserResponse)
async def get_current_user_router(current_user = Depends(get_current_user)):
    return current_user
```

Mas, por causa do `response_model=UserResponse`, o FastAPI **filtra** o objeto antes de enviar: só saem `name`, `phone`, `email` e `email_verificado`. Ficam de fora `password` (o hash), `tentativas_falhas`, `bloqueado_ate`, `id`, `created_at` e `updated_at`.

**Por que**: o `response_model` é uma rede de segurança. Mesmo que alguém, no futuro, devolva o objeto do banco sem pensar, o hash da senha não vaza. O hash não é a senha, mas com ele um atacante pode tentar adivinhar a senha offline, no computador dele, sem passar pelo bloqueio de conta nem pelo rate limit. Os campos de bloqueio também não interessam ao cliente e dariam pistas a um atacante.

**Testes**: `test_usuario_novo_nao_esta_verificado` e `test_verificar_email_valido_retorna_204` leem `email_verificado` no `/me`.

### PasswordChange (trocar senha estando logada)

```python
class PasswordChange(MainBaseModel):
    senha_atual: str
    nova_senha: str

    @field_validator("nova_senha", mode="after")
    @classmethod
    def validate_password_register(cls, value):
        return validate_password(value)
```

**O que é**: o corpo do `POST /users/me/change-password`.

**Como funciona**: só a `nova_senha` passa pelas regras de senha forte. A `senha_atual` não passa, porque ela só precisa estar **certa**, e a conferência é feita na action com o hash do banco.

**Por que pedir a senha atual**: quem roubou só o access token não sabe a senha, então não consegue trocar a senha e tomar a conta.

**Testes**: `test_trocar_senha_retorna_204`, `test_trocar_senha_com_senha_atual_errada_retorna_400`, `test_trocar_senha_fraca_retorna_422`.

### EsqueciSenha (pedir redefinição)

```python
class EsqueciSenha(MainBaseModel):
    email: EmailStr

    @field_validator("email", mode="after")
    @classmethod
    def validate_email(cls, value):
        return to_lower_case(value)
```

**O que é**: o corpo do `POST /users/forgot-password`. Só o e-mail, também em minúsculas, para achar o usuário do mesmo jeito que no cadastro e no login.

**Testes**: `test_forgot_password_envia_email`, `test_forgot_password_email_inexistente_retorna_202_sem_email`.

### RedefinirSenha (usar o código do e-mail)

```python
class RedefinirSenha(MainBaseModel):
    token: str
    nova_senha: str
    # nova_senha também passa por validate_password
```

**O que é**: o corpo do `POST /users/reset-password`: o código que chegou por e-mail e a nova senha, que passa pelas regras de senha forte.

**Testes**: `test_reset_password_valido_troca_a_senha`, `test_reset_password_token_invalido_retorna_400`, `test_reset_password_token_usado_retorna_400`, `test_reset_password_token_expirado_retorna_400`.

### VerificarEmail

```python
class VerificarEmail(MainBaseModel):
    token: str
```

**O que é**: o corpo do `POST /users/verify-email`, com o código recebido por e-mail no cadastro.

**Testes**: `test_verificar_email_valido_retorna_204` e os outros testes `test_verificar_email_*`.

### RenovarToken e EncerrarSessao

```python
# RenovarToken e EncerrarSessao têm o mesmo campo, mas são classes separadas: cada rota tem o seu formato
# e, se uma mudar no futuro, a outra não é afetada.
class RenovarToken(MainBaseModel):
    refresh_token: str

class EncerrarSessao(MainBaseModel):
    refresh_token: str
```

**O que é**: o corpo de `POST /users/refresh` (`RenovarToken`) e de `POST /users/logout` (`EncerrarSessao`). Os dois recebem só o refresh token.

**Por que duas classes iguais**: cada rota tem o seu próprio formato. Se um dia o logout precisar de um campo a mais (por exemplo, "sair de todos os aparelhos"), dá para mudar o `EncerrarSessao` sem mexer no refresh. A documentação do `/docs` também fica mais clara, com um nome para cada coisa.

**Testes**: `test_refresh_*` e `test_logout_*` em `tests/utils/test_users_api.py`.

## user_db.py: o User salvo no banco

```python
# app/modules/users/models/user_db.py
class User(DbModel):
    name: str
    phone: str
    email: EmailStr = Field(index=True, unique=True)
    password: str
    _collection: ClassVar = "users"
    tentativas_falhas: int = 0
    bloqueado_ate: datetime | None = None
    email_verificado: bool = False
```

**Coleção**: `users`.

### Campos e por que cada um existe

| Campo | Tipo | Valor inicial | Para que serve |
|---|---|---|---|
| `id`, `created_at`, `updated_at` | automáticos do DbModel | preenchidos pelo pyodmongo | Identificar o documento e registrar quando foi criado/alterado. O `id` é o que vai no `sub` do JWT |
| `name` | texto | vem do cadastro | Nome da pessoa |
| `phone` | texto | vem do cadastro | Telefone (11 caracteres, validado no `SignUp`) |
| `email` | `EmailStr` | vem do cadastro, em minúsculas | Login e envio de e-mails. Índice único |
| `password` | texto | hash bcrypt | **Nunca** a senha pura, sempre o hash calculado por `hash_password` |
| `tentativas_falhas` | inteiro | `0` | Quantas senhas erradas seguidas. No 5º erro, a conta é bloqueada e o contador volta a 0 |
| `bloqueado_ate` | data ou `None` | `None` | Até quando a conta está bloqueada (o cofre travado). `None` = não está bloqueada |
| `email_verificado` | booleano | `False` | Vira `True` no `/verify-email`. Hoje só informa (aparece no `/me`); o login não exige |

### O índice único do e-mail

```python
# index + unique: o próprio Mongo garante que não existem dois usuários com o mesmo e-mail,
# mesmo que dois cadastros cheguem ao mesmo tempo. O índice também deixa rápida a busca por e-mail no login.
email: EmailStr = Field(index=True, unique=True)
```

Aqui o índice é declarado direto no campo, com o `Field` do pyodmongo (os outros models usam `_indexes`, porque o TTL precisa de uma opção extra, o `expireAfterSeconds`).

**Por que o índice, se a action já confere o e-mail antes?** O `create_user` faz um `find_one` e devolve 409 se o e-mail já existe. Mas imagine dois cadastros com o mesmo e-mail chegando ao mesmo tempo: os dois fazem o `find_one`, os dois não acham nada, os dois salvam. A conferência na action dá uma mensagem clara no caso normal; o índice único é a garantia final, feita pelo próprio banco. Bônus: o índice deixa rápida a busca por e-mail, que acontece em todo login.

### Por que `tentativas_falhas` e `bloqueado_ate` ficam no usuário

O bloqueio é **por conta**, então faz sentido guardá-lo no documento da conta. O login já busca o usuário pelo e-mail; com esses campos ali, não precisa de outra consulta. Veja o documento 04 - Segurança para a regra completa.

**Testes que cobrem o User**: `test_email_duplicado_retorna_409` (e-mail único), `test_sexta_tentativa_errada_retorna_423`, `test_bloqueio_vale_mesmo_com_senha_certa`, `test_login_certo_zera_as_tentativas` (campos de bloqueio), `test_usuario_novo_nao_esta_verificado` (`email_verificado` começa `False`).

## password_reset.py: PasswordReset

```python
# app/modules/users/models/password_reset.py
class PasswordReset(DbModel):
    _collection: ClassVar = "password_resets"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime     
    usado_em: datetime | None = None
```

**O que é**: um pedido de redefinição de senha, criado no `POST /users/forgot-password`.

**Coleção**: `password_resets`. **Índice**: TTL em `expira_em`.

| Campo | Para que serve |
|---|---|
| `user_id` | De quem é o pedido (o id do usuário, em texto) |
| `token_hash` | O hash sha256 do código enviado por e-mail. O código puro nunca é salvo |
| `expira_em` | Agora + **30 minutos**. Usado pela action e pelo TTL |
| `usado_em` | `None` enquanto o código não foi usado; recebe a data e hora quando é usado. Impede usar o mesmo código duas vezes |

**Por que marcar `usado_em` em vez de apagar o documento**: se o documento fosse apagado, uma segunda tentativa com o mesmo código seria "código não encontrado", o que também daria 400. Mas marcar a data deixa um registro de quando o código foi usado, e o TTL apaga o documento depois de qualquer jeito.

**Testes**: `test_reset_password_valido_troca_a_senha`, `test_reset_password_token_invalido_retorna_400`, `test_reset_password_token_usado_retorna_400`, `test_reset_password_token_expirado_retorna_400`.

## email_verification.py: EmailVerification

```python
# app/modules/users/models/email_verification.py
class EmailVerification(DbModel):
    _collection: ClassVar = "email_verifications"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime
    usado_em: datetime | None = None
```

**O que é**: o código de verificação de e-mail, criado no cadastro.

**Coleção**: `email_verifications`. **Índice**: TTL em `expira_em`.

Os campos são os mesmos do `PasswordReset`, com uma diferença: `expira_em` é agora + **24 horas** (é normal a pessoa demorar mais para abrir o e-mail de boas-vindas do que um e-mail de "esqueci a senha", que ela mesma acabou de pedir).

**Por que uma coleção separada do PasswordReset, se os campos são iguais?** Para que um tipo de código não sirva no lugar do outro. Um código de reset é procurado só em `password_resets`, e um de verificação só em `email_verifications`. Se ficassem juntos, alguém poderia usar um código de verificação para trocar a senha.

**Testes**: `test_cadastro_envia_email_de_verificacao`, `test_verificar_email_valido_retorna_204`, `test_verificar_email_token_invalido_retorna_400`, `test_verificar_email_token_usado_retorna_400`, `test_verificar_email_token_expirado_retorna_400`, `test_codigo_de_reset_nao_verifica_email`.

## refresh_token.py: RefreshToken

```python
# app/modules/users/models/refresh_token.py
class RefreshToken(DbModel):
    _collection: ClassVar = "refresh_tokens"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    user_id: str
    token_hash: str
    expira_em: datetime
    revogado_em: datetime | None = None
```

**O que é**: uma sessão aberta, ou seja, um recibo da recepção. Cada login cria um; cada refresh revoga o usado e cria outro.

**Coleção**: `refresh_tokens`. **Índice**: TTL em `expira_em`.

| Campo | Para que serve |
|---|---|
| `user_id` | De quem é o token. No refresh, é com ele que a API sabe para quem gerar o access token novo |
| `token_hash` | O hash sha256 do token. Se alguém ler o banco, não consegue usar os tokens que estão lá |
| `expira_em` | Agora + **7 dias** (`DIAS_REFRESH_TOKEN` em `services/auth.py`) |
| `revogado_em` | `None` = ativo. Recebe a data e hora quando o token é usado num refresh (rotação) ou passa por um logout |

**Por que existe essa coleção**: um JWT não pode ser "cancelado"; ele vale até o `exp`. Já o refresh token está registrado no banco, então dá para revogá-lo. É isso que torna o logout real.

**Por que `revogado_em` e não apagar**: mesmo motivo do `usado_em`. E a pessoa pode ter várias sessões (celular e computador): cada uma é um documento, e revogar uma não mexe nas outras.

**Testes**: `test_login_devolve_refresh_token_salvo_como_hash`, `test_refresh_valido_devolve_tokens_novos`, `test_refresh_token_invalido_retorna_401`, `test_refresh_token_reutilizado_retorna_401`, `test_refresh_token_expirado_retorna_401`, `test_logout_retorna_204_e_bloqueia_o_refresh`, `test_logout_repetido_retorna_204`, `test_logout_com_token_inventado_retorna_204`, `test_logout_encerra_so_a_propria_sessao`.

## rate_limit.py: RateLimit

```python
# app/modules/users/models/rate_limit.py
class RateLimit(DbModel):
    _collection: ClassVar = "rate_limits"
    _indexes: ClassVar = [
        IndexModel([("expira_em", ASCENDING)], name="ttl_expira_em", expireAfterSeconds=0),
    ]
    chave: str
    contador: int = 0
    expira_em: datetime
```

**O que é**: uma página do caderno da atendente da cafeteria. Cada página é de um IP numa rota e guarda quantos pedidos ele fez e até que horas essa contagem vale. Quem usa é `services/rate_limit.py`.

**Coleção**: `rate_limits`. **Índice**: TTL em `expira_em`.

| Campo | Para que serve |
|---|---|
| `chave` | Quem pede e onde, no formato `"rota:ip"`, por exemplo `"login:189.40.12.7"`. A rota entra na chave para que cada rota tenha o seu contador: errar o login 10 vezes não bloqueia o `/refresh` da mesma pessoa |
| `contador` | Quantos pedidos esse IP fez nessa rota dentro da janela atual. Começa em 0 |
| `expira_em` | Quando a janela termina. É o horário em que a contagem "zera" e também a base do cálculo do cabeçalho `Retry-After` |

**Por que TTL aqui**: quando a janela termina, a página não serve mais. Sem o TTL, a coleção acumularia um documento para cada IP que já visitou a API.

**Testes**: `test_login_acima_do_limite_retorna_429`, `test_limite_de_uma_rota_nao_bloqueia_outra`, `test_janela_vencida_libera_de_novo`, `test_cadastro_acima_do_limite_retorna_429` (em `tests/utils/test_rate_limit.py`). O funcionamento completo está no documento 04 - Segurança.

## Quadro comparativo dos DbModels

| Model | Coleção | Índices | Prazo | Campo de "já usado" |
|---|---|---|---|---|
| `User` | `users` | `email` único | não expira | não tem |
| `PasswordReset` | `password_resets` | TTL em `expira_em` | 30 minutos | `usado_em` |
| `EmailVerification` | `email_verifications` | TTL em `expira_em` | 24 horas | `usado_em` |
| `RefreshToken` | `refresh_tokens` | TTL em `expira_em` | 7 dias | `revogado_em` |
| `RateLimit` | `rate_limits` | TTL em `expira_em` | tamanho da janela da rota | não tem (usa `contador`) |

## Resumo em 5 pontos

- Models de entrada e saída (`MainBaseModel`, em `user.py`) são separados do documento do banco (`DbModel`, em `user_db.py`): o cliente nunca consegue mandar `id`, `tentativas_falhas`, `email_verificado` ou o hash, e a resposta nunca mostra o hash.
- Os validators do `SignUp`, `EsqueciSenha`, `PasswordChange` e `RedefinirSenha` deixam o e-mail em minúsculas e aplicam as regras de senha forte de `services/passwords.py`; um `ValueError` vira 422.
- O `User` tem e-mail com índice único (garantia final contra cadastros duplicados), a senha como hash bcrypt e os campos do bloqueio de conta e da verificação de e-mail.
- `PasswordReset`, `EmailVerification` e `RefreshToken` seguem o mesmo molde: `user_id`, `token_hash` (sha256, nunca o código puro), `expira_em` com índice TTL e um campo que marca o uso (`usado_em` ou `revogado_em`).
- O TTL é a faxineira que passa a cada ~1 minuto; por isso o código sempre confere `expira_em` também, e lê as datas com `tz_info=timezone.utc`.
