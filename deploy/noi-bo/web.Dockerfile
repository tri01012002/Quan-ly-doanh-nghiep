FROM caddy:2-alpine
COPY deploy/noi-bo/Caddyfile /etc/caddy/Caddyfile
COPY web/dist /srv/web
