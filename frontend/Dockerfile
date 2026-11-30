FROM node:22-slim

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

# Source code is bind-mounted in dev mode; do not COPY it here.

EXPOSE 5173

CMD ["npx", "vite", "--host", "0.0.0.0", "--port", "5173"]
