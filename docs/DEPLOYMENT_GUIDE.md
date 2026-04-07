# 🚀 Deployment Guide: Distributed Team Setup

This guide covers deploying the Monte Carlo Retire for teams, from simple shared servers to production-grade cloud deployments.

---

## 📋 Table of Contents

1. [Deployment Options](#deployment-options)
2. [Quick Team Setup (5 minutes)](#quick-team-setup)
3. [Docker Deployment](#docker-deployment)
4. [Production Deployment](#production-deployment)
5. [Authentication Setup](#authentication-setup)
6. [Database Configuration](#database-configuration)
7. [Network & Security](#network--security)
8. [Scaling & Performance](#scaling--performance)
9. [Monitoring & Maintenance](#monitoring--maintenance)
10. [Troubleshooting](#troubleshooting)

---

## Deployment Options

| Option | Best For | Complexity | Users |
|--------|----------|------------|-------|
| **Local Shared** | Small team, same network | ⭐ Easy | 2-5 |
| **Docker Compose** | Medium team, single server | ⭐⭐ Medium | 5-20 |
| **Docker + Cloud DB** | Distributed team | ⭐⭐⭐ Medium | 10-50 |
| **Kubernetes** | Enterprise, high availability | ⭐⭐⭐⭐ Complex | 50+ |

---

## Quick Team Setup

**Share with teammates on the same network in 5 minutes.**

### 1. Start the Server

```bash
# On the host machine
cd retire
python run.py --setup

# Start with network access (not just localhost)
python run.py --host 0.0.0.0
```

### 2. Find Your IP Address

```bash
# macOS
ipconfig getifaddr en0

# Linux
hostname -I | awk '{print $1}'

# Windows
ipconfig | findstr IPv4
```

### 3. Share with Team

```
🖥️  API:  http://YOUR_IP:8000
🎨  UI:   http://YOUR_IP:8501
📚  Docs: http://YOUR_IP:8000/docs
```

### 4. Team Members Connect

Team members simply open the UI URL in their browser. No installation needed!

---

## Docker Deployment

**Recommended for teams. Includes PostgreSQL, API, UI, and Ollama AI.**

### Prerequisites

- Docker Desktop or Docker Engine
- 4GB+ RAM available
- 10GB disk space

### 1. Clone & Configure

```bash
git clone <repo-url> retire
cd retire

# Copy environment template
cp .env.example .env
```

### 2. Configure Environment

Edit `.env` with production settings:

```bash
# REQUIRED - Generate secure key
RETIRE_AUTH_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")

# Database (Docker internal network)
RETIRE_DATABASE_URL="postgresql+asyncpg://retire:retire_secure_pw@postgres:5432/retire"

# Environment
RETIRE_ENV="production"
RETIRE_DEBUG="false"

# Authentication
RETIRE_AUTH_MODE="required"  # Require login for all users

# CORS - Add your domain/IPs
RETIRE_CORS_ORIGINS="http://localhost:8501,http://YOUR_SERVER_IP:8501,https://yourdomain.com"
```

### 3. Start Services

```bash
# Start all services
docker-compose up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f
```

### 4. Initialize AI Model (Optional)

```bash
# Pull the AI model for retirement advice
docker exec -it retirement-ollama ollama pull llama3.2:3b
```

### 5. Access Points

| Service | URL | Purpose |
|---------|-----|---------|
| UI | http://YOUR_IP:8501 | Main application |
| API | http://YOUR_IP:8000 | REST API |
| Docs | http://YOUR_IP:8000/docs | API documentation |
| Health | http://YOUR_IP:8000/health | Health check |

### Docker Commands Reference

```bash
# Start services
docker-compose up -d

# Stop services
docker-compose down

# Restart a service
docker-compose restart retire-api

# View logs
docker-compose logs -f retire-api

# Shell into container
docker exec -it retirement-api /bin/bash

# Database backup
docker exec retirement-db pg_dump -U retire retire > backup.sql

# Database restore
cat backup.sql | docker exec -i retirement-db psql -U retire retire
```

---

## Production Deployment

### Cloud Provider Options

#### AWS (Recommended)

```yaml
# docker-compose.aws.yml
version: '3.8'

services:
  retire-api:
    image: your-ecr-repo/retire-api:latest
    environment:
      - RETIRE_DATABASE_URL=${RDS_CONNECTION_STRING}
      - RETIRE_AUTH_SECRET_KEY=${SECRETS_MANAGER_KEY}
    deploy:
      replicas: 2
      resources:
        limits:
          cpus: '2'
          memory: 2G
```

**AWS Services:**
- **ECS/Fargate**: Container orchestration
- **RDS PostgreSQL**: Managed database
- **ALB**: Load balancer with SSL
- **Secrets Manager**: Secure credentials
- **CloudWatch**: Monitoring

#### Google Cloud Platform

```bash
# Deploy to Cloud Run
gcloud run deploy retire-api \
  --image gcr.io/PROJECT/retire-api \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars "RETIRE_DATABASE_URL=$DB_URL"
```

**GCP Services:**
- **Cloud Run**: Serverless containers
- **Cloud SQL**: Managed PostgreSQL
- **Cloud Load Balancing**: With SSL
- **Secret Manager**: Credentials

#### Azure

```bash
# Deploy to Azure Container Apps
az containerapp create \
  --name retire-api \
  --resource-group retirement-planner \
  --environment retirement-env \
  --image your-acr.azurecr.io/retire-api:latest \
  --target-port 8000 \
  --ingress external
```

### SSL/HTTPS Setup

#### Using Caddy (Simplest)

```bash
# Caddyfile
yourdomain.com {
    reverse_proxy localhost:8501
}

api.yourdomain.com {
    reverse_proxy localhost:8000
}
```

```bash
# Start Caddy (auto SSL with Let's Encrypt)
caddy run
```

#### Using nginx + Let's Encrypt

```nginx
# /etc/nginx/sites-available/retire
server {
    listen 80;
    server_name yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name yourdomain.com;

    ssl_certificate /etc/letsencrypt/live/yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/yourdomain.com/privkey.pem;

    # UI
    location / {
        proxy_pass http://localhost:8501;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }

    # API
    location /api {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

```bash
# Get SSL certificate
sudo certbot --nginx -d yourdomain.com
```

---

## Authentication Setup

### Authentication Modes

```bash
# .env configuration

# No auth (personal/demo use)
RETIRE_AUTH_MODE="disabled"

# Optional auth (users can register, but not required)
RETIRE_AUTH_MODE="optional"

# Required auth (all users must log in)
RETIRE_AUTH_MODE="required"
```

### User Registration

When `AUTH_MODE` is `optional` or `required`:

1. Users visit the UI
2. Click "Register" to create account
3. Email/password stored securely (bcrypt hashed)
4. JWT tokens issued for sessions

### API Key Authentication

For programmatic access:

```bash
# Create API key via API
curl -X POST http://localhost:8000/api/v1/auth/api-keys \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "My Integration", "expires_in_days": 365}'

# Response
{
  "key": "rp_abc123...",
  "name": "My Integration",
  "expires_at": "2027-02-09T00:00:00Z"
}

# Use API key
curl http://localhost:8000/api/v1/scenarios \
  -H "X-API-Key: rp_abc123..."
```

### Google OAuth (Optional)

```bash
# .env
RETIRE_GOOGLE_CLIENT_ID="your-client-id.apps.googleusercontent.com"
RETIRE_GOOGLE_CLIENT_SECRET="your-client-secret"
```

Setup in Google Cloud Console:
1. Create OAuth 2.0 credentials
2. Add authorized redirect URI: `https://yourdomain.com/api/v1/auth/callback/google`
3. Enable Google+ API

---

## Database Configuration

### Connection Pooling

```bash
# .env - Tune for your load
RETIRE_DB_POOL_SIZE=10        # Base connections
RETIRE_DB_POOL_MAX_OVERFLOW=20  # Extra under load
```

**Sizing Guide:**

| Users | Pool Size | Max Overflow |
|-------|-----------|--------------|
| 1-10 | 5 | 10 |
| 10-50 | 10 | 20 |
| 50-100 | 20 | 40 |
| 100+ | 30+ | 60+ |

### Database Backups

```bash
# Automated daily backup script
#!/bin/bash
# /etc/cron.daily/retire-backup

BACKUP_DIR="/backups/retire"
DATE=$(date +%Y%m%d)

# Docker backup
docker exec retirement-db pg_dump -U retire retire | gzip > "$BACKUP_DIR/retire_$DATE.sql.gz"

# Keep last 30 days
find $BACKUP_DIR -name "*.sql.gz" -mtime +30 -delete
```

### High Availability

For production, use managed PostgreSQL:

```bash
# AWS RDS
RETIRE_DATABASE_URL="postgresql+asyncpg://user:pass@mydb.xxxxx.us-east-1.rds.amazonaws.com:5432/retire"

# Google Cloud SQL
RETIRE_DATABASE_URL="postgresql+asyncpg://user:pass@/retire?host=/cloudsql/project:region:instance"

# Azure Database
RETIRE_DATABASE_URL="postgresql+asyncpg://user:pass@myserver.postgres.database.azure.com:5432/retire"
```

---

## Network & Security

### Firewall Rules

```bash
# UFW (Ubuntu)
sudo ufw allow 8000/tcp  # API
sudo ufw allow 8501/tcp  # UI
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### Security Checklist

- [ ] **Secret Key**: Set `RETIRE_AUTH_SECRET_KEY` (min 32 chars)
- [ ] **HTTPS**: Enable SSL/TLS for all traffic
- [ ] **CORS**: Restrict to known domains
- [ ] **Auth Mode**: Set to `required` for team use
- [ ] **Database**: Use strong passwords
- [ ] **Firewall**: Limit exposed ports
- [ ] **Updates**: Keep dependencies current
- [ ] **Backups**: Automated database backups
- [ ] **Logging**: Enable audit logging

### Environment Variables Security

```bash
# Never commit .env files!
# Use secrets management:

# Docker Secrets
echo "my-secret-key" | docker secret create retire_auth_key -

# AWS Secrets Manager
aws secretsmanager create-secret \
  --name retire/auth-key \
  --secret-string "my-secret-key"

# HashiCorp Vault
vault kv put secret/retire auth_key="my-secret-key"
```

---

## Scaling & Performance

### Horizontal Scaling

```yaml
# docker-compose.scale.yml
services:
  retire-api:
    deploy:
      replicas: 3
      resources:
        limits:
          cpus: '2'
          memory: 2G

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf
    depends_on:
      - retire-api
```

```nginx
# nginx.conf - Load balancing
upstream api_servers {
    least_conn;
    server retire-api-1:8000;
    server retire-api-2:8000;
    server retire-api-3:8000;
}
```

### Caching

```bash
# Add Redis for session/result caching
docker run -d --name redis -p 6379:6379 redis:alpine

# Configure in app (future feature)
RETIRE_REDIS_URL="redis://localhost:6379/0"
```

### Performance Tuning

```bash
# Increase worker processes
RETIRE_WORKERS=4  # CPU cores

# Increase simulation threads
RETIRE_SIM_THREADS=8

# Enable result caching
RETIRE_CACHE_RESULTS=true
RETIRE_CACHE_TTL=3600  # 1 hour
```

---

## Monitoring & Maintenance

### Health Checks

```bash
# API health check
curl http://localhost:8000/health

# Expected response
{
  "status": "healthy",
  "database": "connected",
  "version": "1.0.0"
}
```

### Docker Health Monitoring

```bash
# Check all services
docker-compose ps

# Watch resource usage
docker stats

# Check logs for errors
docker-compose logs --tail=100 | grep -i error
```

### Prometheus Metrics (Optional)

```python
# Future: Add to main.py
from prometheus_client import Counter, Histogram, generate_latest

simulation_counter = Counter('simulations_total', 'Total simulations run')
simulation_duration = Histogram('simulation_duration_seconds', 'Simulation duration')
```

### Log Aggregation

```yaml
# docker-compose with logging
services:
  retire-api:
    logging:
      driver: "json-file"
      options:
        max-size: "10m"
        max-file: "3"
```

---

## Troubleshooting

### Common Issues

#### Database Connection Failed

```bash
# Check PostgreSQL is running
docker-compose ps postgres

# Test connection
docker exec -it retirement-db psql -U retire -c "SELECT 1"

# Check logs
docker-compose logs postgres
```

#### Port Already in Use

```bash
# Find process using port
lsof -i :8000

# Kill process
kill -9 <PID>

# Or change port
python run.py --port 8001
```

#### Authentication Errors

```bash
# Check auth secret is set
echo $RETIRE_AUTH_SECRET_KEY

# Regenerate if needed
export RETIRE_AUTH_SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
```

#### Slow Simulations

```bash
# Check CPU usage
top -p $(pgrep -f uvicorn)

# Reduce simulation count for testing
# In UI: Change from 10,000 to 1,000 simulations

# Check database latency
docker exec retirement-db pg_isready -U retire
```

#### Container Won't Start

```bash
# Check logs
docker-compose logs retire-api

# Rebuild container
docker-compose build --no-cache retire-api

# Reset everything
docker-compose down -v
docker-compose up -d
```

### Getting Help

1. Check logs: `docker-compose logs -f`
2. Health endpoint: `curl localhost:8000/health`
3. API docs: `http://localhost:8000/docs`
4. GitHub Issues: Report bugs with logs attached

---

## Quick Reference

### Start/Stop Commands

```bash
# Development
python run.py              # Smart start
python run.py ui           # UI only
python run.py --db-setup   # Setup local PostgreSQL

# Docker
docker-compose up -d       # Start all
docker-compose down        # Stop all
docker-compose restart     # Restart all
docker-compose logs -f     # View logs

# Database
python run.py --db-status  # Check status
python run.py --db-only    # Start PostgreSQL only
python run.py --db-stop    # Stop PostgreSQL
```

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `RETIRE_AUTH_SECRET_KEY` | Prod | auto | JWT signing key |
| `RETIRE_DATABASE_URL` | Yes | local | PostgreSQL connection |
| `RETIRE_ENV` | No | development | Environment mode |
| `RETIRE_AUTH_MODE` | No | optional | Auth requirement |
| `RETIRE_CORS_ORIGINS` | No | localhost | Allowed origins |
| `RETIRE_HOST` | No | 127.0.0.1 | Bind address |
| `RETIRE_PORT` | No | 8000 | API port |

### Ports

| Port | Service | Protocol |
|------|---------|----------|
| 8000 | FastAPI | HTTP |
| 8501 | Streamlit | HTTP |
| 5432 | PostgreSQL | TCP |
| 11434 | Ollama | HTTP |

---

## Support

- 📖 [README](../README.md) - Quick start guide
- 🚀 [Getting Started](../GETTING_STARTED.md) - First-time setup
- 🤝 [Contributing](../CONTRIBUTING.md) - Development guide
- 🏗️ [Architecture](ARCHITECTURE.md) - System design
