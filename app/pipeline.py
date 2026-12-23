from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Callable, Iterable, Iterator, List, Sequence

from loguru import logger

try:
    from app.text_utils import normalize_ocr_text
except ImportError:  # pragma: no cover - fallback for script execution
    from text_utils import normalize_ocr_text


PIPELINE_STAGES = ("downloading", "detecting", "ocr", "matching", "enriching")


@dataclass
class ProcessingResult:
    job_id: str | None = None
    status: str = "queued"
    stage_history: List[str] = field(default_factory=list)
    stage_statuses: dict[str, str] = field(
        default_factory=lambda: {stage: "pending" for stage in PIPELINE_STAGES}
    )
    stage_timings: dict[str, float] = field(default_factory=dict)
    detected_regions: List[Any] = field(default_factory=list)
    ocr_results: List[dict] = field(default_factory=list)
    matched_candidates: List[dict] = field(default_factory=list)
    matched_books: List[dict] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def mark_stage(self, stage_name: str) -> None:
        self.stage_history.append(stage_name)
        self.status = stage_name
        self.stage_statuses[stage_name] = "running"

    def to_dict(self) -> dict:
        return deepcopy({
            "job_id": self.job_id,
            "status": self.status,
            "stage_history": self.stage_history,
            "stage_statuses": self.stage_statuses,
            "stage_timings": self.stage_timings,
            "detected_regions": self.detected_regions,
            "ocr_results": self.ocr_results,
            "matched_candidates": self.matched_candidates,
            "matched_books": self.matched_books,
            "errors": self.errors,
        })


def _notify_progress(
    result: ProcessingResult,
    progress_callback: Callable[[dict], None] | None,
) -> None:
    if progress_callback is None:
        return
    try:
        progress_callback(result.to_dict())
    except Exception:
        logger.exception("Could not persist pipeline progress for job_id={}", result.job_id)


@contextmanager
def _measure_stage(
    result: ProcessingResult,
    stage_name: str,
    progress_callback: Callable[[dict], None] | None,
) -> Iterator[None]:
    result.mark_stage(stage_name)
    _notify_progress(result, progress_callback)
    started_at = perf_counter()
    try:
        yield
    except Exception:
        duration = perf_counter() - started_at
        result.stage_timings[stage_name] = duration
        result.stage_statuses[stage_name] = "failed"
        logger.info(
            "Pipeline stage timing: job_id={} stage={} duration_seconds={:.3f}",
            result.job_id,
            stage_name,
            duration,
        )
        _notify_progress(result, progress_callback)
        raise
    else:
        duration = perf_counter() - started_at
        result.stage_timings[stage_name] = duration
        result.stage_statuses[stage_name] = "completed"
        logger.info(
            "Pipeline stage timing: job_id={} stage={} duration_seconds={:.3f}",
            result.job_id,
            stage_name,
            duration,
        )
        _notify_progress(result, progress_callback)


class ImageLoader:
    def load(self, file_key: str, bucket_name: str):
        try:
            from app.image_processor import process_image_in_memory
        except ImportError:  # pragma: no cover - fallback for script execution
            from image_processor import process_image_in_memory

        return process_image_in_memory(file_key, bucket_name)


class BookDetector:
    def detect(self, image) -> list:
        try:
            from app.object_detector import detect_objects
        except ImportError:  # pragma: no cover - fallback for script execution
            from object_detector import detect_objects

        detection = detect_objects(image, "book")
        return detection.tolist() if hasattr(detection, "tolist") else list(detection)


class OCRService:
    def extract(self, image, region: Sequence[float]) -> str:
        try:
            from app.text_detector import read_book_text
        except ImportError:  # pragma: no cover - fallback for script execution
            from text_detector import read_book_text

        text = read_book_text(image, region)
        return normalize_ocr_text(text)

    def extract_all(self, image, regions: Iterable[Sequence[float]]) -> List[str]:
        try:
            from app.text_detector import extract_book_texts
        except ImportError:  # pragma: no cover - fallback for script execution
            from text_detector import extract_book_texts

        return extract_book_texts(image, regions)


class BookMatcher:
    def __init__(self, lookup_fn=None):
        self.lookup_fn = lookup_fn

    def _default_lookup_fn(self, texts):
        try:
            from app.book_search import infer_book_candidates
        except ImportError:  # pragma: no cover - fallback for script execution
            from book_search import infer_book_candidates

        return infer_book_candidates(texts)

    def match(self, ocr_results: List[dict]) -> List[dict]:
        texts = [item.get("text", "") for item in ocr_results if item.get("text")]
        if not texts:
            return []

        lookup_fn = self.lookup_fn or self._default_lookup_fn
        normalized_texts = [
            normalize_ocr_text(text)
            for text in texts
            if normalize_ocr_text(text)
        ]
        results = lookup_fn(normalized_texts)
        if not isinstance(results, list) or any(
            not isinstance(candidate, dict) for candidate in results
        ):
            raise TypeError("Book matcher must return a list of candidate objects")
        return results


