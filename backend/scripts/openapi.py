"""Describes the API for the TypeScript client: `make client`.

Paths are written without /api/v1, because the client adds it to every request.
"""

import json
import os
import sys
from pathlib import Path

# The application is only described, not run: no database and no real settings.
for name in (
    "DB_USER DB_PASSWORD DB_HOST DB_NAME REDIS_HOST SECRET_KEY "
    "ADMIN_USERNAME ADMIN_PASSWORD"
).split():
    os.environ.setdefault(name, "unused")
for name in ("DB_PORT", "REDIS_PORT"):
    os.environ.setdefault(name, "1")

from apps.routes import API_PREFIX  # noqa: E402
from main import app  # noqa: E402

spec = app.openapi()
spec["paths"] = {
    path.removeprefix(API_PREFIX): methods for path, methods in spec["paths"].items()
}
Path(sys.argv[1]).write_text(json.dumps(spec, indent=1, ensure_ascii=False) + "\n")
