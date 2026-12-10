"""
Isolated test settings for running automated unit/integration tests when
a local PostgreSQL server is unavailable. Production and development servers
always use `config.settings` (PostgreSQL).
"""
from .settings import *  # noqa: F401, F403

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]
