# Build paths inside the project like this: os.path.join(BASE_DIR, ...)
import ast
import json
import locale
import os
import socket

import boto3
from botocore.exceptions import ClientError
from django.core.exceptions import ImproperlyConfigured
from django.utils.crypto import get_random_string
from django.utils.translation import gettext_lazy as _

from webcdi.utils import get_linux_ec2_private_ip, is_true

DEBUG = is_true(os.environ.get("DEBUG", False))
TEMPLATE_DEBUG = False


def _parse_env_list(value):
    """Parse a bracketed list env var.

    Accepts either a quoted Python literal ('["a", "b"]') or the unquoted
    shorthand used in EB configs ('[a,b]'), in which case quotes are added
    and whitespace stripped before evaluation.
    """
    if '"' not in value:
        value = (
            value.replace("[", '["')
            .replace("]", '"]')
            .replace(",", '","')
            .replace(" ", "")
        )
    return ast.literal_eval(value)


def _csrf_trusted_origins(trusted_origins, primary_host):
    """Origins allowed to post forms, besides the request's own host.

    https://webcdi.org./ (trailing dot) is the same site, but the load balancer
    drops the dot from the host while browsers keep it in Origin, so without
    this every form posted from that address is refused (#824).
    """
    origins = _parse_env_list(trusted_origins) if trusted_origins else []
    if primary_host:
        origins = origins + [f"https://{primary_host}."]
    return origins


def _parse_env_admins(value):
    """Parse the ADMINS env var: a list of (name, email) tuples.

    Accepts a quoted Python literal or the unquoted shorthand
    ('[(Name,email@example.com)]'); the shorthand strips all whitespace,
    including inside names.
    """
    if '"' not in value:
        value = (
            value.replace("(", '("')
            .replace(")", '")')
            .replace(",", '","')
            .replace(" ", "")
        )
    return ast.literal_eval(value)


def get_secret(secret_name, region_name="us-west-2"):
    # Create a Secrets Manager client
    session = boto3.session.Session()
    client = session.client(service_name="secretsmanager", region_name=region_name)

    try:
        get_secret_value_response = client.get_secret_value(SecretId=secret_name)
    except ClientError as e:
        # For a list of exceptions thrown, see
        # https://docs.aws.amazon.com/secretsmanager/latest/apireference/API_GetSecretValue.html
        raise e

    # Decrypts secret using the associated KMS key.
    secret = get_secret_value_response["SecretString"]

    return json.loads(secret)


HOST_NAME = socket.gethostname()
HOST_IP = socket.gethostbyname(HOST_NAME)

# AWS creds
AWS_INSTANCE = is_true(os.environ.get("AWS_INSTANCE", True))

if AWS_INSTANCE:
    secret = get_secret("webcdi/webcdi-IAM")
    AWS_ACCESS_KEY_ID = secret["AWS_ACCESS_KEY_ID"]
    AWS_SECRET_ACCESS_KEY = secret["AWS_SECRET_ACCESS_KEY"]
    AWS_STORAGE_BUCKET_NAME = os.environ["AWS_STORAGE_BUCKET_NAME"]
    DEFAULT_FILE_STORAGE = "storages.backends.s3boto3.S3Boto3Storage"

ALLOWED_HOSTS = _parse_env_list(os.environ["ALLOWED_HOSTS"])
if AWS_INSTANCE:
    ALLOWED_HOSTS += [
        "ec2-52-88-52-34.us-west-2.compute.amazonaws.com",
        HOST_IP,
        HOST_NAME,
    ]


IPS_TO_ADD = [socket.gethostname()]

NEW_IPS = set()

for IP in IPS_TO_ADD:
    for i in range(0, 100):
        NEW_IPS.add(socket.gethostbyname(IP))

for IP in list(NEW_IPS):
    ALLOWED_HOSTS.append(IP)

ADMINS = _parse_env_admins(os.environ["ADMINS"])

DJANGO_SERVER_TYPE = os.environ.get("DJANGO_SERVER_TYPE", "DEV")  # DEV or PROD

