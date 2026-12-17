"""Write ~/.snowflake/connections.toml for CI from environment variables.

`deploy-app-package.py` connects with `connect(connection_name=...)`, which
reads a named profile from this file. A fresh runner has none, so the deploy
workflow builds it from environment secrets.

Usage: write_snowflake_config.py <profile-name>
Env:   SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD (required)
       SNOWFLAKE_ROLE, SNOWFLAKE_WAREHOUSE (optional)
"""

import json
import os
import sys
from pathlib import Path

REQUIRED = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD")
OPTIONAL = ("SNOWFLAKE_ROLE", "SNOWFLAKE_WAREHOUSE")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    profile = sys.argv[1]
    missing = [k for k in REQUIRED if not os.environ.get(k)]
    if missing:
        print(f"Missing required secrets: {', '.join(missing)}", file=sys.stderr)
        return 1

    # json.dumps yields a valid TOML basic string (quotes/backslashes escaped).
    lines = [f"[{profile}]"]
    for key in REQUIRED + OPTIONAL:
        value = os.environ.get(key)
        if value:
            lines.append(f"{key.removeprefix('SNOWFLAKE_').lower()} = {json.dumps(value)}")
    lines.append('authenticator = "snowflake"')

    path = Path.home() / ".snowflake" / "connections.toml"
    path.parent.mkdir(mode=0o700, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path.chmod(0o600)
    print(f"Wrote Snowflake profile '{profile}' to {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
