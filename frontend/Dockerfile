# Montra frontend: build the static app with Node, then serve it with Nginx.

# --- Build stage ---------------------------------------------------------------------
FROM node:24-slim AS build

WORKDIR /app

# Install dependencies first, so this layer is reused while package files are unchanged
COPY package.json package-lock.json ./
RUN npm ci

# Copy the source and build the production bundle into /app/dist
COPY . .
RUN npm run build

# --- Runtime stage -------------------------------------------------------------------
# Runs as a non-root user and listens on 8080
FROM nginxinc/nginx-unprivileged:stable-alpine

# Replace the default site with Montra's configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Only the built files go into the final image: no Node, no source, no node_modules
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 8080

# Check whether Nginx is serving the app
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
