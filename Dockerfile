FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/staticfiles /app/media

EXPOSE 8000

CMD ["sh", "-c", "set -e; python manage.py migrate --noinput; python manage.py collectstatic --noinput; exec gunicorn mini_crm.wsgi:application --bind 0.0.0.0:8000 --workers 2"]
