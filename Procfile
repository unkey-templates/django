web: python manage.py collectstatic --noinput && gunicorn statusboard.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --threads 4 --access-logfile - --error-logfile -
