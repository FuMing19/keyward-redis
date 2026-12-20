# The client that runs the experiments. It also gets a copy of the Redis server program,
# which the crash test (E6b) starts, kills and restarts inside this container.
FROM redis:8.12.2@sha256:f0f308ce3b9a22a57e11df9e8d7fdfc48daf4351c3ca3d2c017a2fb0e9df071a AS redis

FROM python:3.13.18-slim-trixie
COPY --from=redis /usr/local/bin/redis-server /usr/local/bin/redis-server
RUN redis-server --version || (apt-get update && apt-get install -y --no-install-recommends libssl3t64 libstdc++6 && redis-server --version)
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --root-user-action ignore -r requirements.txt
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/matplotlib \
    OPENBLAS_NUM_THREADS=4 DATA_DIR=/data REDIS_HOST=redis REDIS_PORT=6379
ENTRYPOINT ["python", "-m", "experiments.run_all"]
CMD ["help"]
