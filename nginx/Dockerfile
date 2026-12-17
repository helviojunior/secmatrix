# Stage 1: Build frontend
FROM node:20-alpine AS builder

WORKDIR /app

ARG REACT_APP_BACKEND_URL=""
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL

# Manifest + lockfile first (reproducible builds, issue #9). --frozen-lockfile
# installs exactly what yarn.lock pins and fails if package.json drifts from it,
# so no dependency versions are resolved at build time (supply-chain safety).
COPY frontend/package.json frontend/yarn.lock ./
RUN yarn install --frozen-lockfile

COPY frontend/ .
RUN yarn build

# Stage 2: Nginx with headers-more module
FROM debian:bookworm-slim

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        nginx-extras \
        openssl \
        # gosu: dropar root -> 'app' no entrypoint, após ajustar a posse do
        # volume de TLS bind-montado. libcap2-bin: setcap no binário do nginx.
        gosu \
        libcap2-bin && \
    rm -rf /var/lib/apt/lists/*

# Remove default config
RUN rm -f /etc/nginx/sites-enabled/default

COPY nginx/nginx.conf /etc/nginx/nginx.conf
COPY nginx/docker-entrypoint.sh /docker-entrypoint.sh
COPY --from=builder /app/build /usr/share/nginx/html

# Menor privilégio (issue #7): usuário 'app' (uid/gid 1000, iguais aos do
# backend para posse consistente nos volumes compartilhados). O nginx roda todo
# como não-root — inclusive o master. Como ele precisa escutar as portas
# privilegiadas 80/443, damos ao binário a capability cap_net_bind_service em
# vez de rodar como root. Os diretórios de runtime (pid, logs, temp, includes,
# html) ganham dono 'app'; o diretório de TLS é bind-montado e tem a posse
# ajustada em runtime pelo entrypoint.
RUN groupadd -r -g 1000 app \
    && useradd -r -u 1000 -g app -m -d /home/app -s /usr/sbin/nologin app \
    && setcap 'cap_net_bind_service=+ep' /usr/sbin/nginx \
    && mkdir -p /etc/nginx/includes /etc/nginx/tls /var/lib/nginx /var/log/nginx /run \
    && chmod +x /docker-entrypoint.sh \
    && chown -R app:app /etc/nginx/includes /etc/nginx/tls /var/lib/nginx \
        /var/log/nginx /usr/share/nginx/html /run

EXPOSE 80 443

ENTRYPOINT ["/docker-entrypoint.sh"]
