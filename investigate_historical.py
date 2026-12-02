
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

DB_PATH = Path("data/historical/aviator_history.db")

if not DB_PATH.exists():
    raise FileNotFoundError(f"Database not found: {DB_PATH}")

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

cursor.execute("""
    SELECT id, created_at, app
    FROM historical_rounds
    ORDER BY created_at ASC
""")

records = cursor.fetchall()
conn.close()

print("\nAVI BOT - ROUND OVERLAP & DATA CONTINUITY")
print("=" * 55)
print(f"Total records examined: {len(records):,}")

# --------------------------------------------------
# 1. Check cross-platform ID overlap
# --------------------------------------------------

id_platforms = defaultdict(set)

for record_id, created_at, app in records:
    id_platforms[record_id].add(app)

shared_ids = {
    record_id: platforms
    for record_id, platforms in id_platforms.items()
    if len(platforms) > 1
}

print("\n1. CROSS-PLATFORM ID OVERLAP")
print("-" * 55)
print(f"IDs appearing on multiple platforms: {len(shared_ids):,}")

# --------------------------------------------------
# 2. Check exact timestamp overlap
# --------------------------------------------------

timestamp_platforms = defaultdict(set)

for record_id, created_at, app in records:
    timestamp_platforms[created_at].add(app)

exact_matches = {
    timestamp: platforms
    for timestamp, platforms in timestamp_platforms.items()
    if len(platforms) > 1
}

print("\n2. EXACT TIMESTAMP OVERLAP")
print("-" * 55)
print(f"Timestamps shared across platforms: {len(exact_matches):,}")

# --------------------------------------------------
# 3. Check candidate overlap within 5-second buckets
# --------------------------------------------------

bucket_platforms = defaultdict(set)

for record_id, created_at, app in records:
    timestamp = datetime.fromisoformat(created_at)
    seconds = int(timestamp.timestamp())
    bucket = seconds // 5
    bucket_platforms[bucket].add(app)

candidate_buckets = {
    bucket: platforms
    for bucket, platforms in bucket_platforms.items()
    if len(platforms) > 1
}

print("\n3. FIVE-SECOND OVERLAP CANDIDATES")
print("-" * 55)
print(f"Buckets containing multiple platforms: {len(candidate_buckets):,}")
print("Note: These are possible overlaps, not confirmed identical rounds.")

# --------------------------------------------------
# 4. Check timestamp gaps per platform
# --------------------------------------------------

platform_times = defaultdict(list)

for record_id, created_at, app in records:
    timestamp = datetime.fromisoformat(created_at)
    platform_times[app].append(timestamp)

print("\n4. DATA CONTINUITY BY PLATFORM")
print("-" * 55)

for app, timestamps in sorted(platform_times.items()):

    timestamps.sort()

    gaps = [
        (timestamps[i] - timestamps[i - 1]).total_seconds()
        for i in range(1, len(timestamps))
    ]

    if not gaps:
        continue

    gaps.sort()

    def percentile(values, percentage):
        index = int((len(values) - 1) * percentage)
        return values[index]

    gaps_5m = sum(gap > 300 for gap in gaps)
    gaps_15m = sum(gap > 900 for gap in gaps)
    gaps_1h = sum(gap > 3600 for gap in gaps)

    print(f"\n{app}")
    print(f"Records: {len(timestamps):,}")
    print(f"First record: {timestamps[0]}")
    print(f"Last record:  {timestamps[-1]}")
    print(f"Median gap: {median(gaps):.2f} seconds")
    print(f"95th percentile gap: {percentile(gaps, 0.95):.2f} seconds")
    print(f"Gaps over 5 minutes: {gaps_5m:,}")
    print(f"Gaps over 15 minutes: {gaps_15m:,}")
    print(f"Gaps over 1 hour: {gaps_1h:,}")
    print(f"Largest gap: {max(gaps) / 60:.2f} minutes")

print("\n" + "=" * 55)
print("INVESTIGATION COMPLETE")
print("No database records were modified or deleted.")
