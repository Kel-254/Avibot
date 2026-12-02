
import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent

HISTORICAL_DB = (
    BASE_DIR / "data" / "historical" / "aviator_history.db"
)


def get_rolling_analysis():
    """
    Analyse the latest 50, 100 and 500 recorded rounds.

    Results are calculated overall and separately for each platform.
    """

    if not HISTORICAL_DB.exists():
        return {
            "available": False,
            "message": "Historical database not found."
        }

    conn = sqlite3.connect(HISTORICAL_DB)
    conn.row_factory = sqlite3.Row

    try:
        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT app
            FROM historical_rounds
            ORDER BY app
        """)

        platforms = [
            row["app"] for row in cursor.fetchall()
        ]

        windows = [50, 100, 500]
        thresholds = [2, 5, 10]

        def calculate_frequency(platform=None, limit=None):

            if platform is None:
                query = """
                    SELECT multiplier
                    FROM historical_rounds
                    ORDER BY created_at DESC, id DESC
                """
                params = ()
            else:
                query = """
                    SELECT multiplier
                    FROM historical_rounds
                    WHERE app = ?
                    ORDER BY created_at DESC, id DESC
                """
                params = (platform,)

            if limit is not None:
                query += " LIMIT ?"
                params += (limit,)

            cursor.execute(query, params)

            values = [
                float(row["multiplier"])
                for row in cursor.fetchall()
            ]

            total = len(values)
            results = {}

            for threshold in thresholds:

                count = sum(
                    1 for value in values
                    if value >= threshold
                )

                results[f"{threshold}x"] = {
                    "count": count,
                    "percentage": round(
                        (count / total) * 100, 2
                    ) if total else 0
                }

            return {
                "rounds": total,
                "thresholds": results
            }

        analysis = {
            "overall": {},
            "platforms": {}
        }

        for window in windows:
            analysis["overall"][window] = (
                calculate_frequency(limit=window)
            )

        # Complete historical dataset
        analysis["overall"]["all_time"] = calculate_frequency()

        for platform in platforms:

            analysis["platforms"][platform] = {}

            for window in windows:
                analysis["platforms"][platform][window] = (
                    calculate_frequency(
                        platform=platform,
                        limit=window
                    )
                )

            # Complete historical dataset for each platform
            analysis["platforms"][platform]["all_time"] = (
                calculate_frequency(platform=platform)
            )

        return {
            "available": True,
            "windows": windows,
            "analysis": analysis
        }

    finally:
        conn.close()


def get_multiplier_distribution_analysis():
    """
    Analyse actual multiplier distributions:
    - Individual multiplier values, rounded to 2 decimal places
    - Defined multiplier ranges
    - Latest 50, 100 and 500 rounds
    - Complete historical dataset
    - Overall and individual platform results
    """

    if not HISTORICAL_DB.exists():
        return {
            "available": False,
            "message": "Historical database not found."
        }

    conn = sqlite3.connect(HISTORICAL_DB)

    windows = [50, 100, 500]

    range_definitions = [
        ("Below 1.00x", 0, 1),
        ("1.00x–1.49x", 1, 1.5),
        ("1.50x–1.99x", 1.5, 2),
        ("2.00x–4.99x", 2, 5),
        ("5.00x–9.99x", 5, 10),
        ("10.00x–19.99x", 10, 20),
        ("20.00x–49.99x", 20, 50),
        ("50.00x–99.99x", 50, 100),
        ("100x and above", 100, None)
    ]

    def analyse_scope(platform=None, limit=None):

        conditions = ""
        params = []

        if platform is not None:
            conditions = "WHERE app = ?"
            params.append(platform)

        query = f"""
            SELECT multiplier, created_at, id
            FROM historical_rounds
            {conditions}
        """

        if limit is not None:
            query = f"""
                SELECT multiplier, created_at, id
                FROM (
                    {query}
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                )
            """
            params.append(limit)

        cursor = conn.cursor()

        # Count multipliers in each range
        range_cases = """
            CASE
                WHEN multiplier < 1 THEN 'Below 1.00x'
                WHEN multiplier < 1.5 THEN '1.00x–1.49x'
                WHEN multiplier < 2 THEN '1.50x–1.99x'
                WHEN multiplier < 5 THEN '2.00x–4.99x'
                WHEN multiplier < 10 THEN '5.00x–9.99x'
                WHEN multiplier < 20 THEN '10.00x–19.99x'
                WHEN multiplier < 50 THEN '20.00x–49.99x'
                WHEN multiplier < 100 THEN '50.00x–99.99x'
                ELSE '100x and above'
            END
        """

        cursor.execute(
            f"""
            SELECT {range_cases} AS multiplier_range,
                   COUNT(*) AS total
            FROM ({query})
            GROUP BY multiplier_range
            """,
            params
        )

        range_counts = {
            row[0]: row[1]
            for row in cursor.fetchall()
        }

        total_rounds = sum(range_counts.values())

        ranges = []

        for label, lower, upper in range_definitions:

            count = range_counts.get(label, 0)

            ranges.append({
                "label": label,
                "count": count,
                "percentage": round(
                    count / total_rounds * 100, 2
                ) if total_rounds else 0
            })

        # Find the most frequently recorded values.
        # Values are grouped after rounding to 2 decimal places.
        cursor.execute(
            f"""
            SELECT ROUND(multiplier, 2) AS exact_value,
                   COUNT(*) AS frequency
            FROM ({query})
            GROUP BY ROUND(multiplier, 2)
            ORDER BY frequency DESC, exact_value ASC
            LIMIT 20
            """,
            params
        )

        top_values = []

        for row in cursor.fetchall():

            count = row[1]

            top_values.append({
                "multiplier": round(float(row[0]), 2),
                "count": count,
                "percentage": round(
                    count / total_rounds * 100, 2
                ) if total_rounds else 0
            })

        return {
            "rounds": total_rounds,
            "ranges": ranges,
            "top_values": top_values
        }

    try:

        cursor = conn.cursor()

        cursor.execute("""
            SELECT DISTINCT app
            FROM historical_rounds
            ORDER BY app
        """)

        platforms = [row[0] for row in cursor.fetchall()]

        analysis = {
            "overall": {
                "all_time": analyse_scope()
            },
            "platforms": {}
        }

        for window in windows:
            analysis["overall"][window] = analyse_scope(
                limit=window
            )

        for platform in platforms:

            analysis["platforms"][platform] = {
                "all_time": analyse_scope(platform=platform)
            }

            for window in windows:
                analysis["platforms"][platform][window] = (
                    analyse_scope(
                        platform=platform,
                        limit=window
                    )
                )

        return {
            "available": True,
            "windows": windows,
            "analysis": analysis
        }

    finally:
        conn.close()
