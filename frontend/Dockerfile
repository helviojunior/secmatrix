FROM node:20-alpine

WORKDIR /app

# Build arguments (para variáveis React)
ARG REACT_APP_BACKEND_URL=http://localhost:8000

# Definir como variável de ambiente para o build e runtime
ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL

# Copiar manifest + lockfile (reproducible builds, issue #9)
COPY package.json yarn.lock ./

# Instalar exatamente o que está no lockfile; falha se package.json divergir
# do yarn.lock (nenhuma resolução de versões em tempo de build).
RUN yarn install --frozen-lockfile

# Copiar o resto do código
COPY . .

EXPOSE 3000

CMD ["yarn", "start"]
