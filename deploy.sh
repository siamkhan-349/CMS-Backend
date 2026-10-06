#!/usr/bin/env bash
# CMS Backend deploy script — runs ON the VPS (same VPS as the frontend).
# The GitHub workflow SSHes in and executes this file from the backend
# checkout directory (/var/www/cmsapi.artsoftech.com).
#
# One-time VPS setup (adjust paths to yours):
#   git clone <CMS-Backend repo URL> /var/www/cmsapi.artsoftech.com
#   cp .env.example .env   # then fill in DJANGO_SECRET_KEY, DB_*, etc.
#   python3 -m venv /var/www/cmsapi.artsoftech.com/.venv
#   sudo systemctl enable --now cms-backend   # see cms-backend.service example below
#
# Then every push to main just runs: ./deploy.sh
set -euo pipefail
cd "$(dirname "$0")"

# Use the project venv when present, otherwise system python.
if [ -f ".venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

git pull origin main
pip install -r requirements.txt

python manage.py migrate --noinput
python manage.py collectstatic --noinput

# Restart the app server. Rename to match your unit file, or replace with:
#   sudo systemctl restart gunicorn
#   docker compose up -d --build
if systemctl list-unit-files 2>/dev/null | grep -q '^cms-backend\.service'; then
  sudo systemctl restart cms-backend
else
  echo "NOTE: no cms-backend.service unit found — restart gunicorn manually."
fi

echo "Backend deploy done."
