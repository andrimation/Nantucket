FROM python:3.11
WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install -r requirements.txt

# Kopiujemy *tylko* folder app i alembic oraz alembic.ini
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

CMD ["uvicorn", "app.main:app","--host", "0.0.0.0","--port", "8000","--no-access-log"]