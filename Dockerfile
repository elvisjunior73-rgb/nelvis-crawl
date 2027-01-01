FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/navigateurs
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
 && playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --create-home nelvis && install -d -o nelvis -g nelvis /data
COPY app/ .
USER nelvis
ENV NCRAWL_HOTE=0.0.0.0 NCRAWL_PORT=8280 NCRAWL_DATA=/data
VOLUME /data
EXPOSE 8280
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8280/sante', timeout=4)"]
CMD ["python", "server.py"]
