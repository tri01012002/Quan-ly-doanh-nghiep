FROM caddy:2-alpine
COPY deploy/pi/Caddyfile /etc/caddy/Caddyfile
COPY web/dist /srv/web
