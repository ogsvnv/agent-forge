"""Django settings for the Agent Forge prototype."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    """Read a boolean environment variable."""
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable."""
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


def env_positive_int(name: str, default: int) -> int:
    """Read a positive integer environment variable."""
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError as error:
        raise ImproperlyConfigured(f"{name} must be a positive integer.") from error
    if value < 1:
        raise ImproperlyConfigured(f"{name} must be a positive integer.")
    return value


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-prototype-key-not-for-production")
DEBUG = env_bool("DJANGO_DEBUG")
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "channels",
    "accounts.apps.AccountsConfig",
    "health.apps.HealthConfig",
    "agents.apps.AgentsConfig",
    "workflows.apps.WorkflowsConfig",
    "projects.apps.ProjectsConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.AuditMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"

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

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "agent_forge"),
        "USER": os.getenv("POSTGRES_USER", "agent_forge"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", "agent_forge"),
        "HOST": os.getenv("DATABASE_HOST", "localhost"),
        "PORT": os.getenv("DATABASE_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "OPTIONS": {"connect_timeout": 5},
    }
}

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
CHANNEL_REDIS_URL = os.getenv("CHANNEL_REDIS_URL", "redis://localhost:6379/2")
DSH_WORKER_API_TOKEN = os.getenv("DSH_WORKER_API_TOKEN", "")
AGENT_CHAT_API_BASE_URL = os.getenv("AGENT_CHAT_API_BASE_URL", "http://127.0.0.1:18000")
DSH_WORKER_HEARTBEAT_INTERVAL_SECONDS = int(
    os.getenv("DSH_WORKER_HEARTBEAT_INTERVAL_SECONDS", "20")
)
DSH_SLOT = env_positive_int("DSH_SLOT", 1)
DSH_WORKSPACE_RETENTION_DAYS = env_positive_int("DSH_WORKSPACE_RETENTION_DAYS", 7)
DSH_CANCELLED_WORKSPACE_RETENTION_DAYS = env_positive_int(
    "DSH_CANCELLED_WORKSPACE_RETENTION_DAYS", 1
)

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [CHANNEL_REDIS_URL]},
    }
}

CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_ROUTES = {
    "dsh_worker.tasks.cleanup_workspaces": {"queue": "dsh"},
}
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
CELERY_BEAT_SCHEDULE = {
    "prototype-heartbeat": {
        "task": "health.tasks.heartbeat",
        "schedule": 60.0,
    },
    "project-workflow-dispatcher": {
        "task": "workflows.tasks.dispatch_project_workflows",
        "schedule": 30.0,
    },
    "dsh-workspace-cleanup": {
        "task": "dsh_worker.tasks.cleanup_workspaces",
        "schedule": 86400.0,
    },
}

LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT")
# The private DSH Worker API and the agent chat API are only reachable
# over loopback (published 127.0.0.1:18000) from the host-network
# dsh-worker; nginx returns 404 for /api/internal/. They must not be
# redirected to HTTPS, or their plain-HTTP requests fail: nothing
# terminates TLS on 127.0.0.1:18000. Browser traffic arrives via nginx
# with X-Forwarded-Proto: https, so it is unaffected. Bearer token
# authentication still applies.
SECURE_REDIRECT_EXEMPT = [r"^api/internal/", r"^api/v1/"]
SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES")
CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES")
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
}
