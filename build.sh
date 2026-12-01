#!/usr/bin/env bash
# Script de build automatique pour déploiement (ex: Render.com)
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate
python manage.py init_demo
