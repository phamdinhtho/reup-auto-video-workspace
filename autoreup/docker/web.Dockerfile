FROM node:22-trixie-slim AS dung
WORKDIR /web
COPY --from=web package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
# Chép từng thứ cần, không chép .env của máy
COPY --from=web index.html vite.config.ts tsconfig.json tsconfig.app.json tsconfig.node.json ./
COPY --from=web public public
COPY --from=web src src
ARG AUTOREUP_API
ENV AUTOREUP_API=$AUTOREUP_API AUTOREUP_READONLY=0
RUN npm run build

FROM nginx:1.29-alpine
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=dung /web/dist /usr/share/nginx/html
