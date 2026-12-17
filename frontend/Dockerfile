# For development, see compose.yaml: `src` and `public` are mounted from the disk.
FROM node:24-alpine

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .

# Vite keeps its cache in node_modules.
RUN chown node:node /app /app/node_modules
USER node

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--strictPort"]
