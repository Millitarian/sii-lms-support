FROM node:24-alpine AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit --ignore-scripts
COPY frontend/ ./
RUN npm run lint && npm run format && npm run build
RUN for package in @fontsource-variable/manrope lucide-react react react-dom scheduler; do \
      cat "node_modules/$package/LICENSE" >> dist/licenses.txt && echo >> dist/licenses.txt || exit 1; \
    done

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.txt backend/
RUN python -m pip install --no-cache-dir -r backend/requirements.txt
RUN mkdir /state && chown 10001:10001 /state
COPY backend/*.py backend/
COPY prompts/lab3.txt prompts/
COPY database/002_mvp.sql database/
COPY data/guide.json data/
COPY docs/quality/golden-dataset/support.json docs/quality/golden-dataset/
COPY --from=ui /ui/dist frontend/dist/
USER 10001
EXPOSE 8080
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
