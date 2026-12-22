"""Create the database + tables and load the master dataset CSV into them.

Run from the backend/ folder:
    .venv\\Scripts\\python -m scripts.init_db            # first-time setup
    .venv\\Scripts\\python -m scripts.init_db --reset    # wipe and reload devices + history (keeps users)
"""

import argparse
import csv
import sys
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine, func, insert, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from app.config import BACKEND_DIR, settings

DEFAULT_CSV = BACKEND_DIR.parent / "public" / "master-dataset-100114.csv"
BATCH_SIZE = 5000


def ensure_database_exists() -> None:
    """On PostgreSQL, create the target database if it doesn't exist yet."""
    url = make_url(settings.sqlalchemy_url())
    if not url.drivername.startswith("postgresql"):
        return
    # Hosted databases (Neon etc.) already exist and may not offer a "postgres" database to
    # connect to, so only try creating it if connecting to the target fails.
    probe = create_engine(url)
    try:
        with probe.connect():
            return
    except OperationalError:
        pass
    finally:
        probe.dispose()
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                # Identifier can't be a bind parameter; quote it safely instead.
                quoted = admin.dialect.identifier_preparer.quote(url.database)
                conn.execute(text(f"CREATE DATABASE {quoted}"))
                print(f"Created database {url.database!r}")
    finally:
        admin.dispose()


def _num(value: str, cast):
    return cast(value) if value != "" else None


def _when(value: str) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(f"Unrecognised lastReported value: {value!r}")


def read_rows(csv_path: Path):
    with csv_path.open(newline="", encoding="utf-8") as f:
        for seq, r in enumerate(csv.DictReader(f)):
            yield {
                "device_id": r["deviceId"],
                "seq": seq,
                "device_type": r["meter"],
                "customer": r["customer"],
                "locality": r["locality"],
                "city": r["city"],
                "firmware": r["firmware"],
                "applet": r["applet"],
                "status": r["status"],
                "security": r["security"],
                "issue_category": r["issueCategory"],
                "bts": r["bts"],
                "problem": r["problem"],
                "severity": r["severity"],
                "affected_meters": _num(r["affectedMeters"], int),
                "sinr": _num(r["sinr"], float),
                "rsrp": _num(r["rsrp"], float),
                "rssi": _num(r["rssi"], float),
                "rsrq": _num(r["rsrq"], float),
                "transport": r["transport"],
                "applet_update_status": r["appletUpdateStatus"],
                "applet_action": r["appletAction"],
                "last_reported": _when(r["lastReported"]),
            }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV, help="CSV to import")
    parser.add_argument("--reset", action="store_true", help="drop and reload devices and history (user accounts are kept)")
    args = parser.parse_args()

    if not args.csv.exists():
        print(f"CSV not found: {args.csv}", file=sys.stderr)
        return 1

    try:
        ensure_database_exists()
        # Imported after the database exists so the app engine connects to it.
        from app.database import Base, engine
        from app.models import Device, DeviceStatusHistory

        if args.reset:
            # Only the device data — user accounts survive a reset.
            Base.metadata.drop_all(engine, tables=[DeviceStatusHistory.__table__, Device.__table__])
            print("Dropped devices and device_status_history")
        Base.metadata.create_all(engine)

        with engine.begin() as conn:
            existing = conn.scalar(select(func.count()).select_from(Device))
            if existing:
                print(
                    f"devices already has {existing:,} rows — nothing imported. "
                    "Re-run with --reset to wipe and reload.",
                )
                return 0

            started = time.perf_counter()
            batch, total = [], 0
            for row in read_rows(args.csv):
                batch.append(row)
                if len(batch) >= BATCH_SIZE:
                    conn.execute(insert(Device), batch)
                    total += len(batch)
                    batch.clear()
                    print(f"  {total:,} rows...", end="\r")
            if batch:
                conn.execute(insert(Device), batch)
                total += len(batch)

        print(f"Imported {total:,} devices in {time.perf_counter() - started:.1f}s")
        return 0
    except OperationalError as exc:
        print(
            "Could not connect to the database. Check that PostgreSQL is running and that "
            "backend/.env has the right DB_* settings.\n"
            f"Details: {exc.orig}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
