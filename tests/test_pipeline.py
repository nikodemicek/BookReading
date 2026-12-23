import os
import sys

import numpy as np
from loguru import logger

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.pipeline import (
    BookMatcher,
    ProcessingResult,
    ShelfProcessingPipeline,
)
from app.object_detector import (
    refine_book_box,
    resolve_overlapping_book_boxes,
)
import app.object_detector as object_detector
from app.text_detector import normalize_ocr_text, enhance_roi_contrast, light_clean_ocr_text, preprocess_book_roi
from app.book_search import listify_json_string


class FakeImageLoader:
    def load(self, file_key, bucket_name):
        return {"file_key": file_key, "bucket_name": bucket_name}


class FakeDetector:
    def detect(self, image):
        return [
            [10, 20, 100, 200],
            [110, 20, 210, 200],
        ]


class FakeOCRService:
    def extract(self, image, region):
        if region == [10, 20, 100, 200]:
            return "Clean Code"
        return "The Pragmatic Programmer"


class FakeMatcher:
    def match(self, ocr_results):
        return [{"title": ocr_results[0]["text"], "source": "matcher"}]


class FakeMetadataEnricher:
    def enrich(self, candidates):
        return candidates


class FakeOCRServiceWithFailure:
    def extract(self, image, region):
        if region == [10, 20, 100, 200]:
            return "Clean Code"
        raise ValueError("OCR failed for second ROI")


class FakeBatchOCRService:
    def extract_all(self, image, regions):
        return ["Clean Code", "The Pragmatic Programmer"]

    def extract(self, image, region):
        raise AssertionError("Batch results should be used")


class FakeBatchOCRServiceWithFailure(FakeOCRServiceWithFailure):
    def extract_all(self, image, regions):
        raise RuntimeError("batch inference failed")


class FakeDetectorNoBooks:
    def detect(self, image):
        return []


def test_pipeline_tracks_stage_history_and_returns_completed_result():
    pipeline = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeOCRService(),
        matcher=FakeMatcher(),
        metadata_enricher=FakeMetadataEnricher(),
    )

    result = pipeline.process("demo.jpg", "demo-bucket", "job-123")

    assert isinstance(result, ProcessingResult)
    assert result.job_id == "job-123"
    assert result.status == "completed"
    assert "downloading" in result.stage_history
    assert "detecting" in result.stage_history
    assert "ocr" in result.stage_history
    assert "matching" in result.stage_history
    assert result.matched_books[0]["title"] == "Clean Code"
    assert set(result.stage_timings) == {
        "downloading",
        "detecting",
        "ocr",
        "matching",
        "enriching",
    }
    assert result.stage_statuses == {
        "downloading": "completed",
        "detecting": "completed",
        "ocr": "completed",
        "matching": "completed",
        "enriching": "completed",
    }
    assert all(duration >= 0 for duration in result.stage_timings.values())
    assert result.to_dict()["stage_timings"] == result.stage_timings


def test_pipeline_records_and_logs_timing_when_a_stage_fails():
    class FailingImageLoader:
        def load(self, file_key, bucket_name):
            raise RuntimeError("download failed")

    pipeline = ShelfProcessingPipeline(image_loader=FailingImageLoader())
    logs = []
    sink_id = logger.add(lambda message: logs.append(str(message)), level="INFO")

    try:
        result = pipeline.process("demo.jpg", "demo-bucket", "job-failed")
    finally:
        logger.remove(sink_id)

    assert result.status == "failed"
    assert set(result.stage_timings) == {"downloading"}
    assert result.stage_statuses["downloading"] == "failed"
    assert any(
        "job_id=job-failed stage=downloading duration_seconds=" in message
        for message in logs
    )


def test_detector_model_load_is_lazy_cached_and_uses_configured_model_dir(monkeypatch):
    created = []

    class FakeYOLO:
        def __init__(self, model_path):
            created.append(model_path)

    monkeypatch.setattr(object_detector, "YOLO", FakeYOLO)
    monkeypatch.setenv("YOLO_MODEL", "11s")
    monkeypatch.setenv("YOLO_MODEL_DIR", "C:\\model-cache")
    object_detector.get_model.cache_clear()
    try:
        first_model = object_detector.get_model()
        second_model = object_detector.get_model()
    finally:
        object_detector.get_model.cache_clear()

    assert first_model is second_model
    assert created == [os.path.join("C:\\model-cache", "yolo11s.pt")]


def test_pipeline_uses_batch_ocr_results_in_region_order():
    pipeline = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeBatchOCRService(),
        matcher=FakeMatcher(),
        metadata_enricher=FakeMetadataEnricher(),
    )

    result = pipeline.process("demo.jpg", "demo-bucket")

    assert [item["text"] for item in result.ocr_results] == [
        "Clean Code",
        "The Pragmatic Programmer",
    ]
    assert all(item["status"] == "success" for item in result.ocr_results)


