# Ajanın komutlarını çalıştırdığı izole ortam. Repo /work'e bağlanır.
FROM python:3.12-slim
RUN pip install --no-cache-dir pytest ruff
ENV PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
WORKDIR /work
