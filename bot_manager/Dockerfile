FROM python:3.11
WORKDIR /app

ENV PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

CMD ["uvicorn", "main:app","--host", "0.0.0.0","--port", "9001","--no-access-log"]

