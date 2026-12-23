# The e2e image plus Pillow and the fonts of the store pictures: system-ui is Roboto here, as on ChromeOS and Android.
FROM burbuja-e2e
RUN apt-get update && apt-get install -y --no-install-recommends fonts-roboto-unhinted fonts-noto-core && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pillow==12.0.0
# Brave brings its own fontconfig from /nix, which reads this file only when it is named.
COPY fonts.conf /etc/fonts/store.conf
ENV FONTCONFIG_FILE=/etc/fonts/store.conf