class MetadataEnricher:
    def __init__(self, enrich_fn=None):
        self.enrich_fn = enrich_fn

    def _default_enrich_fn(self, candidates):
        try:
            from app.book_search import enrich_book_candidates
        except ImportError:  # pragma: no cover - fallback for script execution
            from book_search import enrich_book_candidates

        return enrich_book_candidates(candidates)

    def enrich(self, candidates: List[dict]) -> List[dict]:
        if not candidates:
            return []

        enrich_fn = self.enrich_fn or self._default_enrich_fn
        results = enrich_fn(candidates)
        if not isinstance(results, list) or any(
            not isinstance(book, dict) for book in results
        ):
            raise TypeError("Metadata enricher must return a list of book objects")
        return results


class ShelfProcessingPipeline:
    def __init__(
        self,
        image_loader=None,
        detector=None,
        ocr_service=None,
        matcher=None,
        metadata_enricher=None,
    ):
        self.image_loader = image_loader or ImageLoader()
        self.detector = detector or BookDetector()
        self.ocr_service = ocr_service or OCRService()
        self.matcher = matcher or BookMatcher()
        self.metadata_enricher = metadata_enricher or MetadataEnricher()

    def process(
        self,
        file_key: str,
        bucket_name: str,
        job_id: str | None = None,
        progress_callback: Callable[[dict], None] | None = None,
    ) -> ProcessingResult:
        result = ProcessingResult(job_id=job_id)

        try:
            with _measure_stage(result, "downloading", progress_callback):
                image = self.image_loader.load(file_key, bucket_name)
        except Exception as exc:  # pragma: no cover - defensive fallback
            result.errors.append(f"Image loading failed: {exc}")
            result.status = "failed"
            result.stage_history.append("failed")
            _notify_progress(result, progress_callback)
            return result

        try:
            with _measure_stage(result, "detecting", progress_callback):
                detected_regions = self.detector.detect(image)
                result.detected_regions = detected_regions
        except Exception as exc:
            result.errors.append(f"Object detection failed: {exc}")
            result.status = "failed"
            result.stage_history.append("failed")
            _notify_progress(result, progress_callback)
            return result

        if not detected_regions:
            for stage in PIPELINE_STAGES[2:]:
                result.stage_statuses[stage] = "skipped"
            result.status = "completed"
            result.stage_history.append("completed")
            _notify_progress(result, progress_callback)
            return result

        ocr_results: List[dict] = []
        with _measure_stage(result, "ocr", progress_callback):
            batch_texts = None
            extract_all = getattr(self.ocr_service, "extract_all", None)
            if extract_all is not None:
                try:
                    batch_texts = extract_all(image, detected_regions)
                    if len(batch_texts) != len(detected_regions):
                        raise ValueError(
                            f"OCR returned {len(batch_texts)} results for "
                            f"{len(detected_regions)} regions"
                        )
                except Exception as exc:
                    logger.warning("Batch OCR failed; retrying regions individually: {}", exc)

            for index, region in enumerate(detected_regions):
                record = {
                    "index": index,
                    "region": list(region),
                    "text": "",
                    "status": "failed",
                }

                try:
                    text = (
                        batch_texts[index]
                        if batch_texts is not None
                        else self.ocr_service.extract(image, region)
                    )
                except Exception as exc:
                    result.errors.append(f"OCR failed for region {index}: {exc}")
                    record["error"] = str(exc)
                    ocr_results.append(record)
                    continue

                cleaned_text = str(text).strip()
                record["text"] = cleaned_text
                record["status"] = "success" if cleaned_text else "empty"
                if cleaned_text:
                    record["error"] = None
                else:
                    record["error"] = "No OCR text extracted"
                ocr_results.append(record)
            result.ocr_results = ocr_results

        matching_failed = False
        try:
            with _measure_stage(result, "matching", progress_callback):
                result.matched_candidates = self.matcher.match(ocr_results)
        except Exception as exc:
            matching_failed = True
            result.errors.append(f"Book matching failed: {exc}")
            result.matched_candidates = [
                {"title": item["text"], "source": "ocr_fallback"}
                for item in ocr_results
                if item.get("text")
            ]

        if result.matched_candidates:
            if matching_failed:
                result.stage_statuses["enriching"] = "skipped"
                result.matched_books = result.matched_candidates
            else:
                try:
                    with _measure_stage(result, "enriching", progress_callback):
                        result.matched_books = self.metadata_enricher.enrich(
                            result.matched_candidates
                        )
                except Exception as exc:
                    result.errors.append(f"Metadata enrichment failed: {exc}")
                    result.matched_books = result.matched_candidates
        else:
            result.stage_statuses["enriching"] = "skipped"

        result.status = "completed"
        result.stage_history.append("completed")
        _notify_progress(result, progress_callback)
        return result
