# SKILL: Docker + Docker Compose
## APLICA CUANDO
Generando Dockerfile, docker-compose.yml

## PATRÓN - Python Dockerfile (multi-stage)
```dockerfile
FROM python:3.12-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt --break-system-packages

FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY . .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

## PATRÓN - docker-compose.yml
```yaml
version: '3.9'
services:
  backend:
    build: ./backend
    ports: ["8000:8000"]
    env_file: .env
    depends_on: [db]
    restart: unless-stopped
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${DB_NAME:-app}
      POSTGRES_USER: ${DB_USER:-postgres}
      POSTGRES_PASSWORD: ${DB_PASSWORD}
    volumes: [pgdata:/var/lib/postgresql/data]
    restart: unless-stopped
  frontend:
    build: ./frontend
    ports: ["3000:3000"]
    env_file: .env
    restart: unless-stopped
volumes:
  pgdata:
```

## NUNCA HACER
- Usar :latest como tag de imagen
- Incluir .env en la imagen Docker (usar env_file o secrets)
- Exponer puertos de base de datos al exterior en producción