RDS_ENGINE = os.environ.get("RDS_ENGINE", "django.db.backends.postgresql")
if RDS_ENGINE == "webcdi_postgresql_engine":
    RDS_PASSWORD = get_secret(
        f"{os.environ.get('DJANGO_SERVER_TYPE','dev').lower()}/webcdi/RDS_PASSWORD"
    )["password"]
else:
    RDS_PASSWORD = os.environ["RDS_PASSWORD"]
DATABASES = {
    "default": {
        "ENGINE": RDS_ENGINE,
        "NAME": os.environ["RDS_DB_NAME"],
        "USER": os.environ["RDS_USERNAME"],
        "PASSWORD": RDS_PASSWORD,
        "HOST": os.environ["RDS_HOSTNAME"],  # or /cloudsql/<connection name>
        "PORT": os.environ["RDS_PORT"],
        "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", 0)),
        "CONN_HEALTH_CHECKS": True,
    }
}

SITE_ID = int(os.environ.get("SITE_ID", 3))  # 4 for MPI, 2 for DEV, 3 for local

# captcha settings - no longer used
RECAPTCHA_PUBLIC_KEY = os.environ.get("RECAPTCHA_PUBLIC_KEY", "<RECAPTCHA_PUBLIC_KEY>")
RECAPTCHA_PRIVATE_KEY = os.environ.get(
    "RECAPTCHA_PRIVATE_KEY", "<RECAPTCHA_PRIVATE_KEY>"
)
# Home page links
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "webcdi-contact@stanford.edu")
MORE_INFO_ADDRESS = os.environ.get("MORE_INFO_ADDRESS", "http://mb-cdi.stanford.edu/")

# Google Analytics measurement ID (empty string disables the snippet)
GOOGLE_ANALYTICS_ID = os.environ.get("GOOGLE_ANALYTICS_ID", "328947117")

# Gift-card redemption links shown to compensated participants
AMAZON_GIFT_CARD_URLS = {
    "English": {
        "redeem_url": "http://www.amazon.com/redeem",
        "legal_url": "http://www.amazon.com/gc-legal",
    },
    "Spanish": {
        "redeem_url": "http://www.amazon.com/gc/redeem/?language=es_US",
        "legal_url": "http://www.amazon.com/gc-legal/?language=es_US",
    },
    "French Quebec": {
        "redeem_url": "http://www.amazon.ca/gc/redeem/?language=fr_CA",
        "legal_url": "http://www.amazon.ca/gc-legal/?language=fr_CA",
    },
}

# EMAIL settings
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django_ses.SESBackend")
if EMAIL_BACKEND == "django_ses.SESBackend":
    AWS_SES_REGION_NAME = os.environ.get("AWS_SES_REGION_NAME", "us-west-2")
    AWS_SES_REGION_ENDPOINT = os.environ.get(
        "AWS_SES_REGION_ENDPOINT", "email.us-west-2.amazonaws.com"
    )
    AWS_SES_CONFIGURATION_SET = os.environ.get(
        "AWS_SES_CONFIGURATION_SET", "WebCDI_EMails"
    )
EMAIL_PORT = os.environ.get("EMAIL_PORT", 25)

# Postmark via django-anymail (GCP build, #680):
#   EMAIL_BACKEND=anymail.backends.postmark.EmailBackend + POSTMARK_SERVER_TOKEN
# Mail goes out from DEFAULT_FROM_EMAIL (noreply@webcdi.org); replies reach
# REPLY_TO_EMAIL.
ANYMAIL = {
    # strip: secrets pasted into Secret Manager often carry a trailing newline,
    # which is invalid in an HTTP header
    "POSTMARK_SERVER_TOKEN": os.environ.get("POSTMARK_SERVER_TOKEN", "").strip(),
    "SEND_DEFAULTS": {
        "reply_to": [os.environ.get("REPLY_TO_EMAIL", "webcdi-contact@stanford.edu")]
    },
}

