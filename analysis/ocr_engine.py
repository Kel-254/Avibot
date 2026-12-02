import re
import shutil
from pathlib import Path

import pytesseract
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


# Locate Tesseract automatically on Windows or Linux.
tesseract_path = shutil.which("tesseract")

if tesseract_path:
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
else:
    windows_tesseract = Path(
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )

    if windows_tesseract.exists():
        pytesseract.pytesseract.tesseract_cmd = str(
            windows_tesseract
        )
    else:
        raise RuntimeError(
            "Tesseract OCR is not installed or cannot be located."
        )
BASE_DIR = Path(__file__).resolve().parent.parent

SUPPORTED_IMAGE_TYPES = {
    ".png", ".jpg", ".jpeg", ".bmp", ".webp"
}

# Approximate location of the large crash multiplier
# in the Betika Aviator screen.
CRASH_REGION = {
    "left": 0.12,
    "top": 0.35,
    "right": 0.90,
    "bottom": 0.48,
}

MULTIPLIER_PATTERN = re.compile(
    r"(\d{1,7}(?:[.,]\d{1,3})?)\s*[xX]"
)


def load_image(image_path):
    image_path = Path(image_path)

    if not image_path.exists():
        raise FileNotFoundError(
            f"Screenshot not found: {image_path}"
        )

    if image_path.suffix.lower() not in SUPPORTED_IMAGE_TYPES:
        raise ValueError("Unsupported screenshot format.")

    with Image.open(image_path) as original:
        return ImageOps.exif_transpose(
            original
        ).convert("RGB")


def crop_crash_region(image):
    width, height = image.size

    left = int(width * CRASH_REGION["left"])
    top = int(height * CRASH_REGION["top"])
    right = int(width * CRASH_REGION["right"])
    bottom = int(height * CRASH_REGION["bottom"])

    return image.crop((left, top, right, bottom))


def prepare_grayscale(image):
    image = ImageOps.grayscale(image)
    image = ImageEnhance.Contrast(image).enhance(2.5)
    image = ImageEnhance.Sharpness(image).enhance(2.5)
    image = image.filter(ImageFilter.SHARPEN)

    return image.resize(
        (image.width * 3, image.height * 3),
        Image.Resampling.LANCZOS
    )


def prepare_red_text(image):
    """
    Isolate strongly red pixels to make the large
    red crash multiplier easier to recognise.
    """
    pixels = image.load()
    output = Image.new("L", image.size, 0)
    output_pixels = output.load()

    for y in range(image.height):
        for x in range(image.width):
            red, green, blue = pixels[x, y]

            if (
                red > 100
                and red > green * 1.4
                and red > blue * 1.2
            ):
                output_pixels[x, y] = 255

    output = output.resize(
        (output.width * 3, output.height * 3),
        Image.Resampling.LANCZOS
    )

    return output


def run_ocr(image, psm=7):
    config = (
        f"--oem 3 --psm {psm} "
        "-c tessedit_char_whitelist=0123456789.xX,"
    )

    return pytesseract.image_to_string(
        image,
        config=config
    ).strip()


def get_ocr_confidence(image):
    config = (
        "--oem 3 --psm 7 "
        "-c tessedit_char_whitelist=0123456789.xX,"
    )

    data = pytesseract.image_to_data(
        image,
        config=config,
        output_type=pytesseract.Output.DICT
    )

    scores = []

    for confidence in data["conf"]:
        try:
            value = float(confidence)

            if value >= 0:
                scores.append(value)
        except (ValueError, TypeError):
            continue

    if not scores:
        return 0.0

    return round(sum(scores) / len(scores), 2)


def extract_multipliers(raw_text):
    if not raw_text:
        return []

    matches = MULTIPLIER_PATTERN.findall(raw_text)
    multipliers = []

    for match in matches:
        normalized = match.replace(",", ".")

        try:
            value = float(normalized)
        except ValueError:
            continue

        if 0.01 <= value <= 1_000_000:
            multipliers.append(value)

    return multipliers


def analyze_screenshot(image_path):
    image = load_image(image_path)

    # Focus on the large crash-result area.
    crash_crop = crop_crash_region(image)

    grayscale_image = prepare_grayscale(crash_crop)
    red_image = prepare_red_text(crash_crop)

    # Try colour-isolated OCR first.
    red_text = run_ocr(red_image, psm=7)

    # Also try enhanced grayscale OCR.
    gray_text = run_ocr(grayscale_image, psm=7)

    # Prefer the result containing a valid multiplier.
    red_candidates = extract_multipliers(red_text)
    gray_candidates = extract_multipliers(gray_text)

    if red_candidates:
        raw_text = red_text
        multipliers = red_candidates
        confidence = get_ocr_confidence(red_image)
        method = "red_text"
    else:
        raw_text = gray_text
        multipliers = gray_candidates
        confidence = get_ocr_confidence(grayscale_image)
        method = "grayscale"

    return {
        "success": True,
        "image_path": str(image_path),
        "raw_text": raw_text,
        "multipliers": multipliers,
        "candidate_count": len(multipliers),
        "ocr_confidence": confidence,
        "ocr_method": method,
        "requires_verification": True
    }


if __name__ == "__main__":
    test_image = (
        BASE_DIR / "data" / "live" / "redmi_test.png"
    )

    if test_image.exists():
        result = analyze_screenshot(test_image)

        print("\nBETIKA CRASH OCR ANALYSIS")
        print("-" * 45)

        print("Extracted crash-area text:")
        print(result["raw_text"])

        print("\nCrash multiplier candidates:")

        if result["multipliers"]:
            for multiplier in result["multipliers"]:
                print(f"{multiplier:.2f}x")
        else:
            print("No multiplier detected.")

        print(
            f"\nOCR confidence: "
            f"{result['ocr_confidence']}%"
        )

        print(f"OCR method: {result['ocr_method']}")
        print("\nHuman verification required.")

    else:
        print("Test screenshot not found:")
        print(test_image)
