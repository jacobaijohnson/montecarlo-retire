# 🚀 Deployment Guide

This guide covers deploying Monte Carlo Retire for personal use, home labs, and distributed teams. The application is designed to be deployed exclusively via Docker.

---

## 📋 Table of Contents

1. [Deployment Options](#deployment-options)
2. [Option A: Single Container (LSIO Style)](#option-a-single-container-lsio-style)
3. [Option B: Multi-Container Stack](#option-b-multi-container-stack)
4. [Reverse Proxy & SSL](#reverse-proxy--ssl)
5. [Authentication Setup](#authentication-setup)
6. [Database Backups](#database-backups)
7. [Troubleshooting](#troubleshooting)

---

## Deployment Options

| Option | Best For | Database | Complexity |
|--------|----------|----------|------------|
| **Single Container (LSIO)** | Home labs, Unraid, NAS, personal use | SQLite (internal) | ⭐ Easy |
| **Multi-Container Stack** | Teams, high concurrency, cloud VPS | PostgreSQL | ⭐⭐ Medium |

---

## Option A: Single Container (LSIO Style)

**Recommended for 90% of users.** This approach packages the Next.js frontend, FastAPI backend, and SQLite database into a single Alpine Linux container managed by `s6-overlay`.

### 1. Setup

```bash
git clone <repo-url> montecarlo-retire
cd montecarlo-retire

# Copy the LSIO environment template
cp .env.lsio.example .env
```

### 2. Configure Environment

Edit `.env` to set your secure secrets:

```bash
# REQUIRED: Generate a secure 32-character secret
# Run: openssl rand -hex 32
RETIRE_AUTH_SECRET_KEY="your-secure-random-string-here"

# The URL where you will access the app
BETTER_AUTH_URL="http://localhost:3000"
```

### 3. Start the Container

```bash
docker-compose -f docker-compose.lsio.yml up -d
```

### 4. Data Persistence

The `docker-compose.lsio.yml` file maps the `/config` directory inside the container to a local `./config` folder. This directory contains:
- `retire.db` (Your SQLite database)
- Application logs

**To backup your data, simply copy the `./config` folder.**

---

## Option B: Multi-Container Stack

**Recommended for teams or high-concurrency environments.** This approach splits the frontend, backend, and database into separate containers and uses PostgreSQL for better concurrent write performance.

### 1. Setup

```bash
git clone <repo-url> montecarlo-retire
cd montecarlo-retire

# Copy the standard environment template
cp .env.example .env
```

### 2. Configure Environment

Edit `.env` with your production settings:

```bash
# REQUIRED: Generate a secure 32-character secret
RETIRE_AUTH_SECRET_KEY="your-secure-random-string-here"

# Database credentials
POSTGRES_USER="retire"
POSTGRES_PASSWORD="your-secure-db-password"
POSTGRES_DB="retire"

# The URL where you will access the app
BETTER_AUTH_URL="http://localhost:3000"
```

### 3. Start the Stack

```bash
docker-compose up -d
```

This will start:
- `frontend` (Next.js on port 3000)
- `backend` (FastAPI on port 8000)
- `db` (PostgreSQL 16)
- `pgbouncer` (Connection pooling)

---

## Reverse Proxy & SSL

Monte Carlo Retire does not handle SSL/HTTPS natively. You should place it behind a reverse proxy like Caddy, Nginx, or Traefik.

### Using Caddy (Simplest)

If you have Caddy installed on your host:

```caddyfile
# Caddyfile
retire.yourdomain.com {
    reverse_proxy localhost:3000
}

api.retire.yourdomain.com {
    reverse_proxy localhost:8000
}
```

### Using Nginx Proxy Manager

If using Nginx Proxy Manager (NPM):
1. Create a new Proxy Host for `retire.yourdomain.com`
2. Point it to your Docker host IP and port `3000`
3. Enable "Block Common Exploits" and "Websockets Support"
4. Request a new SSL certificate via Let's Encrypt

*Note: You must update `BETTER_AUTH_URL` in your `.env` file to match your public domain (e.g., `https://retire.yourdomain.com`) for authentication to work correctly behind a proxy.*

---

## Authentication Setup

Monte Carlo Retire uses Better Auth for secure authentication.

### First User (Admin)

1. Navigate to your deployed application.
2. Click **Register** and create an account.
3. **The first account created automatically receives the `admin` role.**

### Inviting Other Users

By default, registration is open. To restrict registration:
1. Log in as the admin.
2. Go to **Settings > Access Control**.
3. Change Registration Mode to **Invite Only**.
4. Go to **Settings > Invites** to generate single-use invite codes for your team/family members.

---

## Database Backups

### For Single Container (SQLite)

Simply backup the mapped `/config` directory. You can do this via a cron job:

```bash
#!/bin/bash
# Backup script for LSIO deployment
tar -czf /backups/retire_backup_$(date +%F).tar.gz /path/to/montecarlo-retire/config
```

### For Multi-Container (PostgreSQL)

Use `pg_dump` against the database container:

```bash
#!/bin/bash
# Backup script for PostgreSQL deployment
docker exec montecarlo-retire-db pg_dump -U retire retire | gzip > /backups/retire_db_$(date +%F).sql.gz
```

---

## Troubleshooting

### "Invalid Origin" or Authentication Errors
If you are accessing the app via a domain name but getting authentication errors, ensure that `BETTER_AUTH_URL` in your `.env` file exactly matches the URL in your browser (including `https://`).

### Forgot Password
Because Monte Carlo Retire does not require an SMTP server, password reset links are logged to the container console.
1. Click "Forgot Password" on the login screen and enter your email.
2. Check the container logs:
   - Single container: `docker logs montecarlo-retire-app`
   - Multi-container: `docker logs montecarlo-retire-backend`
3. Find the reset URL in the logs, copy it, and paste it into your browser.

### Container Unhealthy
Both deployment options include Docker `HEALTHCHECK` instructions. If a container shows as `unhealthy`:
1. Check the logs: `docker logs <container-name>`
2. Ensure your `.env` file has all required variables.
3. For the multi-container stack, ensure the database container started successfully before the backend container.
