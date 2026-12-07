FROM python:3.13-slim 

WORKDIR /crud

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app

RUN groupadd dev && useradd --gid dev luana

USER luana

EXPOSE 8000
# inicia o Uvicorn quando o container roda
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]