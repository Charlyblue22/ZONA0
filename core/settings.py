"""
Django settings for Zona Cero (core project).

Credenciales y parámetros sensibles cargados estrictamente desde variables de entorno (.env).
No existen claves secretas ni contraseñas por defecto en el código fuente.
"""

import importlib.util
import os
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from django.core.exceptions import ImproperlyConfigured

try:
    from dotenv import load_dotenv
except ImportError as exc:
    raise ImproperlyConfigured(
        "python-dotenv es obligatorio para cargar el archivo .env. "
        "Instala las dependencias con: pip install -r requirements.txt"
    ) from exc

BASE_DIR = Path(__file__).resolve().parent.parent

# Carga .env desde la raíz del proyecto (override=True para reflejar cambios tras auto-reload)
load_dotenv(BASE_DIR / ".env", override=True)


def require_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(
            f"La variable de entorno obligatoria '{name}' no está configurada. "
            "Revisa tu archivo .env (usa .env.example como plantilla)."
        )
    return value


def get_bool_env(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on", "si"}


SECRET_KEY = require_env("DJANGO_SECRET_KEY")
DEBUG = get_bool_env("DJANGO_DEBUG", default=False)

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if h.strip()
]

CSRF_TRUSTED_ORIGINS = [
    o.strip()
    for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if o.strip()
]

# Detección automática del dominio asignado por Render (*.onrender.com)
RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if RENDER_EXTERNAL_HOSTNAME:
    if RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)
    render_origin = f"https://{RENDER_EXTERNAL_HOSTNAME}"
    if render_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(render_origin)

# Parámetros de seguridad de sesión y login
ADMIN_SESSION_TIMEOUT_SECONDS = int(
    os.environ.get("ADMIN_SESSION_TIMEOUT_SECONDS", "3600")
)
LOGIN_MAX_ATTEMPTS = int(os.environ.get("LOGIN_MAX_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.environ.get("LOGIN_LOCKOUT_SECONDS", "900"))

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "torneo.apps.TorneoConfig",
    "ranking_elo.apps.RankingEloConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    *(
        ["whitenoise.middleware.WhiteNoiseMiddleware"]
        if importlib.util.find_spec("whitenoise") is not None
        else []
    ),
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.AdminSessionTimeoutMiddleware",
    "core.middleware.SafeApiExceptionMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "core.urls"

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
                "core.context_processors.zona_cero_context",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"

# ==============================================================================
# Doble Base de Datos: `default` (torneos) y `ranking_elo`
# ==============================================================================
DB_ENGINE = require_env("DB_ENGINE").lower()


def _parse_postgres_url(url: str) -> dict:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    options = {}
    if "sslmode" in query and query["sslmode"]:
        options["sslmode"] = query["sslmode"][0]
    cfg = {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote((parsed.path or "").lstrip("/")),
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "127.0.0.1",
        "PORT": str(parsed.port or 5432),
        "CONN_MAX_AGE": 600,
    }
    if options:
        cfg["OPTIONS"] = options
    return cfg


def _build_db_config(prefix: str) -> dict:
    if DB_ENGINE == "sqlite":
        db_name = require_env(f"{prefix}_NAME")
        db_path = Path(db_name)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path
        return {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": db_path,
        }
    if DB_ENGINE == "mysql":
        return {
            "ENGINE": "django.db.backends.mysql",
            "NAME": require_env(f"{prefix}_NAME"),
            "USER": require_env(f"{prefix}_USER"),
            "PASSWORD": require_env(f"{prefix}_PASSWORD"),
            "HOST": require_env(f"{prefix}_HOST"),
            "PORT": os.environ.get(f"{prefix}_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    if DB_ENGINE in {"postgres", "postgresql"}:
        db_url = (
            os.environ.get(f"{prefix}_URL", "").strip()
            or os.environ.get("DATABASE_URL", "").strip()
        )
        if db_url:
            return _parse_postgres_url(db_url)
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": require_env(f"{prefix}_NAME"),
            "USER": require_env(f"{prefix}_USER"),
            "PASSWORD": require_env(f"{prefix}_PASSWORD"),
            "HOST": require_env(f"{prefix}_HOST"),
            "PORT": os.environ.get(f"{prefix}_PORT", "5432"),
            "CONN_MAX_AGE": 600,
        }
    raise ImproperlyConfigured(
        f"DB_ENGINE inválido: '{DB_ENGINE}'. Valores soportados: 'sqlite', 'mysql' o 'postgres'."
    )


DATABASES = {
    "default": _build_db_config("DB_TORNEOS"),
    "ranking_elo": _build_db_config("DB_ELO"),
}

DATABASE_ROUTERS = ["core.db_routers.ZonaCeroDatabaseRouter"]

# Caché local para rate-limiting de login y soporte de presencia
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "zona-cero-cache",
    }
}

# Validación de contraseñas
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# Internacionalización (Chile / Español)
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# Archivos estáticos
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

if importlib.util.find_spec("whitenoise") is not None:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
        },
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Seguridad de cookies y cabeceras HTTP
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/publico/"

# Email
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}