DEFAULT_FROM_EMAIL_NAME = os.environ["DEFAULT_FROM_EMAIL_NAME"]
DEFAULT_FROM_EMAIL_ADDRESS = os.environ["DEFAULT_FROM_EMAIL_ADDRESS"]
DEFAULT_FROM_EMAIL = f"{DEFAULT_FROM_EMAIL_NAME} <{DEFAULT_FROM_EMAIL_ADDRESS}>"
DEFAULT_RECIPIENT_EMAIL = EMAIL_HOST_USER = os.environ["DEFAULT_RECIPIENT_EMAIL"]

SERVER_EMAIL = os.environ.get("SERVER_EMAIL", DEFAULT_FROM_EMAIL_NAME)
BROOKES_EMAIL = os.environ["BROOKES_EMAIL"]

PRIMARY_HOST = os.environ.get("PRIMARY_HOST", None)


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/1.8/howto/deployment/checklist/


def generate_secret_key(fname):
    chars = "abcdefghijklmnopqrstuvwxyz0123456789!@#$%^&*(-_=+)"
    f = open(fname, "w")
    f.write("SECRET_KEY = '%s'\n" % get_random_string(50, chars))


# SECURITY WARNING: keep the secret key used in production secret!
# Prefer the environment (set SECRET_KEY on the EB environment / in .env);
# the generated-file fallback keeps existing deployments working but means
# each fresh instance mints its own key (invalidating sessions), so
# production should always set the env var.
SECRET_KEY = os.environ.get("SECRET_KEY", "").strip() or None
if not SECRET_KEY and not (DEBUG or AWS_INSTANCE):
    raise ImproperlyConfigured("SECRET_KEY must be set outside DEBUG")
if not SECRET_KEY:
    try:
        from .secret_key import *  # noqa
    except ImportError:
        SETTINGS_DIR = os.path.abspath(os.path.dirname(__file__))
        generate_secret_key(os.path.join(SETTINGS_DIR, "secret_key.py"))
        from .secret_key import *  # noqa

DATA_UPLOAD_MAX_NUMBER_FIELDS = 10240

MANAGERS = ADMINS

# Application definition
INSTALLED_APPS = (
    "researcher_UI",
    "modeltranslation",
    # before django.contrib.admin, so the site's own registration/ templates
    # (password reset and change) win over the admin's
    "webcdi",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "cdi_forms",
    "api",
    "crispy_forms",
    "bootstrap4",
    "bootstrap3",
    "django_tables2",
    "form_utils",
    "django.contrib.sites",
    "health_check",
    "localflavor",
    "django_countries",
    "brookes",
    "rangefilter",
)

MIDDLEWARE = [
    "webcdi.middleware.PrimaryHostRedirectMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "webcdi.middleware.AdminLocaleMiddleware",
    "webcdi.middleware.TestSiteMiddleware",
]

# Public test site (staging with synthetic data): banner on every page, no indexing
TEST_SITE = is_true(os.environ.get("TEST_SITE", False))
# Instrument families marked "test_site_only" (under review) are loaded on the
# test site and in development, never on production (webcdi/instrument_data.py)
INCLUDE_TEST_SITE_ONLY_INSTRUMENTS = TEST_SITE or DEBUG

# Log in with username or email (#722). ModelBackend stays listed so sessions
# created before the change remain valid; it only matches exact usernames,
# which UsernameOrEmailBackend already handles the same way.
AUTHENTICATION_BACKENDS = [
    "webcdi.backends.UsernameOrEmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AXES_ENABLED = False

ROOT_URLCONF = "webcdi.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "researcher_UI.context_processors.get_site_context",
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "webcdi.context_processors.home_page",
                "brookes.context_processors.renewal_codes",
            ],
        },
    },
]

WSGI_APPLICATION = "webcdi.wsgi.application"

# Internationalization
# https://docs.djangoproject.com/en/1.8/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = os.environ.get("TIME_ZONE", "UTC")

USE_I18N = True

