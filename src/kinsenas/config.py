"""Settings from environment variables. Missing secrets stop the app at startup."""

import os


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set (see .env.example)")
    return value


DATABASE_URL = _required("DATABASE_URL")
JWT_SECRET = _required("KINSENAS_JWT_SECRET")
if len(JWT_SECRET) < 32:
    raise RuntimeError("KINSENAS_JWT_SECRET must be at least 32 characters")
# Cookies only travel over HTTPS unless this is explicitly "false" (local http development).
SECURE_COOKIES = os.environ.get("KINSENAS_SECURE_COOKIES", "true").lower() != "false"
