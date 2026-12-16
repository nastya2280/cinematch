"""Readiness probe for the existing API and its PostgreSQL connection.

Uses Python's standard library, already present in the application image.
Does not print response bodies, database connection strings or exceptions.
"""

import json
import sys
from urllib.error import URLError
from urllib.request import urlopen


URL = "http://127.0.0.1:8000/api/health"


def ready():
    try:
        # The API's database connect timeout is five seconds. Leave time for
        # its controlled error response; Compose allows eight seconds overall.
        with urlopen(URL, timeout=6) as response:
            if response.status != 200:
                return False
            data = response.read(4097)
            if len(data) > 4096:
                return False
            body = json.loads(data)
            return isinstance(body, dict) and body.get("status") == "ok" and body.get("database") == "ok"
    except (URLError, OSError, ValueError):
        return False


def main():
    if ready():
        print("Backend readiness: OK")
        return 0
    print("Backend readiness: FAIL", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
