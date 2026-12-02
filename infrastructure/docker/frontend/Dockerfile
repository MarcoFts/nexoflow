# Etapa base para dependencias reproducibles de Node.js
FROM node:22-alpine AS base

WORKDIR /app

COPY frontend/dashboard/package.json frontend/dashboard/package-lock.json ./
RUN npm ci

# Etapa de desarrollo con recarga automática (HMR) y usuario no privilegiado
FROM base AS dev

COPY frontend/dashboard /app
RUN chown -R node:node /app

USER node
EXPOSE 5173

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5173"]

# Etapa de compilación estática para producción
FROM base AS build

ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY frontend/dashboard /app
RUN npm run build

# Etapa final de producción con Nginx no privilegiado
FROM nginxinc/nginx-unprivileged:1.27-alpine AS prod

COPY infrastructure/docker/frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080
CMD ["nginx", "-g", "daemon off;"]
