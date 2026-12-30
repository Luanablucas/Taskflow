# 10 - Limitações conhecidas

Este documento lista o que o TaskFlow ainda não faz bem, onde pode dar erro e o que ficou assim por decisão. Cada item diz o que acontece, dá um exemplo concreto, explica por que ficou assim e como resolveria. Todos os itens foram conferidos no código atual. Vale ler depois dos documentos 03 - Usuários - actions e rotas, 04 - Segurança, 07 - Tarefas recorrentes e 08 - Compartilhamento, porque os nomes citados aqui são explicados lá.

Conhecer as limitações do próprio código não é sinal de código ruim: é sinal de que você sabe onde ele pode quebrar. Em entrevista e em code review, essa é uma das coisas que mais contam.

## Segurança

### Trocar ou resetar a senha não encerra as outras sessões

- O que acontece: change_password e reset_password só trocam o hash da senha. Os refresh tokens que já existiam continuam valendo até expirar (7 dias) ou até um logout. O próprio código avisa, em app/modules/users/actions/change_password.py:

```python
# Obs: os refresh tokens que já existiam continuam valendo depois da troca (as outras sessões não são encerradas).
user.password = hash_password(dados.nova_senha)
await db.save(user)
```

- Exemplo: alguém roubou o refresh token da Ana. Ela percebe e troca a senha. O ladrão continua chamando /users/refresh e recebendo access tokens novos por até 7 dias (a cada refresh o prazo recomeça, porque o token novo vale mais 7 dias).
- Por que ficou assim: o refresh token foi construído depois da troca e do reset de senha, e a revogação em massa não entrou no escopo daquela etapa.
- Como resolveria: depois de salvar a senha nova, revogar todos os refresh tokens ativos da usuária com uma única operação no banco, por exemplo db._db["refresh_tokens"].update_many({"user_id": str(user.id), "revogado_em": None}, {"$set": {"revogado_em": agora}}). Na troca de senha estando logada, dá para devolver um par novo de tokens para a sessão atual não cair. Criar um teste: login, trocar senha, refresh com o token antigo → 401.

### Envio de e-mail no forgot-password pode revelar se o e-mail existe

- O que acontece: a rota sempre responde 202 com a mesma mensagem, para não revelar quem tem conta. Mas, quando o e-mail existe, a action salva o pedido no banco e envia o e-mail pelo smtplib (que é lento); quando não existe, ela sai na hora. Além disso, se o envio falhar, a resposta vira 500, e o 500 só acontece para e-mails cadastrados.
- Exemplo: um atacante mede o tempo de resposta. ninguem@x.com responde em 5 ms; ana@x.com responde em 200 ms. Ele descobre que a Ana tem conta, sem olhar a mensagem.
- Por que ficou assim: a mensagem igual resolve o caso mais óbvio; o "canal lateral" do tempo é um problema mais sutil.

### Rate limit: contagem não atômica

- O que acontece: o services/rate_limit.py faz três passos separados: ler o contador (find_one), somar 1 em memória e salvar (db.save). Se vários pedidos chegarem ao mesmo tempo, todos podem ler o mesmo valor antes de qualquer um salvar.
- Exemplo: o contador do login está em 19 (limite 20). Chegam 10 pedidos no mesmo instante; todos leem 19, todos passam e todos salvam 20. Passaram 10 pedidos em vez de 1. Outro caso: no primeiro pedido de um IP, dois pedidos simultâneos não encontram documento e cada um cria o seu, porque o campo chave não tem índice único; a coleção fica com duas "páginas" para o mesmo IP.
- Por que ficou assim: ler, decidir e salvar é o jeito mais fácil de entender a lógica; o próprio arquivo registra a limitação em comentário.

### Rate limit atrás de proxy

