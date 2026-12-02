
from flask import Blueprint, render_template, request, session
import sqlite3
from pathlib import Path
from statistics import mean, median
from analysis.statistics_engine import (
    get_rolling_analysis,
    get_multiplier_distribution_analysis
)
from analysis.observation_store import (
    save_observation,
    save_bulk_observations,
    get_recent_observations,
    get_ocr_observation_history,
    get_observation_summary,
    verify_observation
)

from werkzeug.utils import secure_filename

from analysis.ocr_engine import (
    analyze_screenshot,
    SUPPORTED_IMAGE_TYPES
)

main = Blueprint("main", __name__)

# Historical database location
BASE_DIR = Path(__file__).resolve().parent.parent
HISTORICAL_DB = BASE_DIR / "data" / "historical" / "aviator_history.db"


def get_historical_analysis():
    """Retrieve historical statistics without modifying the database."""

    if not HISTORICAL_DB.exists():
        return {
            "available": False,
            "message": "Historical database not found."
        }

    conn = sqlite3.connect(HISTORICAL_DB)
    conn.row_factory = sqlite3.Row

    try:
        cursor = conn.cursor()

        # Overall statistics
        cursor.execute("""
            SELECT
                COUNT(*) AS total,
                AVG(multiplier) AS average,
                MAX(multiplier) AS highest
            FROM historical_rounds
        """)

        overall = cursor.fetchone()

        # Platform statistics
        cursor.execute("""
            SELECT
                app,
                COUNT(*) AS total,
                AVG(multiplier) AS average,
                MAX(multiplier) AS highest,
                SUM(CASE WHEN multiplier >= 2 THEN 1 ELSE 0 END) AS above_2,
                SUM(CASE WHEN multiplier >= 5 THEN 1 ELSE 0 END) AS above_5,
                SUM(CASE WHEN multiplier >= 10 THEN 1 ELSE 0 END) AS above_10
            FROM historical_rounds
            GROUP BY app
            ORDER BY app
        """)

        platforms = [dict(row) for row in cursor.fetchall()]


        # Daily historical trends
        cursor.execute("""
            SELECT
                DATE(created_at) AS day,
                app,
                COUNT(*) AS rounds,
                AVG(multiplier) AS average,
                SUM(CASE WHEN multiplier >= 2 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS above_2,
                SUM(CASE WHEN multiplier >= 5 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS above_5,
                SUM(CASE WHEN multiplier >= 10 THEN 1 ELSE 0 END) * 100.0 / COUNT(*) AS above_10
            FROM historical_rounds
            GROUP BY DATE(created_at), app
            ORDER BY day ASC, app ASC
        """)

        daily_trends = [dict(row) for row in cursor.fetchall()]

        # Prepare chart data for the daily average multiplier
        chart_labels = sorted({
            row["day"] for row in daily_trends
        })

        chart_platforms = sorted({
            row["app"] for row in daily_trends
        })

        chart_lookup = {
            (row["day"], row["app"]): round(row["average"] or 0, 2)
            for row in daily_trends
        }

        daily_chart = {
            "labels": chart_labels,
            "datasets": [
                {
                    "label": platform,
                    "data": [
                        chart_lookup.get((day, platform))
                        for day in chart_labels
                    ]
                }
                for platform in chart_platforms
            ]
        }

        # Date coverage
        cursor.execute("""
            SELECT
                MIN(created_at) AS first_record,
                MAX(created_at) AS last_record
            FROM historical_rounds
        """)

        coverage = dict(cursor.fetchone())

        return {
            "available": True,
            "overall": dict(overall),
            "platforms": platforms,
            "daily_trends": daily_trends,
            "daily_chart": daily_chart,
            "coverage": coverage
        }

    finally:
        conn.close()


