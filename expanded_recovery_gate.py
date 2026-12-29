"""Fail closed for a delayed or malformed independent scheduler dispatch."""
import os
from datetime import datetime, timezone

def allowed(day, now):
    if now.tzinfo is None:
        return False
    now = now.astimezone(timezone.utc)
    return (day == now.date().isoformat()
            and "2026-12-29" <= day <= "2027-01-02"
            and 17 <= now.hour < 23)

if __name__ == "__main__":
    if not allowed(os.environ.get("RECOVERY_DAY"), datetime.now(timezone.utc)):
        print("RECOVERY_STALE_OR_OUTSIDE_AUTHORIZED_WINDOW")
        raise SystemExit(1)
    print("RECOVERY_DATE_GATE_PASSED")
