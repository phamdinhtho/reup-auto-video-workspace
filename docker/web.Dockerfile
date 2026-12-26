FROM node:22-trixie-slim AS dung
WORKDIR /web
COPY autoreup-web/package.json autoreup-web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY autoreup-web/index.html autoreup-web/vite.config.ts autoreup-web/tsconfig*.json ./
COPY autoreup-web/public public
COPY autoreup-web/src src
ARG AUTOREUP_API
ENV AUTOREUP_API=$AUTOREUP_API AUTOREUP_READONLY=0
RUN npm run build

FROM nginx:1.29-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=dung /web/dist /usr/share/nginx/html
