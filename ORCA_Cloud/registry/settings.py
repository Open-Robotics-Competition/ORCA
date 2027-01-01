"""Loopback development settings only."""
import os
from pathlib import Path
from secrets import token_urlsafe
from tempfile import gettempdir

SECRET_KEY = os.environ.setdefault("ORCA_SECRET_KEY", token_urlsafe(48))
DEBUG = True
DEV_MODE = os.environ.get("ORCA_DEV") == "1"
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"] + os.environ.get("ORCA_HOSTS", "").split()
ROOT_URLCONF = "registry.urls"
INSTALLED_APPS = ["django.contrib.contenttypes", "django.contrib.auth",
                  "django.contrib.sessions", "django.contrib.messages",
                  "registry", "django.contrib.staticfiles"]
STATIC_URL = "/static/"
LOGIN_URL = "login"
SESSION_COOKIE_NAME = "orca_dev_session" if DEV_MODE else "orca_cloud_session"
CSRF_COOKIE_NAME = "orca_dev_csrf" if DEV_MODE else "orca_cloud_csrf"
LOGIN_REDIRECT_URL = "workspace"
LOGOUT_REDIRECT_URL = "home"
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "registry.context.site_assets",
    ]},
}]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in ("UserAttributeSimilarityValidator", "MinimumLengthValidator",
                 "CommonPasswordValidator", "NumericPasswordValidator")
]
AUTH_USER_MODEL = "registry.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": Path(os.environ.get("ORCA_CLOUD_DATA", Path(__file__).resolve().parents[1])) / ("dev.sqlite3" if DEV_MODE else "registry.sqlite3"),
    "OPTIONS": {"transaction_mode": "IMMEDIATE"},
    # Concurrent venue requests need independent connections like the real server.
    "TEST": {"NAME": str(Path(gettempdir()) / f"orca-test-{token_urlsafe(12)}.sqlite3")},
}}
USE_TZ = True
TIME_ZONE = "UTC"
