#!/usr/bin/env bash
# Render build command: install packages, collect static files, migrate the hosted database, load demo data.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_demo

# Optional: create the first staff account from DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL and
# DJANGO_SUPERUSER_PASSWORD (Render's free plan has no shell). Does nothing if the account already exists.
if [ -n "$DJANGO_SUPERUSER_USERNAME" ]; then
  python manage.py createsuperuser --no-input || echo "Staff account already exists; skipped."
fi
