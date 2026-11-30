FROM node:22-alpine AS web
WORKDIR /web
COPY pwa/package*.json ./
RUN npm ci
COPY pwa/ ./
ENV VITE_BACKEND_URL=""
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=web /web/dist pwa/dist
EXPOSE 3000
CMD ["python", "-m", "uvicorn", "backend.demo:app", "--host", "0.0.0.0", "--port", "3000"]
