# Getting Started with Monte Carlo Retire

Monte Carlo Retire is designed to be deployed via Docker. This guide covers the recommended deployment methods for self-hosting.

## Prerequisites

- **Docker** (v24.0+)
- **Docker Compose** (v2.20+)
- A Linux host (Ubuntu, Debian, Alpine, Unraid, TrueNAS, etc.)

## Deployment Options

### Option 1: Single Container (LSIO Style) - Recommended

This is the easiest way to deploy the application. It packages the Next.js frontend, FastAPI backend, and SQLite database into a single container.

1. Clone the repository or download the `docker-compose.lsio.yml` file.
2. Create your environment file:
   ```bash
   cp .env.lsio.example .env
   ```
3. Edit `.env` to set your `RETIRE_AUTH_SECRET_KEY` (must be a secure random string).
4. Start the container:
   ```bash
   docker-compose -f docker-compose.lsio.yml up -d
   ```
5. Access the application at `http://localhost:3000`.

### Option 2: Multi-Container Stack (PostgreSQL)

For higher concurrency or team environments, use the multi-container stack which includes PostgreSQL and PgBouncer.

1. Clone the repository.
2. Create your environment file:
   ```bash
   cp .env.example .env
   ```
3. Edit `.env` to set your secrets and database passwords.
4. Start the stack:
   ```bash
   docker-compose up -d
   ```
5. Access the application at `http://localhost:3000`.

## First Login & Admin Setup

1. Open the application in your browser.
2. Click **Register** to create the first account.
3. The first account created automatically receives the `admin` role.
4. Go to **Settings > Invites** to generate invite codes for additional users.
5. (Optional) Go to **Settings > AI Advisor** to configure your Ollama endpoint.

## Updating

To update to the latest version:

```bash
# Pull the latest changes
git pull

# Rebuild and restart the containers
docker-compose -f docker-compose.lsio.yml up -d --build
```

## Troubleshooting

**I forgot my password and can't log in.**
Because Monte Carlo Retire does not require an SMTP server, password reset links are logged to the container console.
1. Click "Forgot Password" on the login screen and enter your email.
2. Check the container logs: `docker logs montecarlo-retire-app`
3. Find the reset URL in the logs, copy it, and paste it into your browser.

**The container keeps restarting.**
Check the logs for the specific service that is failing:
```bash
docker logs montecarlo-retire-app
```
Ensure your `.env` file has all required variables, especially `RETIRE_AUTH_SECRET_KEY`.
