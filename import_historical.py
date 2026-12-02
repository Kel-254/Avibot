
import csv
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
import math

# Project directories
BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = BASE_DIR / "data" / "historical" / "aviator_dataset.csv"
DB_FILE = BASE_DIR / "data" / "historical" / "aviator_history.db"

BATCH_SIZE = 5000


def import_historical_data():

    if not CSV_FILE.exists():
        print(f"Dataset not found: {CSV_FILE}")
        return

    if DB_FILE.exists():
        print("Historical database already exists.")
        print("Stopping to avoid overwriting existing data.")
        return

    connection = sqlite3.connect(DB_FILE)

    try:
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE historical_rounds (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                app TEXT NOT NULL,
                multiplier REAL NOT NULL
            )
        """)

        cursor.execute("""
            CREATE INDEX idx_historical_app_time
            ON historical_rounds(app, created_at)
        """)

        cursor.execute("""
            CREATE INDEX idx_historical_time
            ON historical_rounds(created_at)
        """)

        connection.commit()

        inserted = 0
        rejected = 0
        batch = []

        with open(CSV_FILE, "r", encoding="utf-8-sig", newline="") as file:

            reader = csv.DictReader(file)

            required_columns = {
                "id", "created_at", "app", "payout"
            }

            if not required_columns.issubset(reader.fieldnames or []):
                raise ValueError(
                    "CSV is missing one or more required columns."
                )

            for row in reader:
                try:
                    record_id = row["id"].strip()
                    app = row["app"].strip().upper()
                    raw_date = row["created_at"].strip()

                    multiplier = float(row["payout"])

                    if not record_id or not app:
                        raise ValueError("Missing ID or platform")

                    if not math.isfinite(multiplier) or multiplier < 1:
                        raise ValueError("Invalid multiplier")

                    parsed_date = datetime.fromisoformat(
                        raw_date.replace("Z", "+00:00")
                    )

                    if parsed_date.tzinfo is None:
                        raise ValueError("Timestamp has no timezone")

                    created_at = parsed_date.astimezone(
                        timezone.utc
                    ).isoformat()

                    batch.append((
                        record_id,
                        created_at,
                        app,
                        multiplier
                    ))

                    if len(batch) >= BATCH_SIZE:
                        cursor.executemany("""
                            INSERT INTO historical_rounds
                            (id, created_at, app, multiplier)
                            VALUES (?, ?, ?, ?)
                        """, batch)

                        inserted += len(batch)
                        batch.clear()

                except (ValueError, TypeError, KeyError):
                    rejected += 1

            if batch:
                cursor.executemany("""
                    INSERT INTO historical_rounds
                    (id, created_at, app, multiplier)
                    VALUES (?, ?, ?, ?)
                """, batch)

                inserted += len(batch)

        connection.commit()

        cursor.execute("""
            SELECT app, COUNT(*), AVG(multiplier),
                   MAX(multiplier)
            FROM historical_rounds
            GROUP BY app
        """)

        print("\nHISTORICAL DATA IMPORT COMPLETE")
        print("--------------------------------")
        print(f"Imported records: {inserted}")
        print(f"Rejected records: {rejected}")

        print("\nPLATFORM SUMMARY")

        for app, count, average, highest in cursor.fetchall():
            print(f"\nPlatform: {app}")
            print(f"Rounds: {count:,}")
            print(f"Average multiplier: {average:.2f}x")
            print(f"Highest multiplier: {highest:.2f}x")

        print(f"\nDatabase saved at:\n{DB_FILE}")

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    import_historical_data()
