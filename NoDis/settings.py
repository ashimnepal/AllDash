from pathlib import Path
import os

from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/

SECRET_KEY = os.environ.get('SECRET_KEY') or 'django-insecure-dev-secret-key-change-me'

# Key for https://www.exchangerate-api.com/, read from the .env file (never commit real keys).
EXCHANGERATE_API_KEY = os.environ.get('EXCHANGERATE_API_KEY', '')

# Key for https://www.football-data.org/, read from the .env file (never commit real keys).
FOOTBALL_DATA_API_TOKEN = os.environ.get('FOOTBALL_DATA_API_TOKEN', '')

# Base URL of the NEPSE REST API (FastAPI service serving /PriceVolume, /Summary, etc.).
NEPSE_API_BASE = (os.environ.get('NEPSE_API_BASE') or '').strip().rstrip('/')
if not NEPSE_API_BASE:
    raise RuntimeError('NEPSE_API_BASE is required. Set it in .env to the NEPSE FastAPI base URL.')

# host:port of the NEPSE websocket feed (scheme is derived per-request in
# views.stockex so HTTPS deployments get wss:// automatically). Leave empty to
# default to the same host the page was served from, on port 5555.
NEPSE_WS_HOST = os.environ.get('NEPSE_WS_HOST') or ''

# WhatsApp price alerts: drives an already-logged-in WhatsApp Web tab in Firefox via
# Selenium (see nodis_app/whatsapp_web.py for one-time setup). Both read from .env.
WHATSAPP_TARGET_NUMBER = os.environ.get('WHATSAPP_TARGET_NUMBER', '')
WHATSAPP_GECKODRIVER_ADDRESS = os.environ.get('WHATSAPP_GECKODRIVER_ADDRESS', '127.0.0.1:4444')

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = True

ALLOWED_HOSTS = ['localhost', '127.0.0.1', '192.168.1.85']


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.humanize',
    'nodis_app',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'NoDis.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': ['templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'NoDis.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.0/ref/settings/#databases

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.0/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.0/topics/i18n/

LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'UTC'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.0/howto/static-files/

STATIC_URL = 'static/'
STATICFILES_DIRS = [
    os.path.join(BASE_DIR, 'static'),
]

MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, '/media/')