# The massage website (Next.js). Its forms and prices come from the CRM: DANAMA_BACKEND_URL.
FROM node:22-alpine AS build
WORKDIR /site
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . ./
ARG SITE_PUBLIC=""
RUN npm run typecheck && SITE_PUBLIC=$SITE_PUBLIC npm run build

FROM node:22-alpine
WORKDIR /site
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
COPY --chown=node:node --from=build /site/.next/standalone ./
COPY --from=build /site/.next/static ./.next/static
COPY --from=build /site/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
