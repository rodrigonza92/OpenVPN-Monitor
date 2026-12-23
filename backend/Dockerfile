FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a

ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
# UID/GID for the unprivileged runtime user. Set these to the owner of the
# bind-mounted host paths (data/, logs/, geo_cache.json) so the container can
# write to them.
ARG APP_UID=1000
ARG APP_GID=1000

ENV HTTP_PROXY=${HTTP_PROXY}
ENV HTTPS_PROXY=${HTTPS_PROXY}
ENV NO_PROXY=${NO_PROXY}

# Debug útil para verificar proxy dentro del build
RUN echo "HTTP_PROXY=$HTTP_PROXY" && echo "HTTPS_PROXY=$HTTPS_PROXY"

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    telnet \
    curl \
    openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Set timezone
ENV TZ=America/Argentina/Buenos_Aires

RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Copy the hash-locked requirements first for better caching (MO-04)
COPY requirements.lock .

# Install Python dependencies with mandatory hashes
RUN pip install --no-cache-dir --require-hashes -r requirements.lock

# Copy application code
COPY . .

# Copy entrypoint script
COPY docker-entrypoint.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# Create necessary directories
RUN mkdir -p /app/logs /app/data

# Create unprivileged runtime user and give it ownership of its home and
# writable directories, then drop root.
RUN groupadd -g ${APP_GID} app \
    && useradd -m -u ${APP_UID} -g app -d /home/app -s /bin/bash app \
    && mkdir -p /home/app/.ssh \
    && chown -R app:app /home/app /app/logs /app/data

ENV HOME=/home/app
USER app

# Expose port
EXPOSE 8001

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV API_HOST=0.0.0.0
ENV API_PORT=8001
# Generated (trust-on-first-use) or pre-seeded known_hosts lives in the
# writeable /app/data volume, not in root-owned /app.
ENV SSH_KNOWN_HOSTS_PATH=/app/data/ssh_known_hosts

# Run application with entrypoint
ENTRYPOINT ["docker-entrypoint.sh"]
