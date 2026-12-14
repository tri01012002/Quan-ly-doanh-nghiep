"""Keys for the secrets stored in the database (DATA_ENCRYPTION_KEYS).

    python scripts/rotate_secrets.py --new-key   # print a new key to put in .env
    python scripts/rotate_secrets.py             # re-encrypt every stored secret with the first key

Rotating: put the new key first and keep the old one after it (DATA_ENCRYPTION_KEYS=new,old), restart the
API and the job worker, run this script, then remove the old key and restart again. Any plain value left
from before encryption is encrypted too. Nothing is printed but counts: never the secrets.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spa import crypto  # noqa: E402
from spa.db import engine  # noqa: E402


def main() -> None:
    if "--new-key" in sys.argv:
        print(crypto.generate_key())
        return
    if crypto.configured_keys() == [crypto.DEV_DATA_KEY]:
        print("DATA_ENCRYPTION_KEYS is empty: using the development key.")
    with engine.begin() as connection:
        changed = crypto.reencrypt_all(connection, rotate=True)
    for column, count in changed.items():
        print(f"{column}: {count} re-encrypted")


if __name__ == "__main__":
    main()
