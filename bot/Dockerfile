FROM node:22-alpine
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm ci --omit=dev || npm install --omit=dev
COPY index.mjs commands.mjs ./
USER node
CMD ["node", "index.mjs"]
