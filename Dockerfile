FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ .
RUN npm run build

FROM python:3.12-alpine
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN apk upgrade --no-cache && apk add --no-cache tzdata espeak-ng \
    && pip install --no-cache-dir --only-binary=:all: -r requirements.txt \
    && adduser -S -D studio
COPY config config
COPY study study
COPY manage.py .
COPY --from=ui /ui/dist frontend/dist
RUN SECRET_KEY=collect-static-only python manage.py collectstatic --noinput
USER studio
EXPOSE 8000
CMD ["sh", "-ec", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --threads 4 --timeout 90 --no-control-socket"]
