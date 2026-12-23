import os
import re
from collections import Counter
from pathlib import Path

import cv2
import pytest

from app.text_detector import get_ocr, preprocess_book_roi
from app.text_utils import light_clean_ocr_text, normalize_ocr_text


ROOT = Path(__file__).resolve().parents[1]
SAMPLE_IMAGE = ROOT / "tests" / "fixtures" / "ocr_quality" / "shelf_sample.jpg"
PADDLE_CACHE_HOME = Path(
    os.environ.get("PADDLE_PDX_CACHE_HOME", Path.home() / ".paddlex")
).expanduser()
OCR_MODEL_DIRS = (
    "PP-OCRv5_server_det",
    "en_PP-OCRv5_mobile_rec",
)

REFERENCE_REGIONS = (
    {
        "box": (300, 625, 2230, 890),
        "text": "Lynsey Addario It's What I Do A Photographer's Life of Love and War",
    },
    {
        "box": (0, 800, 270, 3000),
        "text": "Finnegan William Barbarian Days A Surfing Life",
    },
)


def _tokens(text):
    return re.findall(r"[a-z0-9]+", text.casefold())


def _token_f1(actual, expected):
    actual_tokens = Counter(_tokens(actual))
    expected_tokens = Counter(_tokens(expected))
    correct = sum((actual_tokens & expected_tokens).values())
    if not actual_tokens or not expected_tokens:
        return 0.0
    precision = correct / sum(actual_tokens.values())
    recall = correct / sum(expected_tokens.values())
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def test_preprocessing_and_cleanup_preserve_text_on_sample_shelf_regions():
    """Run on the bundled sample when PaddleOCR's models are already cached."""
    if not SAMPLE_IMAGE.is_file():
        pytest.fail(f"Bundled OCR quality fixture is missing: {SAMPLE_IMAGE}")
    model_cache = PADDLE_CACHE_HOME / "official_models"
    if not all((model_cache / model_dir).is_dir() for model_dir in OCR_MODEL_DIRS):
        pytest.skip(
            "PaddleOCR models are not cached; avoiding model downloads in tests"
        )

    image = cv2.imread(str(SAMPLE_IMAGE))
    assert image is not None, f"Could not read sample image: {SAMPLE_IMAGE}"
    assert image.shape[:2] == (
        3024,
        4032,
    ), "Reference boxes are calibrated for the 3024x4032 shelf fixture"

    raw_rois = []
    processed_rois = []
    for region in REFERENCE_REGIONS:
        x1, y1, x2, y2 = region["box"]
        raw_rois.append(image[y1:y2, x1:x2])
        processed_rois.append(preprocess_book_roi(image, region["box"]))

    ocr = get_ocr()
    raw_results = ocr.predict(raw_rois)
    processed_results = ocr.predict(processed_rois)

    assert len(raw_results) == len(REFERENCE_REGIONS)
    assert len(processed_results) == len(REFERENCE_REGIONS)

    for region, raw_result, processed_result in zip(
        REFERENCE_REGIONS, raw_results, processed_results
    ):
        raw_text = normalize_ocr_text(" ".join(raw_result.get("rec_texts", [])))
        processed_text = normalize_ocr_text(
            " ".join(processed_result.get("rec_texts", []))
        )

        processed_score = _token_f1(processed_text, region["text"])
        raw_score = _token_f1(raw_text, region["text"])
        assert processed_score >= 0.85, (
            f"Preprocessed OCR missed too much reference text: "
            f"{processed_text!r} (score={processed_score:.2f})"
        )
        assert processed_score >= raw_score - 0.05, (
            f"Preprocessing regressed OCR quality: raw={raw_text!r}, "
            f"processed={processed_text!r}"
        )

        inference_text = light_clean_ocr_text(
            f"{processed_text} || ISBN 978-0000000000 REVIEW: 4.5"
        )
        inference_tokens = set(_tokens(inference_text))
        assert set(_tokens(region["text"])).issubset(inference_tokens)
        assert {"isbn", "978", "0000000000", "review", "4", "5"} <= inference_tokens
