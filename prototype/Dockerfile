# Build context: the repo root (see azure.yaml). .dockerignore lets only the needed folders in.
FROM node:20-slim AS web
WORKDIR /web
COPY prototype/frontend/package.json prototype/frontend/package-lock.json ./
RUN npm ci
COPY prototype/frontend/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/prototype/backend
COPY prototype/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY data/appendix-sample-data /srv/data/appendix-sample-data
COPY prototype/sample-data /srv/prototype/sample-data
COPY prototype/backend/app ./app
COPY --from=web /web/dist /srv/prototype/frontend/dist
EXPOSE 80
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
