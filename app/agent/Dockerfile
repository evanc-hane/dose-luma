FROM python:3.11-slim

WORKDIR /app/backend

# Pin uv, then reuse the backend project with the voice-agent extra.
RUN pip install --no-cache-dir uv==0.11.33
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --extra agent

COPY backend/config.py backend/safety.py backend/risk_model.py backend/risk_model.json ./
COPY agent/voice_agent.py /app/agent/voice_agent.py

# Root config.json is mounted at runtime (see docker-compose)
ENV MODEL_CONFIG_PATH=/config/config.json
ENV PYTHONPATH=/app/backend

CMD ["/app/backend/.venv/bin/python", "/app/agent/voice_agent.py", "start"]
