import os
import secrets


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    DATABASE_PATH = os.environ.get('DATABASE_PATH', 'parking_system.db')

    # On the public demo every visitor gets a private copy of the sample data.
    SANDBOX = bool(os.environ.get('VERCEL') or os.environ.get('SANDBOX'))
    SANDBOX_DIR = os.environ.get('SANDBOX_DIR', '/tmp/parkeasy')

    # Optional: gives the built-in "admin" account a password for normal login.
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD')

    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SECURE = bool(os.environ.get('VERCEL'))
