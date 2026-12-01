# Runs the CAP app locally in a container. This is NOT a deployment to SAP BTP.
FROM node:22-slim
WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev
COPY db ./db
COPY srv ./srv
COPY app ./app
# SQLite in memory + mocked users from package.json: fine for learning, not for production.
ENV NODE_ENV=development
EXPOSE 4004
CMD ["npx", "cds-serve"]
