# Deploying Kinsenas

Not deployed yet. Picking and paying for a server is Vince's call (budget: under PHP 500 a month).
Everything below was tested locally with `KINSENAS_DOMAIN=localhost`.

## What runs

```
internet --443--> caddy --8000--> app (FastAPI + the built web app) --5432--> db (Postgres 18)
```

- **Caddy** is the only thing open to the internet. It gets and renews the HTTPS certificate on its own, adds security headers (HSTS, CSP, no framing), and forwards requests to the app.
- **app** runs migrations on start, then serves the API and the web app on one origin.
- **db** keeps its data in a Docker volume. It has no open port.

## What the server needs

- A small Linux VPS (1 GB of RAM is plenty for this load) with Docker installed.
- A domain or subdomain with an A record pointing at the server's IP.
- Ports 80 and 443 open. Port 80 is only used to prove the domain for the certificate and to redirect to HTTPS.

## First deploy

```sh
git clone https://github.com/Vinzy0/kinsenas.git /srv/kinsenas
cd /srv/kinsenas
cp .env.example .env
# Edit .env: a long random POSTGRES_PASSWORD and KINSENAS_JWT_SECRET, and your KINSENAS_DOMAIN.
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # run twice, one per secret
docker compose -f compose.yaml -f compose.prod.yaml up -d --build
curl https://YOUR_DOMAIN/api/v1/healthz                          # {"status":"ok"}
```

## Updating

```sh
cd /srv/kinsenas && git pull
docker compose -f compose.yaml -f compose.prod.yaml up -d --build   # migrations run on start
```

## Backups

`deploy/backup.sh` writes a compressed `pg_dump` to `backups/` and keeps 14 days. Add it to cron:

```sh
crontab -e
15 3 * * * cd /srv/kinsenas && ./deploy/backup.sh >> backups/backup.log 2>&1
```

A backup on the same disk dies with the disk, so also copy `backups/` somewhere else (for example `rclone` to cloud storage you already have).

**Restore** (tested: every table and the audit trigger come back):

```sh
gunzip -c backups/kinsenas-YYYY-MM-DD.sql.gz | \
  docker compose -f compose.yaml -f compose.prod.yaml exec -T db psql -U kinsenas -d kinsenas
```

## Known limits

- One app process. The login rate limiter lives in memory, so running several app processes would need a shared store (Redis) first.
- The web app loads its fonts from Google Fonts. The CSP allows exactly those two hosts.
