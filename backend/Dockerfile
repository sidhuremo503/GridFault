# Multi-stage Dockerfile: compiles C++20 pybind11 engine (`gridfault_cpp`) and serves FastAPI
FROM python:3.12-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake libgtest-dev && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt pybind11

COPY engine_cpp ./engine_cpp
RUN PYBIND_DIR=$(python -m pybind11 --cmakedir) && \
    cmake -S engine_cpp -B engine_cpp/build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$PYBIND_DIR" && \
    cmake --build engine_cpp/build -j && \
    ctest --test-dir engine_cpp/build --output-on-failure

FROM python:3.12-slim
WORKDIR /app

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /build/engine_cpp/build/*.so /app/

COPY backend/app ./app
ENV PYTHONPATH=/app
ENV SQLITE_PATH=/data/gridfault.db

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
