FROM python:3.11-slim

WORKDIR /app

# Instalar dependências do sistema
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmagic1 \
    curl \
    jq \
    # gosu: dropar privilégio de root para o usuário 'app' no entrypoint, depois
    # de ajustar a posse do volume bind-montado (ver entrypoint.sh).
    gosu \
    build-essential \
    python3-dev \
    # WeasyPrint dependencies
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libpangoft2-1.0-0 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    libcairo2 \
    libglib2.0-0 \
    libgobject-2.0-0 \
    libharfbuzz0b \
    fonts-liberation \
    # poppler-utils (pdftoppm) rasterizes WeasyPrint-rendered HTML fragments
    # into PNGs for the PPTX generic_image slides (rich methodology rendering)
    poppler-utils \
    # LibreOffice for PPTX thumbnail generation
    libreoffice-impress \
    libreoffice-draw \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir wheel uWSGI && \
    pip install --no-cache-dir -r requirements.txt

COPY . .

# Usuário sem privilégios (issue #7 — menor privilégio). uid/gid 1000 fixos e
# iguais aos do nginx, para que os arquivos gravados nos volumes compartilhados
# (ex.: backups, lidos pelo nginx) tenham dono consistente entre os containers.
# HOME gravável é obrigatório para o LibreOffice (cria ~/.config ao gerar PPTX).
RUN groupadd -r -g 1000 app \
    && useradd -r -u 1000 -g app -m -d /home/app -s /usr/sbin/nologin app \
    && mkdir -p /app/staticfiles /app/data /home/app \
    && chown -R app:app /app /home/app
ENV HOME=/home/app

# Tornar entrypoint executável
RUN chmod +x entrypoint.sh

# Versão embutida na imagem (o workflow de release passa --build-arg APP_VERSION
# com o conteúdo do arquivo VERSION). matrix.settings lê APP_VERSION do ambiente,
# então a imagem reporta sua própria versão sem depender do arquivo VERSION
# montado — é o que permite rodar produção só com docker-compose.yml + .env.
# Fica aqui, no fim, para não invalidar o cache das camadas pesadas acima.
ARG APP_VERSION=
ENV APP_VERSION=${APP_VERSION}

EXPOSE 8001

ENTRYPOINT ["./entrypoint.sh"]

CMD ["uwsgi", "--buffer-size=32768", "--http", "0.0.0.0:8001", "--http-buffer-size=32768", "--enable-threads", "--module", "matrix.wsgi", "--env", "DJANGO_SETTINGS_MODULE=matrix.settings", "--reload-mercy=1", "--worker-reload-mercy=1", "--req-logger", "file:/dev/null", "--touch-reload", "./matrix/settings.py"]
