import smtplib
from email.message import EmailMessage
from app.core.config import settings 

# Envia um e-mail de texto simples por SMTP. Em desenvolvimento o servidor é o Mailpit.
# que captura as mensagens sem entregá-las, então dá para testar o cadastro e o reset de senha sem e-mail real.
# Obs: o smtplib é síncrono (não tem await), então enquanto o e-mail é enviado a API fica parada esperando.
# em produção é comum mandar e-mails em segundo plano.
def enviar_email(para: str, assunto: str, corpo: str):
    # O EmailMessage monta a mensagem no formato certo.
    mensagem = EmailMessage()
    mensagem["From"] = settings.EMAIL_FROM
    mensagem["To"] = para
    mensagem["Subject"] = assunto 
    mensagem.set_content(corpo)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as servidor:
        servidor.send_message(mensagem)
    # O with abre a conexão e a fecha sozinho no final, mesmo se der erro no meio.