def get_prediction_baseline():
    """Calculate historical threshold frequencies for the Prediction Engine."""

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
            SELECT
                COUNT(*) AS total,
                MIN(created_at) AS first_record,
                MAX(created_at) AS last_record,

                SUM(CASE WHEN multiplier >= 1.5 THEN 1 ELSE 0 END) AS above_1_5,
                SUM(CASE WHEN multiplier >= 2 THEN 1 ELSE 0 END) AS above_2,
                SUM(CASE WHEN multiplier >= 3 THEN 1 ELSE 0 END) AS above_3,
                SUM(CASE WHEN multiplier >= 5 THEN 1 ELSE 0 END) AS above_5,
                SUM(CASE WHEN multiplier >= 10 THEN 1 ELSE 0 END) AS above_10

            FROM historical_rounds
        """)

        row = cursor.fetchone()
        total = row["total"] or 0

        thresholds = {
            "1.5x": row["above_1_5"] or 0,
            "2x": row["above_2"] or 0,
            "3x": row["above_3"] or 0,
            "5x": row["above_5"] or 0,
            "10x": row["above_10"] or 0
        }

        results = {}

        for threshold, count in thresholds.items():
            results[threshold] = {
                "count": count,
                "percentage": round((count / total) * 100, 2)
                if total else 0
            }

        return {
            "available": True,
            "total": total,
            "thresholds": results,
            "first_record": row["first_record"],
            "last_record": row["last_record"]
        }

    finally:
        conn.close()


def get_baseline_validation():
    """Evaluate historical threshold estimates against later unseen rounds."""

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
            SELECT app, created_at, id, multiplier
            FROM historical_rounds
            ORDER BY created_at ASC, id ASC
        """)

        rows = cursor.fetchall()
        total = len(rows)

        if total < 10:
            return {
                "available": False,
                "message": "Not enough historical rounds for validation."
            }

        # Keep the earlier 80% separate from the later 20%.
        split_index = int(total * 0.80)

        training_rows = rows[:split_index]
        testing_rows = rows[split_index:]

        thresholds = {
            "2x": 2,
            "5x": 5,
            "10x": 10
        }

        def evaluate_group(training, testing):
            results = {}

            for label, threshold in thresholds.items():

                training_hits = sum(
                    1 for row in training
                    if float(row["multiplier"]) >= threshold
                )

                testing_hits = sum(
                    1 for row in testing
                    if float(row["multiplier"]) >= threshold
                )

                training_count = len(training)
                testing_count = len(testing)

                estimated_probability = (
                    training_hits / training_count
                    if training_count else 0
                )

                observed_probability = (
                    testing_hits / testing_count
                    if testing_count else 0
                )

                absolute_error = abs(
                    estimated_probability - observed_probability
                ) * 100

                # Brier score for a constant historical probability.
                brier_score = (
                    (
                        training_count and
                        (
                            (testing_count - testing_hits)
                            * estimated_probability ** 2
                            +
                            testing_hits
                            * (1 - estimated_probability) ** 2
                        ) / testing_count
                    )
                    if testing_count else None
                )

                results[label] = {
                    "training_frequency": round(
                        estimated_probability * 100, 2
                    ),
                    "testing_frequency": round(
                        observed_probability * 100, 2
                    ),
                    "absolute_error_pp": round(
                        absolute_error, 2
                    ),
                    "brier_score": round(brier_score, 4)
                    if brier_score is not None else None
                }

            return results

        # Overall evaluation.
        overall = evaluate_group(
            training_rows,
            testing_rows
        )

        # Platform-specific evaluation using the same chronological split.
        training_by_platform = {}
        testing_by_platform = {}

        for row in training_rows:
            training_by_platform.setdefault(
                row["app"], []
            ).append(row)

        for row in testing_rows:
            testing_by_platform.setdefault(
                row["app"], []
            ).append(row)

        platform_results = {}

        for platform in sorted(
            set(training_by_platform) | set(testing_by_platform)
        ):
            platform_training = training_by_platform.get(
                platform, []
            )
            platform_testing = testing_by_platform.get(
                platform, []
            )

            if not platform_training or not platform_testing:
                continue

            platform_results[platform] = {
                "training_rounds": len(platform_training),
                "testing_rounds": len(platform_testing),
                "thresholds": evaluate_group(
                    platform_training,
                    platform_testing
                )
            }

        return {
            "available": True,
            "method": "Chronological 80/20 split",
            "total_rounds": total,
            "training_rounds": len(training_rows),
            "testing_rounds": len(testing_rows),
            "training_end": training_rows[-1]["created_at"],
            "testing_start": testing_rows[0]["created_at"],
            "overall": overall,
            "platforms": platform_results
        }

    finally:
        conn.close()



