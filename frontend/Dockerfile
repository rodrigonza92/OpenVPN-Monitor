# Build stage
FROM node:26-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS builder

ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG VITE_ALERT_HOURS
ARG VITE_WARNING_HOURS
ARG VITE_API_URL
ARG VITE_WS_URL

ENV HTTP_PROXY=${HTTP_PROXY}
ENV HTTPS_PROXY=${HTTPS_PROXY}
ENV NO_PROXY=${NO_PROXY}
ENV VITE_ALERT_HOURS=${VITE_ALERT_HOURS}
ENV VITE_WARNING_HOURS=${VITE_WARNING_HOURS}
ENV VITE_API_URL=${VITE_API_URL}
ENV VITE_WS_URL=${VITE_WS_URL}

# Debug útil para verificar proxy dentro del build
RUN echo "HTTP_PROXY=$HTTP_PROXY" && echo "HTTPS_PROXY=$HTTPS_PROXY"

WORKDIR /app

# Copy package files
COPY package*.json ./

# Install dependencies (ensure devDependencies are installed)
ENV NODE_ENV=development
RUN npm ci

# Copy source code
COPY . .

# Build the application
RUN npm run build

# Production stage
FROM nginx:alpine@sha256:25a0ee122bb000ec1286aa01f6dd34c8e01fb1a2c730e723398c513093cdc2c8

# Install curl for health checks
RUN apk add --no-cache curl

# Set timezone
ENV TZ=America/Argentina/Buenos_Aires

RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Copy built assets from builder
COPY --from=builder /app/dist /usr/share/nginx/html

# Copy nginx configuration
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Run nginx as the unprivileged nginx user: move the pid file to /tmp and
# give the user ownership of the cache/temp directories.
RUN sed -i 's#^pid .*#pid /tmp/nginx.pid;#' /etc/nginx/nginx.conf \
    && chown -R nginx:nginx /var/cache/nginx /etc/nginx/conf.d \
    && touch /tmp/nginx.pid && chown nginx:nginx /tmp/nginx.pid

USER nginx

# Expose port
EXPOSE 5173

# Start nginx
CMD ["nginx", "-g", "daemon off;"]
