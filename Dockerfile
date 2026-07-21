FROM node:22-alpine AS web
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG NEXT_PUBLIC_API_URL=""
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DUEAHEAD_STATIC_DIR=/app/static
WORKDIR /app
COPY backend/pyproject.toml ./backend/
COPY backend/src ./backend/src
RUN pip install --no-cache-dir ./backend
COPY --from=web /app/frontend/out ./static
EXPOSE 8000
CMD ["sh", "-c", "uvicorn dueahead.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
