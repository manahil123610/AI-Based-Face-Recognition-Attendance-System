"""Create the database and the default admin account.

Usage:
    python seed_admin.py

Password resolution order:
    1. ADMIN_PASSWORD environment variable
    2. fallback "admin123" (prints a visible warning)
"""

import config
import database


def main() -> int:
    database.init_db()

    password = config.ADMIN_PASSWORD
    used_fallback = not bool(password)
    if used_fallback:
        password = config.FALLBACK_ADMIN_PASSWORD

    created, _fallback = database.seed_admin(password=password)

    print("-" * 60)
    print(f"Database : {config.DATABASE_PATH}")
    if created:
        print(f"Created admin '{config.ADMIN_USERNAME}'.")
    else:
        print(f"Admin '{config.ADMIN_USERNAME}' already exists - no change.")
    if used_fallback:
        print()
        print("!! SECURITY WARNING: default password 'admin123' is in use.")
        print("!! Set ADMIN_PASSWORD, delete instance/attendance.db and re-seed")
        print("!! before using this system for real attendance.")
    print("-" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
