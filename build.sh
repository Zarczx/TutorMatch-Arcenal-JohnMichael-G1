#!/usr/bin/env bash
# Render build command: install packages, collect static files, migrate the hosted database, load demo data.
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py seed_demo

# Create or update the staff account from DJANGO_SUPERUSER_USERNAME, DJANGO_SUPERUSER_EMAIL and
# DJANGO_SUPERUSER_PASSWORD (Render's free plan has no shell). If the username already exists, that account
# becomes staff and its password is set from the env var. Does nothing when the vars are missing.
python manage.py ensure_staff