- O que acontece: o IP vem de request.client.host. Atrás de um proxy (nginx, load balancer), esse IP é o do proxy, e todos os usuários passam a dividir o mesmo contador.
- Exemplo: em produção atrás de um nginx, 20 pessoas diferentes fazem login no mesmo minuto e a 21ª recebe 429, mesmo nunca tendo tentado antes.
- Por que ficou assim: em desenvolvimento e nos testes não há proxy.
- Como resolveria: ler o IP real do cabeçalho X-Forwarded-For, mas só quando o pedido vier de um proxy confiável. Se a API aceitar esse cabeçalho de qualquer um, o atacante manda um X-Forwarded-For diferente a cada pedido e escapa do limite. O uvicorn tem as opções --proxy-headers e --forwarded-allow-ips para isso.

### Rate limit: janela fixa permite rajada na virada

- O que acontece: a janela começa no primeiro pedido e dura um tempo fixo (60 s no login). Quando ela acaba, o contador volta a zero de uma vez.
- Exemplo: um IP faz 1 login às 12:00:00 (a janela vai até 12:01:00), espera, faz 19 logins às 12:00:59 e mais 20 às 12:01:01. Foram 39 pedidos em 2 segundos, com limite "20 por minuto".
- Por que ficou assim: janela fixa é o algoritmo mais simples (um documento com contador e prazo), suficiente para o objetivo de frear ataques de força bruta.

### Login não exige e-mail verificado (decisão deliberada)

- O que acontece: a verificação de e-mail só marca email_verificado=True; o login funciona do mesmo jeito para quem não verificou.
- Exemplo: alguém cadastra uma conta com o e-mail de outra pessoa e já consegue usar a API. A dona do e-mail recebe o código, mas não precisa fazer nada.
- Por que ficou assim: decisão de produto. Bloquear o login exigiria também uma rota para reenviar o código (hoje não existe), e o objetivo era aprender o fluxo do código de uso único sem travar a usuária.

### /logout sem rate limit (decisão deliberada)

- O que acontece: as rotas de autenticação têm limitar(...), menos o /logout.
- Exemplo: um script pode chamar /logout milhares de vezes por minuto; cada chamada faz uma busca no banco.
- Por que ficou assim: o refresh token tem cerca de 43 caracteres aleatórios (secrets.token_urlsafe(32)), então adivinhar um por tentativa é impossível, e a rota sempre responde 204 sem revelar nada. Limitar o logout poderia impedir uma pessoa legítima de sair da conta.


### Trocar senha não tem limite de tentativas

- O que acontece: POST /users/me/change-password confere a senha_atual, mas não tem rate limit nem contador de erros (o bloqueio de 5 tentativas só existe no /login).
- Exemplo: alguém conseguiu o access token da Ana (por 60 minutos). Ele não sabe a senha, mas pode chamar a rota em loop testando senha_atual até acertar, e aí trocar a senha e tomar a conta.
- Por que ficou assim: a rota exige login, então pareceu protegida; o rate limit foi aplicado só às rotas públicas de autenticação.

### Tempo de resposta do login revela quais e-mails têm conta

- O que acontece: quando o e-mail não existe, o login responde 401 na hora. Quando existe, ele roda o bcrypt para conferir a senha, o que é lento de propósito (dezenas de milissegundos). A mensagem é a mesma, mas o tempo é diferente. O 423 de conta bloqueada também só aparece para e-mails cadastrados.
- Exemplo: um script mede o tempo do login com várias listas de e-mails e descobre quais têm conta no TaskFlow.
- Por que ficou assim: a mensagem igual resolve o vazamento óbvio; o vazamento por tempo é mais sutil.

### Compartilhar revela se um e-mail tem conta

- O que acontece: POST /tasks/{id}/compartilhamentos responde 404 "Usuário não encontrado" para e-mails sem conta. Qualquer pessoa logada pode criar uma tarefa própria e usar essa rota para testar e-mails.
- Por que ficou assim: a mensagem clara ajuda a dona a perceber que digitou o e-mail errado.

## Confiabilidade

### Refresh não é atômico

