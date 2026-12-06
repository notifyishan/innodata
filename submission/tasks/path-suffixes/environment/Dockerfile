FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN apt-get update -qq && apt-get install -y --no-install-recommends git less ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
RUN git init -q && git remote add origin https://github.com/pallets/click.git \
    && git fetch --depth=1 origin cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 && git checkout --detach -q FETCH_HEAD \
    && python -m pip install --no-cache-dir -e . pytest==9.2.0