def test_pipeline_retries_regions_individually_after_batch_ocr_failure():
    pipeline = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeBatchOCRServiceWithFailure(),
        matcher=FakeMatcher(),
        metadata_enricher=FakeMetadataEnricher(),
    )

    result = pipeline.process("demo.jpg", "demo-bucket")

    assert [item["text"] for item in result.ocr_results] == ["Clean Code", ""]
    assert result.ocr_results[0]["status"] == "success"
    assert result.ocr_results[1]["status"] == "failed"
    assert any("OCR failed for second ROI" in error for error in result.errors)


def test_pipeline_handles_partial_ocr_failures_without_failing_entire_job():
    pipeline = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeOCRServiceWithFailure(),
        matcher=FakeMatcher(),
        metadata_enricher=FakeMetadataEnricher(),
    )

    result = pipeline.process("demo.jpg", "demo-bucket", "job-456")

    assert result.status == "completed"
    assert len(result.errors) == 1
    assert "OCR failed for second ROI" in result.errors[0]
    assert len(result.ocr_results) == 2


def test_pipeline_returns_empty_result_when_no_books_are_detected():
    pipeline = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetectorNoBooks(),
        ocr_service=FakeOCRService(),
        matcher=FakeMatcher(),
    )

    result = pipeline.process("demo.jpg", "demo-bucket", "job-789")

    assert result.status == "completed"
    assert result.detected_regions == []
    assert result.ocr_results == []
    assert result.matched_books == []
    assert result.stage_statuses["ocr"] == "skipped"
    assert result.stage_statuses["matching"] == "skipped"
    assert result.stage_statuses["enriching"] == "skipped"


def test_pipeline_separates_title_matching_from_metadata_enrichment():
    calls = []

    class RecordingMatcher:
        def match(self, ocr_results):
            calls.append(("matching", ocr_results[0]["text"]))
            return [{"title": "Inferred title"}]

    class RecordingEnricher:
        def enrich(self, candidates):
            calls.append(("enriching", candidates[0]["title"]))
            return [{"title": candidates[0]["title"], "authors": ["A. Author"]}]

    snapshots = []
    result = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeOCRService(),
        matcher=RecordingMatcher(),
        metadata_enricher=RecordingEnricher(),
    ).process(
        "demo.jpg",
        "demo-bucket",
        progress_callback=snapshots.append,
    )

    assert calls == [
        ("matching", "Clean Code"),
        ("enriching", "Inferred title"),
    ]
    assert result.matched_candidates == [{"title": "Inferred title"}]
    assert result.matched_books == [
        {"title": "Inferred title", "authors": ["A. Author"]}
    ]
    assert result.stage_history == [
        "downloading",
        "detecting",
        "ocr",
        "matching",
        "enriching",
        "completed",
    ]
    assert result.stage_statuses == {
        "downloading": "completed",
        "detecting": "completed",
        "ocr": "completed",
        "matching": "completed",
        "enriching": "completed",
    }
    assert snapshots[-1]["status"] == "completed"
    assert snapshots[-1]["matched_books"] == result.matched_books
    assert snapshots[-1]["stage_statuses"]["enriching"] == "completed"


def test_pipeline_preserves_candidates_if_metadata_enrichment_fails():
    class FailingEnricher:
        def enrich(self, candidates):
            raise RuntimeError("metadata service unavailable")

    result = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeOCRService(),
        matcher=FakeMatcher(),
        metadata_enricher=FailingEnricher(),
    ).process("demo.jpg", "demo-bucket")

    assert result.status == "completed"
    assert result.stage_statuses["enriching"] == "failed"
    assert result.matched_books == result.matched_candidates
    assert any("Metadata enrichment failed" in error for error in result.errors)


def test_pipeline_preserves_ocr_fallback_if_title_matching_fails():
    class FailingMatcher:
        def match(self, ocr_results):
            raise RuntimeError("title inference unavailable")

    result = ShelfProcessingPipeline(
        image_loader=FakeImageLoader(),
        detector=FakeDetector(),
        ocr_service=FakeOCRService(),
        matcher=FailingMatcher(),
    ).process("demo.jpg", "demo-bucket")

    assert result.status == "completed"
    assert result.stage_statuses["matching"] == "failed"
    assert result.stage_statuses["enriching"] == "skipped"
    assert [item["title"] for item in result.matched_books] == [
        "Clean Code",
        "The Pragmatic Programmer",
    ]
    assert all(item["source"] == "ocr_fallback" for item in result.matched_books)
    assert any("Book matching failed" in error for error in result.errors)


