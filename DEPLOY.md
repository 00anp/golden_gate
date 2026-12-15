# Deploy on a DigitalOcean Droplet

The app runs in Docker behind Caddy, which gets and renews the HTTPS
certificate automatically. The database and keys live in a Docker volume on
the Droplet's disk, and a daily backup copies them to `backups/`.

## 1. Buy the domain and create the Droplet

1. Buy a domain (e.g. Cloudflare Registrar, Porkbun or Namecheap).
2. In DigitalOcean create a **Droplet**: Ubuntu 24.04 LTS, Basic plan,
   **2 GB RAM** (large Excel files need memory), the region closest to you,
   **SSH key** authentication (not a password). Turn on **Backups**.
3. In your domain's DNS add an **A record**: `app` (or `@`) -> the Droplet's IP.
   Wait until `ping app.yourdomain.com` answers with that IP.

## 2. Prepare the server (once)

```bash
ssh root@<droplet-ip>

# Firewall: only SSH and web
ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw --force enable

# Docker
curl -fsSL https://get.docker.com | sh

# Automatic security updates
apt-get install -y unattended-upgrades
```

## 3. Install the app

```bash
git clone https://github.com/00anp/golden_gate.git /opt/razo
cd /opt/razo
echo "DOMAIN=app.yourdomain.com" > .env
mkdir -p backups && chown 10001:10001 backups
docker compose up -d --build
docker compose exec app python -m web.cli create-admin admin
```

Open `https://app.yourdomain.com`, sign in as `admin` and scan the QR code
with Google Authenticator. Then create the users on the **Users** page.

## 4. Daily backups

```bash
crontab -e
# add this line:
30 2 * * * /opt/razo/deploy/backup.sh >> /opt/razo/backups/backup.log 2>&1
```

Each backup folder holds `razo.db`, `encryption.key` and `session.key`
(14 are kept). Copy them off the server from time to time, e.g. from your PC:
`scp -r root@<droplet-ip>:/opt/razo/backups ./razo-backups`.
Keep them private: the key decrypts the file password.

**Restore:** stop the app, copy a backup's three files into the volume, start it:

```bash
docker compose stop app
docker compose cp backups/razo_YYYYMMDD_HHMMSS/. app:/data/
docker compose run --rm --no-deps -u root app sh -c 'rm -f /data/razo.db-wal /data/razo.db-shm && chown -R razo:razo /data'
docker compose start app
```

## 5. Update to a new version

```bash
cd /opt/razo && git pull && docker compose up -d --build
```

## Useful commands

| Task | Command |
| --- | --- |
| Logs | `docker compose logs -f app` |
| Restart | `docker compose restart app` |
| Reset someone's authenticator | `docker compose exec app python -m web.cli reset-2fa <user>` |
| Manual backup | `./deploy/backup.sh` |

## What protects the app

* HTTPS only (Caddy, HSTS); the app container is not exposed to the internet.
* Login with password (Argon2) + Google Authenticator code; 5 failed attempts
  lock the account for 15 minutes; sessions end after 8 hours.
* Session cookie: HttpOnly, Secure, SameSite=Strict.
* File password and authenticator keys encrypted in the database.
* Uploaded Excel files are deleted after download or after 1 hour.
* The container runs as a non-root user.
