"""The own addresses of centres, for deploy/domains.sh: it gets their certificates.

    venv/bin/python -m scripts.domains list
    venv/bin/python -m scripts.domains live ustoz.uz
    venv/bin/python -m scripts.domains failed ustoz.uz

`list` writes a name in each line and what is known about it: `live`, `new` (it needs a
certificate), `wait` (the certificate was refused not long ago).
"""

import asyncio
import sys

import apps.models  # noqa: F401  (relationships refer to each other by name)
from apps.brand.service import list_for_server, tell_result


async def main(command: str, *names: str) -> None:
    if command == "list":
        for name, status in await list_for_server():
            print(name, status)
    elif command in ("live", "failed") and names:
        for name in names:
            await tell_result(name, is_live=command == "live")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    asyncio.run(main(*(sys.argv[1:] or [""])))