- O que acontece: renovar_token busca o refresh token, confere se está ativo, marca revogado_em e salva, em passos separados. Dois pedidos /users/refresh com o mesmo token, chegando ao mesmo tempo, podem os dois passar pela conferência antes de qualquer um salvar, e os dois recebem um par novo.
- Exemplo: o app abre duas abas e as duas renovam juntas; ou um ladrão usa o token ao mesmo tempo que a dona.
- Por que ficou assim: é o mesmo padrão "buscar → conferir → salvar" usado no resto do projeto, simples de ler.


### A próxima ocorrência é salva antes da original

- O que acontece: no task_edit, ao finalizar uma tarefa recorrente, a nova ocorrência é salva primeiro e só depois a original (com proxima_ocorrencia_id). Se o segundo save falhar, a nova ocorrência existe, mas a original não aponta para ela; finalizar de novo criaria uma segunda cópia.
- Por que ficou assim: a ordem é necessária para ter o id da nova antes de carimbar a original, e falhas entre dois saves seguidos são raras.

### Cadastro simultâneo com o mesmo e-mail responde 500 em vez de 409

- O que acontece: o create_user primeiro procura o e-mail e, se não acha, salva. Entre a busca e o save existe um pequeno intervalo. O índice único do e-mail (Field(index=True, unique=True) em user_db.py) barra o segundo cadastro no banco, então nunca existem duas contas iguais. Mas o erro do banco não é tratado: o pyodmongo salva com bulk_write, e o driver lança um BulkWriteError (erro de chave duplicada, código 11000, o mesmo motivo de um DuplicateKeyError). Como ninguém captura esse erro, a resposta é 500.
- Exemplo: um botão "Cadastrar" clicado duas vezes muito rápido. Os dois pedidos fazem a busca ao mesmo tempo, os dois não encontram nada, o primeiro salva e o segundo recebe 500 em vez de 409 "Email já existe".
- Por que ficou assim: a checagem prévia cobre o caso comum com uma mensagem clara, e o índice garante a integridade. Só faltou traduzir o erro do caso raro.

### Envio de e-mail síncrono dentro de rotas async

- O que acontece: enviar_email usa smtplib, que não tem await. Enquanto conecta e envia, o event loop fica parado: a API inteira deixa de atender outros pedidos, não só o do cadastro.
- Exemplo 1 (lentidão): o servidor SMTP demora 3 segundos para responder. Durante esses 3 segundos, até um GET /tasks/ de outra pessoa fica esperando.
- Exemplo 2 (cadastro pela metade): no create_user, o usuário e o código de verificação já foram salvos quando o e-mail é enviado. Se o Mailpit estiver fora do ar, o smtplib lança erro e a resposta é 500. A pessoa acha que o cadastro falhou, tenta de novo e recebe 409 "Email já existe". Ela tem conta, mas nunca recebeu o código, e não existe rota para reenviá-lo.
- Por que ficou assim: smtplib vem com o Python e é simples de entender; em desenvolvimento, com o Mailpit local, o envio é quase instantâneo.

### reset_password e verify_email quebram se o usuário não existir mais

- O que acontece: as duas actions buscam o usuário pelo user_id guardado no código e usam o resultado direto, sem conferir se veio None. Em app/modules/users/actions/reset_password.py:

```python
user = await db.find_one(Model=User, query=User.id == reset.user_id)
user.password = hash_password(dados.nova_senha)
```

- Exemplo: o usuário pediu o reset e, antes de usar o código, foi apagado do banco. Ao usar o código, find_one devolve None e user.password dá AttributeError ("'NoneType' object has no attribute 'password'"), que vira 500. Como o erro acontece antes de marcar usado_em, o código também não é queimado. O mesmo vale para verify_email com user.email_verificado.
- Por que ficou assim: hoje a API não tem rota para apagar usuários, então isso só acontece se alguém apagar o documento direto no banco. Por isso é um caso raro.

## Regras de negócio

### PATCH não consegue desligar a recorrência

