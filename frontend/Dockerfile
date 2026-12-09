# Production image: build the Vite app, serve static files with nginx.
#   docker build -t coding-mentor-frontend \
#     --build-arg VITE_API_URL=https://api.example.com \
#     --build-arg VITE_CLERK_PUBLISHABLE_KEY=pk_live_... ./frontend
# VITE_* values are compiled into the JS bundle — only put public values here.

FROM node:22-alpine AS build
WORKDIR /app
# puppeteer is only used by the local PDF scripts; skip its ~170MB Chromium.
ENV PUPPETEER_SKIP_DOWNLOAD=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL
ARG VITE_CLERK_PUBLISHABLE_KEY
ENV VITE_API_URL=$VITE_API_URL \
    VITE_CLERK_PUBLISHABLE_KEY=$VITE_CLERK_PUBLISHABLE_KEY
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO- http://127.0.0.1/ >/dev/null || exit 1
