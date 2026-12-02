
import sqlite3
import math

from pathlib import Path
from datetime import datetime, timezone


BASE_DIR = Path(__file__).resolve().parent.parent

DATABASES = {
    "1XBET": BASE_DIR / "data" / "live" / "onexbet_observations.db",
    "BETIKA": BASE_DIR / "data" / "live" / "betika_observations.db",
}


def normalize_platform(platform="1XBET"):
    """Validate and normalize the supported platform name."""
    platform = str(platform).strip().upper()

    if platform not in DATABASES:
        raise ValueError(
            "Unsupported platform. Choose 1XBET or BETIKA."
        )

    return platform


def get_connection(platform="1XBET"):
    platform = normalize_platform(platform)
    database_path = DATABASES[platform]

    database_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        database_path,
        timeout=30
    )
    connection.row_factory = sqlite3.Row

    return connection


def normalize_timestamp(value=None):
    """Convert a timestamp to a consistent UTC ISO format."""
    if value is None or str(value).strip() == "":
        timestamp = datetime.now(timezone.utc)
    else:
        try:
            timestamp = datetime.fromisoformat(
                str(value).strip().replace("Z", "+00:00")
            )
        except ValueError:
            raise ValueError(
                "Invalid timestamp. Use ISO format with timezone."
            )

        if timestamp.tzinfo is None:
            raise ValueError(
                "Timestamp must include a timezone offset."
            )

        timestamp = timestamp.astimezone(timezone.utc)

    return timestamp.isoformat()


def initialize_observation_database(platform="1XBET"):
    """Create or safely update one platform's observation database."""
    platform = normalize_platform(platform)

    with get_connection(platform) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS observations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL DEFAULT '1XBET',
                multiplier REAL NOT NULL,
                captured_at TEXT NOT NULL,
                capture_method TEXT NOT NULL DEFAULT 'manual',
                ocr_confidence REAL,
                raw_text TEXT,
                screenshot_path TEXT,
                created_at TEXT NOT NULL,
                entry_mode TEXT NOT NULL DEFAULT 'individual',
                data_status TEXT NOT NULL DEFAULT 'unverified',
                verified_at TEXT,
                verified_by TEXT,
                verification_method TEXT,
                verification_notes TEXT
            )
        """)

        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(observations)"
            ).fetchall()
        }

        migrations = {
            "platform": """
                ALTER TABLE observations
                ADD COLUMN platform TEXT NOT NULL DEFAULT '1XBET'
            """,
            "entry_mode": """
                ALTER TABLE observations
                ADD COLUMN entry_mode TEXT NOT NULL DEFAULT 'individual'
            """,
            "data_status": """
                ALTER TABLE observations
                ADD COLUMN data_status TEXT NOT NULL DEFAULT 'unverified'
            """,
            "verified_at": """
                ALTER TABLE observations ADD COLUMN verified_at TEXT
            """,
            "verified_by": """
                ALTER TABLE observations ADD COLUMN verified_by TEXT
            """,
            "verification_method": """
                ALTER TABLE observations
                ADD COLUMN verification_method TEXT
            """,
            "verification_notes": """
                ALTER TABLE observations
                ADD COLUMN verification_notes TEXT
            """
        }

        for column, sql in migrations.items():
            if column not in columns:
                connection.execute(sql)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS observation_status_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                observation_id INTEGER NOT NULL,
                old_status TEXT NOT NULL,
                new_status TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                changed_by TEXT NOT NULL,
                reason TEXT,
                FOREIGN KEY (observation_id)
                    REFERENCES observations(id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_observation_timestamp
            ON observations(captured_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_observation_status
            ON observations(data_status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_observation_history
            ON observation_status_history(observation_id)
        """)


def initialize_all_observation_databases():
    """Initialize every supported platform database."""
    for platform in DATABASES:
        initialize_observation_database(platform)


def validate_multiplier(value):
    try:
        multiplier = float(value)
    except (TypeError, ValueError):
        raise ValueError("Multiplier must be a valid number.")

    if not math.isfinite(multiplier) or multiplier <= 0:
        raise ValueError("Multiplier must be greater than zero.")

    return multiplier