def test_normalize_ocr_text_preserves_metadata_cues():
    text = "THE   PRAGMATIC  PROGRAMMER || ISBN 978-0132350884  REVIEW"

    normalized = normalize_ocr_text(text)

    assert normalized == "THE PRAGMATIC PROGRAMMER || ISBN 978-0132350884 REVIEW"


def test_normalize_ocr_text_keeps_punctuation_and_line_boundaries():
    text = "  TITLE:  A-B || AUTHOR: Jane Doe\n Vintage * "

    normalized = normalize_ocr_text(text)

    assert normalized == "TITLE: A-B || AUTHOR: Jane Doe\nVintage *"


def test_book_matcher_normalizes_text_before_lookup():
    seen = {}

    def fake_lookup(texts):
        seen["texts"] = texts
        return [{"title": texts[0]}]

    matcher = BookMatcher(lookup_fn=fake_lookup)
    result = matcher.match(
        [{"text": "THE   PRAGMATIC  PROGRAMMER || ISBN 978-0132350884"}]
    )

    expected = "THE PRAGMATIC PROGRAMMER || ISBN 978-0132350884"
    assert seen["texts"] == [expected]
    assert result[0]["title"] == expected


def test_refine_book_box_tightens_box_around_spine_edges():
    image = [[
        [0, 0, 0, 0, 0],
        [0, 0, 0, 0, 0],
        [0, 0, 255, 255, 0],
        [0, 0, 255, 255, 0],
        [0, 0, 0, 0, 0],
    ]] * 10

    refined = refine_book_box(image, [0, 0, 5, 5])

    assert refined[0] >= 0
    assert refined[2] <= 5
    assert refined[3] <= 5


def test_refine_book_box_prefers_a_narrow_spine_band():
    image = np.zeros((20, 20, 3), dtype=np.uint8)
    image[:, 8:12] = 220
    image[:, 13:16] = 180

    refined = refine_book_box(image, [0, 0, 20, 20])

    assert refined[2] - refined[0] <= 20
    assert refined[2] - refined[0] >= 8


def test_resolve_overlapping_book_boxes_keeps_both_books_but_removes_overlap():
    boxes = np.asarray([
        [10, 0, 80, 100],
        [70, 0, 140, 100],
    ], dtype=float)

    resolved = resolve_overlapping_book_boxes(boxes)

    assert len(resolved) == 2
    assert resolved[0][2] <= resolved[1][0]
    assert resolved[0][2] > resolved[0][0]
    assert resolved[1][2] > resolved[1][0]


def test_resolve_overlapping_book_boxes_does_not_split_horizontal_book_against_spines():
    boxes = np.asarray([
        [100, 100, 900, 250],
        [250, 200, 400, 900],
        [400, 200, 550, 900],
    ], dtype=float)

    resolved = resolve_overlapping_book_boxes(boxes)

    horizontal = next(box for box in resolved if box[2] - box[0] > 500)
    assert horizontal.tolist() == [100, 100, 900, 250]


def test_resolve_overlapping_book_boxes_merges_duplicate_detection_of_same_book():
    boxes = np.asarray([
        [100, 100, 300, 900],
        [102, 98, 302, 902],
    ], dtype=float)

    resolved = resolve_overlapping_book_boxes(boxes)

    assert len(resolved) == 1
    assert resolved[0].tolist() == [100, 98, 302, 902]


def test_enhance_roi_contrast_increases_local_detail_for_ocr():
    roi = np.zeros((32, 32, 3), dtype=np.uint8)
    roi[8:24, 8:24] = 180

    enhanced = enhance_roi_contrast(roi)

    assert enhanced.ndim == 2
    assert enhanced.shape[:2] == roi.shape[:2]
    assert enhanced.max() > 180


def test_preprocess_book_roi_applies_the_same_crop_padding_for_benchmarking():
    image = np.zeros((100, 100, 3), dtype=np.uint8)

    roi = preprocess_book_roi(image, [20, 20, 60, 80])

    assert roi.shape == (108, 76, 3)


def test_light_clean_ocr_text_preserves_all_ocr_cues():
    text = (
        "THE GREAT RIVER Boyce Upholt || Vintage || "
        "ISBN 978-0000000000 REVIEW 4.5"
    )

    cleaned = light_clean_ocr_text(text)

    assert cleaned == text


def test_listify_json_string_accepts_markdown_wrapped_json():
    payload = "```json\n[{\"title\": \"The Magic Mountain\", \"author\": \"Thomas Mann\"}]\n```"

    parsed = listify_json_string(payload)

    assert parsed[0]["title"] == "The Magic Mountain"
    assert parsed[0]["author"] == "Thomas Mann"

