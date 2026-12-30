FROM node:24-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit --ignore-scripts
COPY frontend/ ./
RUN npm run lint && npm run format && npm run build
RUN for package in @fontsource-variable/manrope lucide-react react react-dom scheduler; do \
      cat "node_modules/$package/LICENSE" >> dist/licenses.txt && echo >> dist/licenses.txt || exit 1; \
    done

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS weights
COPY scripts/weights.py /fetch.py
RUN python /fetch.py /model.gguf

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS cpu
RUN apt-get update && apt-get install -y --no-install-recommends build-essential cmake ninja-build
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_OPENMP=ON -DGGML_AVX2=OFF -DGGML_FMA=OFF -DGGML_AVX=OFF -DGGML_F16C=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_TOOLS=OFF" CMAKE_BUILD_PARALLEL_LEVEL=3
COPY backend/portable.txt /tmp/portable.txt
RUN python -m pip wheel --no-deps --wheel-dir /wheels -r /tmp/portable.txt

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 postgresql-17 && rm -rf /var/lib/apt/lists/* /var/lib/postgresql/17/main
COPY --from=cpu /wheels/ /tmp/wheels/
COPY backend/runtime.lock backend/requirements.txt backend/
RUN python -m pip install --no-cache-dir -c backend/runtime.lock typing_extensions==4.16.0 /tmp/wheels/*.whl && python -c 'import llama_cpp'
RUN python -m pip install --no-cache-dir -c backend/runtime.lock -r backend/requirements.txt && python -m pip check
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin supportapp && mkdir /state && chown 10001:10001 /state
COPY backend/*.py backend/
COPY backend/routers/*.py backend/routers/
COPY ml/models/*.py ml/models/
COPY ml/tools/*.py ml/tools/
COPY ml/prompts_v2/*.txt ml/prompts_v2/
COPY backend/limits/*.py backend/limits/
COPY backend/guards/*.py backend/guards/
COPY database/003_limits.sql database/
COPY ml/tracing/*.py ml/tracing/
COPY --from=weights /model.gguf /app/model.gguf
COPY database/schema.sql database/
COPY prompts/lab3.txt prompts/
COPY database/002_mvp.sql database/
COPY data/guide.json data/
COPY docs/quality/golden-dataset/support.json docs/quality/golden-dataset/
COPY --from=ui /ui/dist frontend/dist/
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_WAIT_POLICY=PASSIVE
USER 10001
EXPOSE 8080
CMD ["python", "-m", "backend.entrypoint"]
