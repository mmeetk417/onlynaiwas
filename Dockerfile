FROM python:3.11-slim-bookworm
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends git fonts-noto-cjk ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
COPY app/*.py app/
ENV PYTHONDONTWRITEBYTECODE=1 NAI_CONFIG=/run/onlysecrets NAI_ROOT=/srv TMPDIR=/srv/data/tmp
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]