- O que acontece: o task_update usa dados.model_dump(exclude_none=True). Mandar "recorrencia": null produz None, e o exclude_none descarta esse campo, como se ele nem tivesse sido enviado.
- Exemplo: a Ana tinha uma reunião semanal e quer que ela pare de se repetir. Ela manda PATCH /tasks/{id} com {"recorrencia": null}, recebe 200, mas a tarefa continua "semanal". Ao finalizar, a próxima ocorrência é criada mesmo assim.
- Por que ficou assim: exclude_none é o jeito mais simples de fazer edição parcial ("o que não veio, não muda"), mas ele não distingue "não mandei" de "mandei vazio".

### A próxima ocorrência pode nascer no passado

- O que acontece: montar_proxima_ocorrencia soma o intervalo às datas da tarefa original, e não à data em que ela foi finalizada. O model só confere se o início é antes do fim; a regra "prazo no passado" fica nas actions de criar e editar e não é aplicada aqui.
- Exemplo: tarefa semanal com prazo 01/03. A Ana só finaliza em 25/03. A próxima ocorrência é criada com prazo 08/03, que já passou, e nasce marcada como atrasada. Ela precisa finalizar essa (e a seguinte, com prazo 15/03) até alcançar o presente.
- Por que ficou assim: avançar a partir da data original mantém a série regular (sempre segunda-feira, 9h) e é fácil de testar com datas fixas.

### Compartilhamentos não passam para a próxima ocorrência (decisão de produto)

- O que acontece: a nova ocorrência nasce com compartilhamentos vazio (services/recorrencia.py não copia esse campo).
- Exemplo: a reunião semanal estava compartilhada com a Maria. Depois que a Ana finaliza, a tarefa da semana seguinte não aparece em /tasks/compartilhadas para a Maria.
- Por que ficou assim: decisão de produto. Copiar acessos automaticamente pode expor tarefas futuras a alguém que só deveria ver aquela ocorrência.

### A convidada não consegue sair sozinha de uma tarefa

- O que acontece: a rota DELETE /tasks/{id}/compartilhamentos/{user_id} exige nível "dono" (task_unshare chama buscar_tarefa_com_acesso(id, user, "dono")).
- Exemplo: a Maria foi convidada para uma tarefa que não quer mais ver. Ela chama a rota com o próprio user_id e recebe 403. Só a dona pode tirá-la.
- Por que ficou assim: a rota foi pensada como ferramenta da dona, e "só a dona mexe nos compartilhamentos" é uma regra simples de explicar.

### Restaurar é só da dona (convidada recebe 404)

- O que acontece: task_restore busca a tarefa com owner_id == str(user.id). Para uma convidada, mesmo com "edicao", a busca não acha nada e a resposta é 404.
- Exemplo: a Ana apaga sem querer uma tarefa compartilhada com a Maria (edição). A Maria tenta POST /tasks/{id}/restore e recebe 404 "Tarefa não encontrada".
- Por que ficou assim: só a dona pode apagar, então faz sentido que só ela possa desfazer. O 404 (e não 403) segue o padrão de não confirmar o que a pessoa não enxerga: tarefas na lixeira não aparecem para convidados.

### Subtarefas podem ser alteradas numa tarefa finalizada

- O que acontece: task_update recusa editar uma tarefa finalizada (409), mas as actions de subtarefa (criar, editar, apagar) não olham o status.
- Exemplo: a Ana finaliza uma tarefa com todas as subtarefas concluídas e depois adiciona uma subtarefa nova. A tarefa continua "finalizado" com uma subtarefa aberta, algo que a regra pode_finalizar nunca permitiria.

### Série mensal "escorrega" no fim do mês

- O que acontece: cada ocorrência é calculada a partir da anterior. Com relativedelta, 31/01 + 1 mês = 28/02 (correto), mas 28/02 + 1 mês = 28/03, e não 31/03. Depois de fevereiro, a série fica no dia 28 para sempre.

### Telefone só confere o tamanho