USE_L10N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/1.8/howto/static-files/
# Containers collect into a directory outside the source tree (STATIC_ROOT env)
# and serve hashed, compressed files with WhiteNoise. Without it, STATIC_ROOT
# stays the tracked webcdi/static/ used by the legacy EB deploy.
STATIC_ROOT = os.environ.get("STATIC_ROOT", os.path.join(BASE_DIR, "static/"))
STATIC_URL = "/static/"
if "STATIC_ROOT" in os.environ:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "webcdi.storage.StaticStorage"
        },
    }
    # a template referencing a missing file falls back to the unhashed URL
    # instead of raising (legacy templates aren't fully audited yet)
    WHITENOISE_MANIFEST_STRICT = False

CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap3"

CRISPY_TEMPLATE_PACK = "bootstrap3"


DJANGO_TABLES2_TEMPLATE = "django_tables2/bootstrap-responsive.html"

LOG_FILE_PATH = str(os.environ.get("LOG_FILE_PATH", "/tmp/"))
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}},
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {pathname} {lineno} {message}",
            "style": "{",
        },
        "simple": {
            "format": "{levelname} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "mail_admins": {
            "level": "ERROR",
            "filters": ["require_debug_false"],
            #'class': 'django.utils.log.AdminEmailHandler'
            "class": "logging.FileHandler",
            "filename": f"{LOG_FILE_PATH}django_error.log",
        },
        "file": {
            "level": "DEBUG",
            #'class': 'logging.StreamHandler',
            "class": "logging.FileHandler",
            "filename": f"{LOG_FILE_PATH}django.log",
            "formatter": "verbose",
        },
        "console": {
            "level": "DEBUG",
            "class": "logging.StreamHandler",
            # "class": "logging.FileHandler",
            "formatter": "verbose",
        },
    },
    "loggers": {
        "django.security.DisallowedHost": {
            "handlers": ["mail_admins"],
            "level": "CRITICAL",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["mail_admins"],
            "level": "ERROR",
            "propagate": True,
        },
        "debug": {
            "level": "DEBUG",
            "handlers": ["file", "console", "mail_admins"],
            "propagate": True,
        },
        "tests": {
            "level": "DEBUG",
            "handlers": ["console", "file"],
            "propagate": False,
        },
    },
}

# Containers: one JSON line per record on stdout (Cloud Logging reads
# "severity"). Errors are not emailed: Error Reporting and the alert policies
# cover them, and Django's error emails carry request data. Configuring the
# "django" logger drops the mail handler Django's default logging puts there.
JSON_LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "webcdi.log_format.JsonFormatter"}},
    "handlers": {
        "stdout": {"class": "logging.StreamHandler", "formatter": "json"},
    },
    "root": {"handlers": ["stdout"], "level": "INFO"},
    "loggers": {
        "django": {"level": "INFO"},
        "debug": {"level": "DEBUG"},
        "weasyprint": {"level": "WARNING"},
        "fontTools": {"level": "WARNING"},
        # requests for another host (scanners using the load balancer's IP)
        # still get a 400 in the request log, but are not errors worth an alert
        "django.security.DisallowedHost": {"level": "CRITICAL"},
    },
}
if os.environ.get("LOG_FORMAT") == "json":
    LOGGING = JSON_LOGGING

DATE_INPUT_FORMATS = (
    "%Y-%m-%d",
    "%m/%d/%Y",
    "%m/%d/%y",  # '2006-10-25', '10/25/2006', '10/25/06'
    "%d/%m/%Y",
    "%d/%m/%y",
    # '%b %d %Y', '%b %d, %Y',             # 'Oct 25 2006', 'Oct 25, 2006'
    # '%d %b %Y', '%d %b, %Y',             # '25 Oct 2006', '25 Oct, 2006'
    # '%B %d %Y', '%B %d, %Y',             # 'October 25 2006', 'October 25, 2006'
    # '%d %B %Y', '%d %B, %Y',             # '25 October 2006', '25 October, 2006'
)


ACCOUNT_ACTIVATION_DAYS = 7
REGISTRATION_OPEN = True

