FROM python:3.13-slim 

WORKDIR /crud

# instala as dependências dentro da imagem
RUN pip install --no-cache-dir fastapi uvicorn pyodmongo python-dotenv
RUN groupadd dev && useradd --gid dev luana

COPY main.py . 
COPY api/ ./api/ 
# copia a pasta api que já está ao lado do main.py para dentro do container

USER luana

EXPOSE 8000
# inicia o Uvicorn quando o container roda
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]