- O que acontece: no SignUp, phone: str = Field(max_length=11, min_length=11) aceita qualquer texto de 11 caracteres.
- Exemplo: {"phone": "abcdefghijk"} ou {"phone": "11 9999-999"} são aceitos no cadastro (201).
- Por que ficou assim: a regra combinada era "DDD + celular = 11 caracteres"; validar o formato ficou para depois (o próprio comentário em user.py registra isso).

## Prioridade sugerida

| Item | Seção | Prioridade | Motivo |
|---|---|---|---|
| Troca/reset de senha não revoga refresh tokens | Segurança | Alta | Deixa um token roubado valendo depois que a vítima reage |
| E-mail síncrono (bloqueio, 500 no cadastro, tempo no forgot-password) | Confiabilidade / Segurança | Alta | Afeta todos os usuários quando o SMTP fica lento e deixa cadastros sem código |
| Rate limit atrás de proxy | Segurança | Alta (antes de ir para produção) | Em produção, todos dividiriam o mesmo contador |
| Trocar senha sem limite de tentativas | Segurança | Alta | Um access token roubado permite adivinhar a senha e tomar a conta |
| Refresh não atômico | Confiabilidade | Média | Um token pode ser usado duas vezes em pedidos simultâneos |
| Subtarefas alteráveis em tarefa finalizada | Regras de negócio | Média | Deixa a tarefa num estado que a regra proíbe |
| Tempo do login / 404 do compartilhar revelam e-mails | Segurança | Média | Permite descobrir quem tem conta |
| Próxima ocorrência salva antes da original | Confiabilidade | Baixa | Só dá problema se o segundo save falhar |
| Série mensal escorrega no fim do mês | Regras de negócio | Baixa | Afeta só séries que começam depois do dia 28 |
| Cadastro simultâneo responde 500 | Confiabilidade | Média | Não corrompe dados (o índice protege), mas a resposta está errada |
| Rate limit não atômico | Segurança | Média | Permite passar um pouco do limite com pedidos paralelos |
| PATCH não desliga a recorrência | Regras de negócio | Média | A usuária não tem como parar uma série |
| Próxima ocorrência no passado | Regras de negócio | Média | Cria tarefas já atrasadas |
| reset_password / verify_email com usuário apagado | Confiabilidade | Baixa (vira média se existir exclusão de conta) | Hoje não há rota para apagar usuários |
| Convidada não sai sozinha da tarefa | Regras de negócio | Baixa | Contornável pedindo à dona |
| Telefone só confere o tamanho | Regras de negócio | Baixa | Dado ruim, mas sem risco |
| Janela fixa do rate limit | Segurança | Baixa | O limite continua freando força bruta |
| Restore só da dona | Regras de negócio | Baixa | Coerente com "só a dona apaga" |
| Compartilhamentos fora da próxima ocorrência | Regras de negócio | Baixa | Decisão de produto |
| Login sem e-mail verificado | Segurança | Baixa | Decisão deliberada |
| /logout sem rate limit | Segurança | Baixa | Decisão deliberada |
| Código a limpar | Código a limpar | Baixa | Não muda comportamento |

## Resumo em 5 pontos

- A limitação de segurança mais importante: trocar ou resetar a senha não revoga os refresh tokens; a correção é um update_many marcando revogado_em em todos os tokens ativos da usuária.
- O envio de e-mail síncrono (smtplib) trava o event loop, deixa cadastro "pela metade" com 500 quando falha e pode revelar pelo tempo de resposta quais e-mails têm conta; BackgroundTasks resolve.
- O rate limit funciona, mas não é atômico (resolver com $inc), confia no IP da conexão (cuidado com proxy) e usa janela fixa.
- Nas regras de tarefas: o PATCH não desliga a recorrência (exclude_none), a próxima ocorrência pode nascer no passado e a convidada não sai sozinha; algumas outras regras (compartilhamentos não copiados, restore só da dona, login sem e-mail verificado, /logout sem limite) são decisões deliberadas.
- Há erros não tratados que viram 500 (e-mail duplicado em corrida, usuário apagado no reset/verify) e pequenos restos de código (model Login, imports sem uso, text_index sem efeito) para limpar.
