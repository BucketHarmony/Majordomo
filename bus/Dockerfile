FROM python:3.10-slim

WORKDIR /app

# Install git for artifact store
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN git config --global user.name "Majordomo Bus" && git config --global user.email "bus@majordomo.local"

# Copy source and config
COPY pyproject.toml .
COPY src/ src/
COPY static/ static/

# Install package
RUN pip install --no-cache-dir .

# Data directory for SQLite
RUN mkdir -p /app/data
ENV DB_PATH=/app/data/majordomo_bus.db

EXPOSE 8300

CMD ["python", "-m", "majordomo_bus"]
