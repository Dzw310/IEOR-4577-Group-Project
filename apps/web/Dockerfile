# syntax=docker/dockerfile:1
FROM node:22-alpine@sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a AS build
WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN npm run build
FROM nginxinc/nginx-unprivileged:1.28-alpine@sha256:7377697a821c131a924a7105fafbe7414db4e9fcc77a6f08f776f33f141ec3f8
COPY infra/nginx/default.conf /etc/nginx/conf.d/default.conf
COPY infra/nginx/render-upstreams.awk /opt/riskdesk/render-upstreams.awk
COPY --chmod=755 infra/nginx/start-nginx.sh /opt/riskdesk/start-nginx.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
ENTRYPOINT ["/opt/riskdesk/start-nginx.sh"]
