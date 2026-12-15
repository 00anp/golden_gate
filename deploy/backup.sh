#!/usr/bin/env bash
# Daily backup of the database and keys into ./backups (keeps 14).
# Install with:  crontab -e   ->   30 2 * * * /opt/razo/deploy/backup.sh >> /opt/razo/backups/backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T app python -m web.cli backup /backups --keep 14
