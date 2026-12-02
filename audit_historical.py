
import sqlite3
import math
from pathlib import Path
from datetime import datetime
from statistics import mean


BASE_DIR = Path(__file__).resolve().parent

DB_FILE = (
    BASE_DIR
    / "data"
    / "historical"
    / "aviator_history.db"
)


def percentile(values, percentage):
    ordered = sorted(values)

    if not ordered:
        return 0

    position = (len(ordered) - 1) * percentage
    lower = math.floor(position)
    upper = math.ceil(position)

    if lower == upper:
        return ordered[lower]

    fraction = position - lower

    return (
        ordered[lower] * (1 - fraction)
        + ordered[upper] * fraction
    )


def audit_database():

    if not DB_FILE.exists():
        print("Historical database not found.")
        return

    connection = sqlite3.connect(DB_FILE)
    cursor = connection.cursor()

    print("\nAVI BOT - HISTORICAL DATA AUDIT")
    print("=" * 45)

    # Database integrity
    cursor.execute("PRAGMA integrity_check")
    integrity = cursor.fetchone()[0]

    print(f"\nDatabase integrity: {integrity}")

    # Total records
    cursor.execute("""
        SELECT COUNT(*)
        FROM historical_rounds
    """)

    total = cursor.fetchone()[0]
    print(f"Total records: {total:,}")

    # Duplicate IDs
    cursor.execute("""
        SELECT COUNT(*) FROM (
            SELECT id
            FROM historical_rounds
            GROUP BY id
            HAVING COUNT(*) > 1
        )
    """)

    duplicates = cursor.fetchone()[0]
    print(f"Duplicate IDs: {duplicates:,}")

    # Load records in original import order
    cursor.execute("""
        SELECT id, created_at, app, multiplier
        FROM historical_rounds
        ORDER BY rowid
    """)

    records = cursor.fetchall()

    platforms = {}
    dates = []
    invalid_dates = 0
    invalid_multipliers = 0
    extreme_counts = {
        100: 0,
        1000: 0,
        10000: 0,
        100000: 0
    }

    for record_id, raw_date, app, multiplier in records:

        try:
            parsed_date = datetime.fromisoformat(
                raw_date.replace("Z", "+00:00")
            )

            if parsed_date.tzinfo is None:
                raise ValueError("Missing timezone")

            dates.append(parsed_date)

        except (ValueError, TypeError, AttributeError):
            invalid_dates += 1
            continue

        try:
            value = float(multiplier)

            if not math.isfinite(value) or value < 1:
                raise ValueError("Invalid multiplier")

        except (ValueError, TypeError):
            invalid_multipliers += 1
            continue

        platforms.setdefault(app, []).append(
            (parsed_date, value)
        )

        for threshold in extreme_counts:
            if value >= threshold:
                extreme_counts[threshold] += 1

    print(f"Invalid timestamps: {invalid_dates}")
    print(f"Invalid multipliers: {invalid_multipliers}")

    if dates:
        print(
            "\nData period:",
            min(dates).isoformat(),
            "to",
            max(dates).isoformat()
        )

    # Overall multiplier distribution
    all_values = [
        value
        for entries in platforms.values()
        for _, value in entries
    ]

    if all_values:

        q1 = percentile(all_values, 0.25)
        median = percentile(all_values, 0.50)
        q3 = percentile(all_values, 0.75)
        p90 = percentile(all_values, 0.90)
        p99 = percentile(all_values, 0.99)

        upper_limit = q3 + 1.5 * (q3 - q1)

        outliers = sum(
            value > upper_limit
            for value in all_values
        )

        print("\nOVERALL MULTIPLIER DISTRIBUTION")
        print("-" * 45)
        print(f"Mean: {mean(all_values):.2f}x")
        print(f"Median: {median:.2f}x")
        print(f"Q1: {q1:.2f}x")
        print(f"Q3: {q3:.2f}x")
        print(f"90th percentile: {p90:.2f}x")
        print(f"99th percentile: {p99:.2f}x")
        print(f"IQR statistical outliers: {outliers:,}")

        print("\nEXTREME PAYOUT COUNTS")

        for threshold, count in extreme_counts.items():
            print(f"{threshold:,}x or higher: {count:,}")

    # Platform-level analysis
    print("\nPLATFORM ANALYSIS")
    print("=" * 45)

    for app, entries in sorted(platforms.items()):

        values = [value for _, value in entries]
        timestamps = [date for date, _ in entries]

        chronological = all(
            timestamps[i] >= timestamps[i + 1]
            for i in range(len(timestamps) - 1)
        )

        print(f"\nPlatform: {app}")
        print(f"Records: {len(values):,}")
        print(f"Mean: {mean(values):.2f}x")
        print(f"Median: {percentile(values, 0.50):.2f}x")
        print(f"90th percentile: {percentile(values, 0.90):.2f}x")
        print(f"99th percentile: {percentile(values, 0.99):.2f}x")
        print(f"Highest: {max(values):,.2f}x")
        print(f"At least 2x: {sum(v >= 2 for v in values):,}")
        print(f"At least 5x: {sum(v >= 5 for v in values):,}")
        print(f"At least 10x: {sum(v >= 10 for v in values):,}")
        print(
            "Chronological order:",
            "PASS" if chronological else "CHECK REQUIRED"
        )

    print("\nAUDIT COMPLETE")
    print("No records have been modified or deleted.")

    connection.close()


if __name__ == "__main__":
    audit_database()
