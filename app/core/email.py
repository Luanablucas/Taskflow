import smtplib
from email.message import EmailMessage
from app.core.config import settings 

def enviar_email(para: str, assunto: str, corpo: str):
    mensagem = EmailMessage()
    mensagem["From"] = settings.EMAIL_FROM
    mensagem["To"] = para
    mensagem["Subject"] = assunto 
    mensagem.set_content(corpo)

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as servidor:
        servidor.send_message(mensagem)
    #O with abre a conexão e a fecha sozinho no final, mesmo se der erro no meio. É como abrir um arquivo com with open(...).