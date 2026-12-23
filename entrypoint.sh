#!/bin/bash

# Exit if any command fails
set -e

# Run migrations
python manage.py migrate

python manage.py collectstatic --noinput
python manage.py BaseCAuthSetup
exec gunicorn dotsales.wsgi:application --bind 0.0.0.0:8000 --timeout 320
