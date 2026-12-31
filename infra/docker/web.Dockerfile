# syntax=docker/dockerfile:1
FROM node:20-alpine AS base

ENV PNPM_HOME=/pnpm \
    PATH=/pnpm:$PATH \
    NEXT_TELEMETRY_DISABLED=1

RUN corepack enable

WORKDIR /repo

COPY package.json pnpm-workspace.yaml ./
COPY apps/web/package.json ./apps/web/package.json
COPY packages/shared/package.json ./packages/shared/package.json

RUN pnpm install --no-frozen-lockfile

COPY apps/web ./apps/web

WORKDIR /repo/apps/web
EXPOSE 3000

FROM base AS dev
CMD ["pnpm", "dev"]

FROM base AS prod
RUN pnpm build
CMD ["pnpm", "start"]
