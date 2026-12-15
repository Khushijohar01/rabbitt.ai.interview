FROM node:24.22.3-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
RUN npm run build

FROM nginxinc/nginx-unprivileged:stable-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03
USER root
RUN rm /etc/nginx/conf.d/default.conf && chown 101:101 /etc/nginx/conf.d && mkdir -m 0755 -p /etc/nginx/templates
COPY --chmod=0444 nginx.conf /etc/nginx/templates/default.conf.template
USER 101
COPY --from=build /app/dist /usr/share/nginx/html
