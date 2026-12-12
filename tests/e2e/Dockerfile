# Selenium + geckodriver only. The browser comes from the host's /nix (Zen) mounted read-only,
# so nothing browser-related is installed on the host and the image stays small.
FROM python:3.12-slim-bookworm
ARG GECKODRIVER=v0.37.1
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates openssl fonts-dejavu-core fonts-noto-cjk \
 && curl -fsSL "https://github.com/mozilla/geckodriver/releases/download/${GECKODRIVER}/geckodriver-${GECKODRIVER}-linux64.tar.gz" | tar -xz -C /usr/local/bin \
 && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir selenium==4.51.0
# self-signed cert for tests/e2e/engines_mock.py (the browser runs with acceptInsecureCerts)
RUN mkdir -p /etc/burbuja-e2e && openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj /CN=burbuja-e2e \
    -addext subjectAltName=DNS:translate-pa.googleapis.com,DNS:translate.googleapis.com,DNS:translate.google.com,DNS:edge.microsoft.com,DNS:api-free.deepl.com,DNS:api.deepl.com \
    -keyout /etc/burbuja-e2e/key.pem -out /etc/burbuja-e2e/cert.pem 2>/dev/null
WORKDIR /app
