"""Django settings for Statusboard."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

import certifi
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
STARTED_AT = time.monotonic()

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "django-insecure-local-dev-only-change-in-production",
)

DEBUG = os.environ.get("DEBUG", "false").lower() in {"1", "true", "yes"}

_raw_hosts = os.environ.get("ALLOWED_HOSTS", "*")
ALLOWED_HOSTS: list[str] = [h.strip() for h in _raw_hosts.split(",") if h.strip()]

_raw_csrf = os.environ.get("CSRF_TRUSTED_ORIGINS", "https://*.unkey.app")
CSRF_TRUSTED_ORIGINS: list[str] = [o.strip() for o in _raw_csrf.split(",") if o.strip()]

# Trust X-Forwarded-Proto from Unkey's reverse proxy
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = True

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "tracker.apps.TrackerConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "tracker.middleware.RequestIdMiddleware",
]

ROOT_URLCONF = "statusboard.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "statusboard.wsgi.application"

# Database configuration:
# Migrations prefer DATABASE_UNPOOLED_URL (direct Postgres on port 5432) when set,
# while runtime requests use DATABASE_URL (PgBouncer transaction pool on port 6432).
_is_migration_cmd = len(sys.argv) > 1 and sys.argv[1] in {"migrate", "makemigrations", "sqlmigrate"}
_db_url = (
    os.environ.get("DATABASE_UNPOOLED_URL") or os.environ.get("DATABASE_URL")
    if _is_migration_cmd
    else os.environ.get("DATABASE_URL")
)

if _db_url:
    _db_config: dict[str, Any] = dict(
        dj_database_url.parse(
            _db_url,
            conn_max_age=0,
            conn_health_checks=True,
        )
    )
    if _db_config.get("ENGINE") == "django.db.backends.postgresql":
        # Required for PgBouncer transaction pooling (PlanetScale Postgres port 6432)
        _db_config["DISABLE_SERVER_SIDE_CURSORS"] = True
        # PlanetScale Postgres URLs use sslmode=verify-full. Without sslrootcert,
        # libpq looks for ~/.postgresql/root.crt, which container images do not
        # ship. sslrootcert=system is also unusable here: psycopg-binary's
        # bundled OpenSSL looks for /usr/lib/psycopg-openssl/cert.pem, which
        # the image does not contain. certifi's CA bundle exists at runtime,
        # includes ISRG Root X1 and X2, and keeps certificate verification on.
        _db_options = _db_config.setdefault("OPTIONS", {})
        if isinstance(_db_options, dict) and _db_options.get("sslmode") in {
            "verify-full",
            "verify-ca",
        }:
            _sslrootcert = _db_options.get("sslrootcert")
            if not _sslrootcert or _sslrootcert == "system":
                _db_options["sslrootcert"] = certifi.where()
    DATABASES: dict[str, Any] = {"default": _db_config}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": str(BASE_DIR / "db.sqlite3"),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK: dict[str, Any] = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "tracker.pagination.StatusboardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "tracker.errors.problem_exception_handler",
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

SPECTACULAR_SETTINGS: dict[str, Any] = {
    "TITLE": "Statusboard API",
    "DESCRIPTION": (
        "Public Status & Incident Tracker JSON API. "
        "Read endpoints under /v1/ are public; write endpoints (POST, PATCH, DELETE) "
        "require an Unkey API key verified by the Unkey gateway with the status.write permission."
    ),
    "VERSION": "1.0.0",
    "OAS_VERSION": "3.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "ServiceStatusEnum": "tracker.models.ServiceStatus",
        "IncidentStatusEnum": "tracker.models.IncidentStatus",
        "IncidentImpactEnum": "tracker.models.IncidentImpact",
    },
    "SECURITY": [{"bearerAuth": []}],
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "description": (
                    "Unkey API key verified by the Unkey gateway. "
                    "The gateway forwards the verified caller in X-Unkey-Principal."
                ),
            }
        }
    },
}

LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

LOGGING: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "statusboard.logging.JsonFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": "ext://sys.stdout",
            "formatter": "json",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
    "loggers": {
        "django": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
        "tracker": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
    },
}