AXES_LOGIN_FAILURE_LIMIT = 4
# AXES_LOCKOUT_TEMPLATE
AXES_LOCKOUT_URL = "/lockout/"
# AXES_NEVER_LOCKOUT_WHITELIST
# AXES_IP_WHITELIST

"""
if SITE_ID != 3:
    AXES_NUM_PROXIES = 1
    AXES_BEHIND_REVERSE_PROXY = True
"""
AXES_NUM_PROXIES = 1
AXES_BEHIND_REVERSE_PROXY = True

LOCALE_PATHS = (os.path.join(BASE_DIR, "locale"),)

# Serbian Ijekavian: Django turns "sr-latn-ijekavsk" into the locale
# "sr_Latn-ijekavsk", which gettext would fall back from straight to "sr"
# (Cyrillic), so Django's own messages ("This field is required.") came out
# in Cyrillic. Aliasing it to the variant locale sr_Latn@ijekavsk makes gettext
# look in locale/sr_Latn@ijekavsk, then sr_Latn (Latin), then sr.
locale.locale_alias["sr_latn-ijekavsk"] = "sr_Latn@ijekavsk"

LANGUAGES = [
    ("en", _("English")),
    ("es", _("Spanish")),
    ("es-ar", ("Argentine Spanish")),
    ("fr-ca", _("French Quebec")),
    ("fr", _("French French")),
    ("en-ca", _("Canadian English")),
    ("nl", _("Dutch")),
    ("he", _("Hebrew")),
    ("ko", _("Korean")),
    ("ja", _("Japanese")),
    ("tr", _("Turkish")),
    ("sr-latn", _("Serbian")),
    ("sr-latn-ijekavsk", _("Serbian (Ijekavian)")),
]

# this is used to find the right choices etc for a language
LANGUAGE_DICT = {
    "English": "en",
    "Spanish": "es",
    "French Quebec": "fr_ca",
    "French French": "fr",
    "Canadian English": "en_ca",
    "Dutch": "nl",
    "Hebrew": "he",
    "Korean": "ko",
    "Argentine Spanish": "es_ar",
    "Japanese": "ja",
    "Turkish": "tr",
    # one interface language per dialect (Serbian, Latin script); the
    # Ijekavian code is BCP 47 sr-Latn-ijekavsk, locale dir sr_Latn@ijekavsk
    "Serbian Ekavian": "sr_latn",
    "Serbian Ijekavian": "sr_latn_ijekavsk",
}

LANGUAGE_TO_COUNTRY_DICT = {
    "Dutch": "nl",
}


COUNTRIES_FIRST = ["US", "CA", "NL", "IL", "JP", "FR", "CH", "BE", "LU"]

MEDIA_URL = "/media/"
MEDIA_ROOT = os.path.join(BASE_DIR, "media")


AWS_QUERYSTRING_AUTH = False

LOGOUT_REDIRECT_URL = "/"


private_ip = get_linux_ec2_private_ip()
if private_ip:
    ALLOWED_HOSTS.append(private_ip)

CAT_FORMS = ["CAT", "CAT2"]

# NOTE: the old LoginRequiredMiddleware + LOGIN_EXEMPT_URLS pair was removed:
# the exempt list ended with r"^" (matches every URL), so the middleware had
# been a no-op. Access control lives on the views — researcher views use
# LoginRequiredMixin; participant views are anonymous by design (hash URLs).


DEFAULT_AUTO_FIELD = "django.db.models.AutoField"

if is_true(os.environ.get("HTTPS_ONLY", False)):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^health/$"]  # platform probes speak plain HTTP
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("HSTS_SECONDS", 3600))

TRUSTED_ORIGINS = os.environ.get("TRUSTED_ORIGINS", False)
CSRF_TRUSTED_ORIGINS = _csrf_trusted_origins(TRUSTED_ORIGINS, PRIMARY_HOST)

CAT_LANG_DICT = {
    "en": "EN",
    "es": "SP",
    "fr": "FR",
    "fr-ca": "FR",
    "en-ca": "EN",
    "ja": "JP",
    "nl": "NL",
}
