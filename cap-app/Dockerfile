# LOCAL DEVELOPMENT IMAGE ONLY. It runs with mocked users and in-memory SQLite (NODE_ENV=development),
# so it must never be exposed to a network you do not control. The production path is the MTA / BTP deployment:
# in production the app refuses to start with mocked auth or SQLite (srv/lib/guard.js).
FROM node:22-slim
WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci --omit=dev; else npm install --omit=dev; fi
COPY db ./db
COPY srv ./srv
COPY app ./app
COPY test/data ./test/data
ENV NODE_ENV=development
USER node
EXPOSE 4004
HEALTHCHECK --interval=30s --timeout=3s CMD node -e "fetch('http://localhost:4004/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["npx", "cds-serve"]
