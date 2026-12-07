# syntax=docker/dockerfile:1.7
# TradeEagle examiner workbench (Next.js standalone).
# Build from the REPOSITORY ROOT (npm workspaces):
#   docker build -f apps/web-bank/Dockerfile --build-arg NEXT_PUBLIC_API_URL=https://api.example.com -t tradeeagle/web-bank .
ARG NODE_IMAGE=node:24-alpine

# ---- deps: install workspace dependencies from manifests only (cache-friendly)
FROM ${NODE_IMAGE} AS deps
WORKDIR /repo
RUN apk add --no-cache libc6-compat
COPY package.json package-lock.json* ./
COPY apps/web-bank/package.json apps/web-bank/
COPY apps/web-portal/package.json apps/web-portal/
COPY packages/ts-ui/package.json packages/ts-ui/
COPY packages/ts-api-client/package.json packages/ts-api-client/
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi \
 && mkdir -p apps/web-bank/node_modules packages/ts-ui/node_modules packages/ts-api-client/node_modules

# ---- builder
FROM ${NODE_IMAGE} AS builder
WORKDIR /repo
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_AUTH_MODE=dev
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} \
    NEXT_PUBLIC_AUTH_MODE=${NEXT_PUBLIC_AUTH_MODE} \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /repo/node_modules ./node_modules
COPY --from=deps /repo/apps/web-bank/node_modules ./apps/web-bank/node_modules
COPY --from=deps /repo/packages/ts-ui/node_modules ./packages/ts-ui/node_modules
COPY --from=deps /repo/packages/ts-api-client/node_modules ./packages/ts-api-client/node_modules
COPY package.json ./
COPY packages/ts-ui ./packages/ts-ui
COPY packages/ts-api-client ./packages/ts-api-client
COPY apps/web-bank ./apps/web-bank
RUN npm run build --workspace apps/web-bank

# ---- runner: minimal standalone server
FROM ${NODE_IMAGE} AS runner
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
RUN addgroup -S -g 1001 nodejs && adduser -S -u 1001 -G nodejs nextjs
COPY --from=builder --chown=nextjs:nodejs /repo/apps/web-bank/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /repo/apps/web-bank/.next/static ./apps/web-bank/.next/static
COPY --from=builder --chown=nextjs:nodejs /repo/apps/web-bank/public ./apps/web-bank/public
USER nextjs
EXPOSE 3000
CMD ["node", "apps/web-bank/server.js"]
