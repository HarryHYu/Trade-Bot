#!/usr/bin/env bash
# One-time server setup on a fresh Ubuntu VPS. Run as root: bash deploy/install.sh
set -euo pipefail
apt-get update && apt-get install -y docker.io docker-compose-v2 git sqlite3
cd "$(dirname "$0")/.."
[ -f .env ] || { cp .env.example .env; echo "Fill in .env, then re-run."; exit 1; }
mkdir -p data
docker compose -f deploy/docker-compose.yml up -d --build
# Nightly DB backup, kept 14 days. Point this at off-site storage later.
( crontab -l 2>/dev/null || true; echo "15 3 * * * sqlite3 $(pwd)/data/tradebot.db \".backup $(pwd)/data/backup-\$(date +\\%a).db\"" ) | sort -u | crontab -
# Knowledge and config are tuned from Claude Code review sessions and arrive by git pull; the server no longer commits them.
( crontab -l 2>/dev/null | grep -v "Nightly knowledge snapshot" || true ) | crontab -
# Auto-update every 10 minutes: pull new research (inbox/) and code; rebuild only when code changed.
cat > deploy/auto_update.sh <<'UPD'
#!/usr/bin/env bash
cd "$(dirname "$0")/.." || exit 1
exec 9>data/update.lock; flock -n 9 || exit 0                    # the last build is still running
# A pull that fails is told to the owner by the bot itself (health.py compares its files with the repository).
git -c user.name=tradebot -c user.email=bot@localhost pull -q --rebase --autostash origin main || echo "$(date -u) pull failed"
after=$(git rev-parse HEAD)
built=$(cat data/built_commit 2>/dev/null || echo none)          # what is running, so that a build that failed is tried again
[ "$built" = "$after" ] && exit 0
if [ "$built" = none ] || ! git diff --quiet "$built" "$after" -- src pyproject.toml uv.lock deploy/Dockerfile deploy/docker-compose.yml; then
  docker compose -f deploy/docker-compose.yml up -d --build || { echo "$(date -u) build failed"; exit 1; }
  docker image prune -f > /dev/null
fi
echo "$after" > data/built_commit
UPD
chmod +x deploy/auto_update.sh
( crontab -l 2>/dev/null || true; echo "*/10 * * * * $(pwd)/deploy/auto_update.sh >> $(pwd)/data/auto_update.log 2>&1" ) | sort -u | crontab -
echo "Running. Logs: docker compose -f deploy/docker-compose.yml logs -f"