def get_statistical_features():
    """Extract descriptive statistical features from historical rounds."""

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
            SELECT app, multiplier
            FROM historical_rounds
            ORDER BY app ASC, created_at ASC, id ASC
        """)

        rows = cursor.fetchall()

        if not rows:
            return {
                "available": False,
                "message": "No historical rounds found."
            }

        platform_data = {}

        for row in rows:
            platform = row["app"]

            if platform not in platform_data:
                platform_data[platform] = []

            platform_data[platform].append(float(row["multiplier"]))

        def percentile(values, percentage):
            ordered = sorted(values)

            if not ordered:
                return 0

            position = (len(ordered) - 1) * percentage / 100
            lower = int(position)
            upper = min(lower + 1, len(ordered) - 1)

            fraction = position - lower

            result = (
                ordered[lower] * (1 - fraction)
                + ordered[upper] * fraction
            )

            return round(result, 2)

        def longest_streak(values, condition):
            longest = 0
            current = 0

            for value in values:
                if condition(value):
                    current += 1
                    longest = max(longest, current)
                else:
                    current = 0

            return longest

        def threshold_percentage(values, threshold):
            if not values:
                return 0

            qualifying = sum(
                1 for value in values if value >= threshold
            )

            return round(qualifying / len(values) * 100, 2)

        platform_features = {}

        for platform, values in platform_data.items():

            total = len(values)

            recent_100 = values[-100:]
            recent_500 = values[-500:]

            platform_features[platform] = {
                "total_rounds": total,

                "average": round(
                    sum(values) / total, 2
                ),

                "median": round(
                    percentile(values, 50), 2
                ),

                "percentiles": {
                    "25": percentile(values, 25),
                    "75": percentile(values, 75),
                    "90": percentile(values, 90),
                    "99": percentile(values, 99)
                },

                "thresholds": {
                    "2x": threshold_percentage(values, 2),
                    "5x": threshold_percentage(values, 5),
                    "10x": threshold_percentage(values, 10)
                },

                "sequences": {
                    "longest_below_2x": longest_streak(
                        values,
                        lambda value: value < 2
                    ),

                    "longest_at_least_5x": longest_streak(
                        values,
                        lambda value: value >= 5
                    )
                },

                "recent_100": {
                    "2x": threshold_percentage(recent_100, 2),
                    "5x": threshold_percentage(recent_100, 5),
                    "10x": threshold_percentage(recent_100, 10)
                },

                "recent_500": {
                    "2x": threshold_percentage(recent_500, 2),
                    "5x": threshold_percentage(recent_500, 5),
                    "10x": threshold_percentage(recent_500, 10)
                }
            }

        return {
            "available": True,
            "total_rounds": len(rows),
            "platforms": platform_features
        }

    finally:
        conn.close()


# MAIN DASHBOARD
@main.route("/")
def index():
    return render_template("index.html")


# STATISTICAL ANALYSIS
@main.route("/analysis")
def analysis():
    historical = get_historical_analysis()

    return render_template(
        "analysis.html",
        historical=historical
    )


# PREDICTION ENGINE
@main.route("/prediction")
def prediction():
    baseline = get_prediction_baseline()
    features = get_statistical_features()
    validation = get_baseline_validation()
    rolling = get_rolling_analysis()
    distribution = get_multiplier_distribution_analysis()

    return render_template(
        "prediction.html",
        page_name="Prediction Engine",
        baseline=baseline,
        features=features,
        validation=validation,
        rolling=rolling,
        distribution=distribution
    )


# MODEL EVALUATION
@main.route("/model-evaluation")
def model_evaluation():
    validation = get_baseline_validation()

    return render_template(
        "evaluation.html",
        page_name="Model Evaluation",
        validation=validation
    )


# GAME HISTORY
@main.route("/history")
def history():
    return render_template("history.html")


# LIVE OBSERVATION
@main.route("/observation", methods=["GET", "POST"])
def observation():
    message = None
    message_type = None
    bulk_text = ""

    # Keep the two platforms' observations separate.
    platform = request.values.get("platform", "1XBET").strip().upper()

    if platform not in ("1XBET", "BETIKA"):
        platform = "1XBET"
        message = "Invalid platform selected. 1XBET is selected."
        message_type = "error"

    if request.method == "POST":
        entry_mode = request.form.get("entry_mode", "individual")

        # VERIFY AN OBSERVATION
        if entry_mode == "verify":
            try:
                observation_id = request.form.get(
                    "observation_id", type=int
                )

                verified_by = request.form.get(
                    "verified_by", ""
                ).strip()

                verification_method = request.form.get(
                    "verification_method", ""
                ).strip()

                verification_notes = request.form.get(
                    "verification_notes", ""
                ).strip()

                if not observation_id:
                    raise ValueError("Select a valid observation.")

                verify_observation(
                    observation_id=observation_id,
                    verified_by=verified_by,
                    verification_method=verification_method,
                    verification_notes=verification_notes or None,
                    platform=platform
                )

                message = (
                    f"Observation #{observation_id} "
                    "successfully verified as genuine."
                )
                message_type = "success"

            except (ValueError, TypeError) as error:
                message = str(error)
                message_type = "error"

        # BULK OBSERVATION ENTRY
        elif entry_mode == "bulk":
            bulk_text = request.form.get(
                "bulk_observations", ""
            ).strip()

            try:
                entries = []

                for line_number, line in enumerate(
                    bulk_text.splitlines(), start=1
                ):
                    line = line.strip()

                    if not line:
                        continue

                    parts = [
                        part.strip()
                        for part in line.split(",", 1)
                    ]

                    entry = {
                        "multiplier": parts[0]
                    }

                    if len(parts) == 2 and parts[1]:
                        entry["captured_at"] = parts[1]

                    entries.append(entry)

                if not entries:
                    raise ValueError(
                        "Enter at least one multiplier."
                    )

                saved_count = save_bulk_observations(
                    entries,
                    platform=platform
                )

                message = (
                    f"{saved_count} observations saved successfully "
                    f"under {platform}."
                )
                message_type = "success"
                bulk_text = ""

            except (ValueError, TypeError) as error:
                message = str(error)
                message_type = "error"

        # INDIVIDUAL OBSERVATION ENTRY
        else:
            multiplier = request.form.get(
                "multiplier", ""
            ).strip()

            try:
                observation_id = save_observation(
                    multiplier=multiplier,
                    capture_method="manual",
                    entry_mode="individual",
                    raw_text="Manually entered observation",
                    platform=platform
                )

                message = (
                    f"Observation saved successfully under {platform}. "
                    f"Record ID: {observation_id}"
                )
                message_type = "success"

            except (ValueError, TypeError) as error:
                message = str(error)
                message_type = "error"

    summary = get_observation_summary(platform=platform)

    recent_observations = get_recent_observations(
        limit=20,
        platform=platform
    )

    ocr_page = request.args.get("ocr_page", 1, type=int)
    start_date = request.args.get("start_date", "").strip()
    end_date = request.args.get("end_date", "").strip()

    try:
        ocr_history = get_ocr_observation_history(
            platform=platform,
            page=ocr_page,
            per_page=10,
            start_date=start_date or None,
            end_date=end_date or None
        )
    except ValueError as error:
        message = str(error)
        message_type = "error"

        ocr_history = get_ocr_observation_history(
            platform=platform,
            page=1,
            per_page=10
        )

    return render_template(
        "observation.html",
        page_name="Live Observation",
        summary=summary,
        observations=recent_observations,
        ocr_history=ocr_history,
        message=message,
        message_type=message_type,
        bulk_text=bulk_text,
        selected_platform=platform,
    )

# OCR SCREENSHOT ANALYSIS
@main.route("/observation/ocr", methods=["POST"])
def observation_ocr():
    platform = request.form.get(
        "platform", "1XBET"
    ).strip().upper()

    if platform not in ("1XBET", "BETIKA"):
        platform = "1XBET"

    uploaded_file = request.files.get("screenshot")

    if not uploaded_file or not uploaded_file.filename:
        message = "Please select a screenshot."
        message_type = "error"
        result = None

    else:
        extension = Path(uploaded_file.filename).suffix.lower()

        if extension not in SUPPORTED_IMAGE_TYPES:
            message = "Unsupported image format."
            message_type = "error"
            result = None

        else:
            upload_folder = (
                BASE_DIR / "data" / "live" / "uploads"
            )
            upload_folder.mkdir(parents=True, exist_ok=True)

            import uuid

            filename = f"{uuid.uuid4().hex}{extension}"
            image_path = upload_folder / filename

            try:
                uploaded_file.save(image_path)

                if image_path.stat().st_size > 5 * 1024 * 1024:
                    image_path.unlink(missing_ok=True)
                    raise ValueError(
                        "Screenshot must not exceed 5 MB."
                    )

                result = analyze_screenshot(image_path)

                # Keep candidates for explicit user approval.
                session["ocr_candidates"] = (
                    result["multipliers"]
                )
                session["ocr_platform"] = platform
                session["ocr_raw_text"] = result["raw_text"]
                session["ocr_confidence"] = (
                    result["ocr_confidence"]
                )

                message = (
                    "OCR analysis completed. Review each candidate "
                    "before saving it."
                )
                message_type = "success"

            except Exception as error:
                session.pop("ocr_candidates", None)
                session.pop("ocr_platform", None)
                session.pop("ocr_raw_text", None)
                session.pop("ocr_confidence", None)

                result = None
                message = f"OCR analysis failed: {error}"
                message_type = "error"

    return render_template(
        "observation.html",
        page_name="Live Observation",
        summary=get_observation_summary(platform=platform),
        observations=get_recent_observations(
            limit=20,
            platform=platform
        ),
        ocr_history=get_ocr_observation_history(
            platform=platform,
            page=1,
            per_page=10
        ),
        selected_platform=platform,
        message=message,
        message_type=message_type,
        bulk_text="",
        ocr_result=result
    )

# APPROVE OCR OBSERVATION
@main.route("/observation/ocr/approve", methods=["POST"])
def approve_ocr_observation():
    platform = request.form.get(
        "platform", ""
    ).strip().upper()

    if platform not in ("1XBET", "BETIKA"):
        platform = "1XBET"

    candidates = session.get("ocr_candidates", [])
    saved_platform = session.get("ocr_platform")

    message = ""
    message_type = "error"

    if platform != saved_platform or not candidates:
        message = (
            "OCR approval expired or platform mismatch. "
            "Please analyse the screenshot again."
        )

    else:
        try:
            candidate_index = int(
                request.form.get("candidate_index", "")
            )

            if not 0 <= candidate_index < len(candidates):
                raise ValueError("Invalid OCR candidate.")

            multiplier = float(candidates[candidate_index])

            # Retrieve OCR confidence stored during screenshot analysis.
            confidence_percent = float(
                session.get("ocr_confidence", 0)
            )

            if not 0 <= confidence_percent <= 100:
                raise ValueError("Invalid OCR confidence score.")

            if confidence_percent <= 0:
                raise ValueError(
                    "OCR confidence is unavailable. "
                    "Please analyse the screenshot again."
                )

            # Convert percentage to decimal for database storage.
            confidence_decimal = confidence_percent / 100

            raw_text = (
                f"OCR approved. "
                f"Recognised text: "
                f"{session.get('ocr_raw_text', '')}. "
                f"OCR confidence: {confidence_percent}%"
            )

            observation_id = save_observation(
                multiplier=multiplier,
                capture_method="ocr",
                ocr_confidence=confidence_decimal,
                entry_mode="ocr",
                raw_text=raw_text,
                platform=platform
            )

            # Remove the approved candidate.
            candidates.pop(candidate_index)
            session["ocr_candidates"] = candidates
            session.modified = True

            if not candidates:
                session.pop("ocr_candidates", None)
                session.pop("ocr_platform", None)
                session.pop("ocr_raw_text", None)
                session.pop("ocr_confidence", None)
                session.modified = True

            message = (
                f"OCR multiplier {multiplier:.2f}x saved successfully "
                f"under {platform}. Record ID: {observation_id}. "
                f"Status: UNVERIFIED."
            )

            message_type = "success"

        except (ValueError, TypeError) as error:
            message = str(error)

    remaining_candidates = session.get("ocr_candidates", [])

    ocr_result = None

    if remaining_candidates:
        ocr_result = {
            "success": True,
            "multipliers": remaining_candidates,
            "candidate_count": len(remaining_candidates),
            "ocr_confidence": session.get(
                "ocr_confidence", 0
            ),
            "ocr_method": "previous_analysis",
            "raw_text": session.get("ocr_raw_text", ""),
            "requires_verification": True
        }

    return render_template(
        "observation.html",
        page_name="Live Observation",
        summary=get_observation_summary(platform=platform),
        observations=get_recent_observations(
            limit=20,
            platform=platform
        ),
        ocr_history=get_ocr_observation_history(
            platform=platform,
            page=1,
            per_page=10
       ),
        selected_platform=platform,
        message=message,
        message_type=message_type,
        bulk_text="",
        ocr_result=ocr_result
    )


# RISK MANAGEMENT
@main.route("/risk")
def risk():
    return render_template("risk.html")


# SETTINGS
@main.route("/settings")
def settings():
    return render_template("settings.html")
