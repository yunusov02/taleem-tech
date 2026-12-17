# For development, see compose.yaml: the code itself is mounted from the disk.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Not root: new migrations in the mounted folder must belong to you.
RUN useradd --uid 1000 --create-home tizm
USER tizm