def save_observation(
    multiplier,
    captured_at=None,
    capture_method="manual",
    ocr_confidence=None,
    raw_text=None,
    screenshot_path=None,
    entry_mode="individual",
    data_status="unverified",
    platform="1XBET"
):
    """Save an observation as test or unverified only."""
    platform = normalize_platform(platform)
    multiplier = validate_multiplier(multiplier)

    if capture_method not in ("manual", "ocr"):
        raise ValueError("Capture method must be manual or ocr.")

    if entry_mode not in ("individual", "bulk", "ocr"):
        raise ValueError("Invalid entry mode.")

    if data_status not in ("test", "unverified"):
        raise ValueError(
            "New observations must be test or unverified. "
            "Use the verification process to mark genuine observations."
        )

    if ocr_confidence is not None:
        try:
            ocr_confidence = float(ocr_confidence)
        except (TypeError, ValueError):
            raise ValueError("Invalid OCR confidence score.")

        if (
            not math.isfinite(ocr_confidence)
            or not 0 <= ocr_confidence <= 1
        ):
            raise ValueError(
                "OCR confidence must be between 0 and 1."
            )

    if capture_method == "ocr" and ocr_confidence is None:
        raise ValueError(
            "OCR observations require a confidence score."
        )

    captured_at = normalize_timestamp(captured_at)
    created_at = datetime.now(timezone.utc).isoformat()

    connection = get_connection(platform)

    try:
        cursor = connection.execute("""
            INSERT INTO observations (
                platform,
                multiplier,
                captured_at,
                capture_method,
                ocr_confidence,
                raw_text,
                screenshot_path,
                created_at,
                entry_mode,
                data_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            platform,
            multiplier,
            captured_at,
            capture_method,
            ocr_confidence,
            raw_text,
            screenshot_path,
            created_at,
            entry_mode,
            data_status
        ))

        connection.commit()
        return cursor.lastrowid

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError(
            "The database rejected this observation."
        ) from error

    finally:
        connection.close()


def save_bulk_observations(
    entries,
    data_status="unverified",
    platform="1XBET"
):
    """Save multiple observations as test or unverified only."""
    platform = normalize_platform(platform)

    if data_status not in ("test", "unverified"):
        raise ValueError(
            "Bulk observations can only be saved as test or unverified."
        )

    if not entries:
        raise ValueError("Enter at least one observation.")

    prepared_entries = []

    for entry in entries:
        multiplier = validate_multiplier(entry.get("multiplier"))
        captured_at = normalize_timestamp(entry.get("captured_at"))

        entry_status = entry.get("data_status", data_status)

        if entry_status not in ("test", "unverified"):
            raise ValueError(
                "Bulk observations cannot be saved directly as genuine."
            )

        prepared_entries.append((
            platform,
            multiplier,
            captured_at,
            "manual",
            None,
            "Bulk manual entry",
            None,
            datetime.now(timezone.utc).isoformat(),
            "bulk",
            entry_status
        ))

    connection = get_connection(platform)

    try:
        connection.executemany("""
            INSERT INTO observations (
                platform,
                multiplier,
                captured_at,
                capture_method,
                ocr_confidence,
                raw_text,
                screenshot_path,
                created_at,
                entry_mode,
                data_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, prepared_entries)

        connection.commit()
        return len(prepared_entries)

    except sqlite3.IntegrityError as error:
        connection.rollback()
        raise ValueError(
            "The database rejected the bulk submission. "
            "No records from this submission were saved."
        ) from error

    finally:
        connection.close()


def get_observation_count(platform="1XBET"):
    platform = normalize_platform(platform)
    connection = get_connection(platform)

    try:
        result = connection.execute("""
            SELECT COUNT(*) AS total
            FROM observations
            WHERE platform = ?
        """, (platform,)).fetchone()

        return result["total"]

    finally:
        connection.close()


def get_recent_observations(limit=20, platform="1XBET"):
    """Retrieve the most recently recorded observations."""
    platform = normalize_platform(platform)

    try:
        limit = int(limit)
    except (TypeError, ValueError):
        raise ValueError("Limit must be a valid integer.")

    if limit < 1:
        raise ValueError("Limit must be at least 1.")

    connection = get_connection(platform)

    try:
        rows = connection.execute("""
            SELECT
                id,
                platform,
                multiplier,
                captured_at,
                capture_method,
                ocr_confidence,
                raw_text,
                created_at,
                entry_mode,
                data_status
            FROM observations
            WHERE platform = ?
            ORDER BY captured_at DESC, id DESC
            LIMIT ?
        """, (platform, limit)).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def get_ocr_observation_history(
    platform="1XBET",
    page=1,
    per_page=10,
    start_date=None,
    end_date=None
):
    """Retrieve paginated OCR observations with optional date filters."""
    platform = normalize_platform(platform)

    try:
        page = max(1, int(page))
        per_page = int(per_page)
    except (TypeError, ValueError):
        raise ValueError("Invalid pagination values.")

    if not 1 <= per_page <= 100:
        raise ValueError("Records per page must be between 1 and 100.")

    date_filters = []
    parameters = [platform]

    if start_date:
        try:
            datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid start date.")

        date_filters.append("date(captured_at) >= date(?)")
        parameters.append(start_date)

    if end_date:
        try:
            datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            raise ValueError("Invalid end date.")

        date_filters.append("date(captured_at) <= date(?)")
        parameters.append(end_date)

    if start_date and end_date and start_date > end_date:
        raise ValueError("Start date cannot be later than end date.")

    where_clause = """
        WHERE platform = ?
          AND capture_method = 'ocr'
    """

    if date_filters:
        where_clause += " AND " + " AND ".join(date_filters)

    connection = get_connection(platform)

    try:
        count_query = f"""
            SELECT COUNT(*) AS total
            FROM observations
            {where_clause}
        """

        total_records = connection.execute(
            count_query, parameters
        ).fetchone()["total"]

        total_pages = max(
            1,
            math.ceil(total_records / per_page)
        )

        page = min(page, total_pages)
        offset = (page - 1) * per_page

        rows_query = f"""
            SELECT
                id,
                platform,
                multiplier,
                captured_at,
                capture_method,
                ocr_confidence,
                raw_text,
                screenshot_path,
                created_at,
                entry_mode,
                data_status,
                verified_at,
                verified_by,
                verification_method,
                verification_notes
            FROM observations
            {where_clause}
            ORDER BY captured_at DESC, id DESC
            LIMIT ? OFFSET ?
        """

        rows = connection.execute(
            rows_query,
            parameters + [per_page, offset]
        ).fetchall()

        return {
            "records": [dict(row) for row in rows],
            "page": page,
            "per_page": per_page,
            "total_records": total_records,
            "total_pages": total_pages,
            "start_date": start_date or "",
            "end_date": end_date or ""
        }

    finally:
        connection.close()



def get_observation_summary(platform="1XBET"):
    """Return observation counts and genuine-only statistics."""
    platform = normalize_platform(platform)
    connection = get_connection(platform)

    try:
        result = connection.execute("""
            SELECT
                COUNT(*) AS total_observations,

                SUM(
                    CASE WHEN data_status = 'test'
                    THEN 1 ELSE 0 END
                ) AS test_observations,

                SUM(
                    CASE WHEN data_status = 'unverified'
                    THEN 1 ELSE 0 END
                ) AS unverified_observations,

                SUM(
                    CASE WHEN data_status = 'genuine'
                    THEN 1 ELSE 0 END
                ) AS genuine_observations,

                AVG(
                    CASE WHEN data_status = 'genuine'
                    THEN multiplier END
                ) AS average_multiplier,

                MIN(
                    CASE WHEN data_status = 'genuine'
                    THEN multiplier END
                ) AS lowest_multiplier,

                MAX(
                    CASE WHEN data_status = 'genuine'
                    THEN multiplier END
                ) AS highest_multiplier,

                SUM(
                    CASE
                        WHEN data_status = 'genuine'
                        AND multiplier >= 2
                        THEN 1 ELSE 0
                    END
                ) AS rounds_at_least_2x,

                SUM(
                    CASE
                        WHEN data_status = 'genuine'
                        AND multiplier >= 5
                        THEN 1 ELSE 0
                    END
                ) AS rounds_at_least_5x

            FROM observations
            WHERE platform = ?
        """, (platform,)).fetchone()

        return dict(result)

    finally:
        connection.close()


def get_genuine_observations(limit=None, platform="1XBET"):
    """Retrieve only verified genuine observations for one platform."""
    platform = normalize_platform(platform)
    connection = get_connection(platform)

    try:
        query = """
            SELECT
                id,
                platform,
                multiplier,
                captured_at,
                capture_method,
                ocr_confidence,
                created_at,
                verified_at,
                verified_by,
                verification_method,
                verification_notes
            FROM observations
            WHERE platform = ?
              AND data_status = 'genuine'
              AND verified_at IS NOT NULL
              AND TRIM(verified_by) != ''
              AND TRIM(verification_method) != ''
              AND TRIM(verification_notes) != ''
            ORDER BY captured_at ASC, id ASC
        """

        if limit is not None:
            try:
                limit = int(limit)
            except (TypeError, ValueError):
                raise ValueError("Limit must be a valid integer.")

            if limit < 1:
                raise ValueError("Limit must be at least 1.")

            query += " LIMIT ?"
            rows = connection.execute(
                query, (platform, limit)
            ).fetchall()
        else:
            rows = connection.execute(
                query, (platform,)
            ).fetchall()

        return [dict(row) for row in rows]

    finally:
        connection.close()


def verify_observation(
    observation_id,
    verified_by,
    verification_method,
    verification_notes=None,
    platform="1XBET"
):
    """Promote an unverified observation after evidence review."""
    platform = normalize_platform(platform)

    verified_by = str(verified_by).strip() if verified_by else ""
    verification_method = (
        str(verification_method).strip()
        if verification_method else ""
    )
    verification_notes = (
        str(verification_notes).strip()
        if verification_notes else ""
    )

    if not verified_by:
        raise ValueError("The verifier's name is required.")

    if not verification_method:
        raise ValueError("The verification method is required.")

    if verification_method not in (
        "screenshot",
        "screen_recording",
        "manual_review",
        "other"
    ):
        raise ValueError("Invalid verification method.")

    if not verification_notes:
        raise ValueError(
            "Verification notes are required. "
            "Describe the evidence you reviewed."
        )

    verified_at = datetime.now(timezone.utc).isoformat()
    connection = get_connection(platform)

    try:
        connection.execute("BEGIN IMMEDIATE")

        observation = connection.execute("""
            SELECT id, data_status
            FROM observations
            WHERE id = ?
              AND platform = ?
        """, (observation_id, platform)).fetchone()

        if observation is None:
            raise ValueError("Observation not found.")

        if observation["data_status"] == "test":
            raise ValueError(
                "Test observations can never be promoted to genuine."
            )

        if observation["data_status"] != "unverified":
            raise ValueError(
                "Only unverified observations can be promoted to genuine."
            )

        cursor = connection.execute("""
            UPDATE observations
            SET data_status = 'genuine',
                verified_at = ?,
                verified_by = ?,
                verification_method = ?,
                verification_notes = ?
            WHERE id = ?
              AND platform = ?
              AND data_status = 'unverified'
        """, (
            verified_at,
            verified_by,
            verification_method,
            verification_notes,
            observation_id,
            platform
        ))

        if cursor.rowcount != 1:
            raise ValueError(
                "Observation status changed. Please refresh and try again."
            )

        connection.execute("""
            INSERT INTO observation_status_history (
                observation_id,
                old_status,
                new_status,
                changed_at,
                changed_by,
                reason
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            observation_id,
            "unverified",
            "genuine",
            verified_at,
            verified_by,
            verification_notes
        ))

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
