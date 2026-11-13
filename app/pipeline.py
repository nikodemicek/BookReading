from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, List, Sequence

from app.text_detector import normalize_ocr_text


@dataclass
class ProcessingResult:
    job_id: str | None = None
    status: str = "queued"
    stage_history: List[str] = field(default_factory=list)
    detected_regions: List[Any] = field(default_factory=list)
    ocr_results: List[dict] = field(default_factory=list)
    matched_books: List[dict] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def mark_stage(self, stage_name: str) -> None:
        self.stage_history.append(stage_name)
        self.status = stage_name

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "status": self.status,
            "stage_history": self.stage_history,
            "detected_regions": self.detected_regions,
            "ocr_results": self.ocr_results,
            "matched_books": self.matched_books,
            "errors": self.errors,
        }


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

    def extract_all(self, image, regions: Iterable[Sequence[float]]) -> List[dict]:
        extracted: List[dict] = []
        for index, region in enumerate(regions):
            text = self.extract(image, region)
            extracted.append({
                "index": index,
                "region": list(region),
                "text": text,
            })
        return extracted


class BookMatcher:
    def __init__(self, lookup_fn=None):
        self.lookup_fn = lookup_fn

    def _default_lookup_fn(self, texts):
        try:
            from app.book_search import get_books_info
        except ImportError:  # pragma: no cover - fallback for script execution
            from book_search import get_books_info

        return get_books_info(texts)

    def match(self, ocr_results: List[dict]) -> List[dict]:
        texts = [item.get("text", "") for item in ocr_results if item.get("text")]
        if not texts:
            return []

        lookup_fn = self.lookup_fn or self._default_lookup_fn
        normalized_texts = [normalize_ocr_text(text) for text in texts if normalize_ocr_text(text)]

        try:
            results = lookup_fn(normalized_texts)
            if isinstance(results, list):
                return results
        except Exception:
            pass

        return [{"title": text} for text in normalized_texts]


class ShelfProcessingPipeline:
    def __init__(
        self,
        image_loader=None,
        detector=None,
        ocr_service=None,
        matcher=None,
    ):
        self.image_loader = image_loader or ImageLoader()
        self.detector = detector or BookDetector()
        self.ocr_service = ocr_service or OCRService()
        self.matcher = matcher or BookMatcher()

    def process(self, file_key: str, bucket_name: str, job_id: str | None = None) -> ProcessingResult:
        result = ProcessingResult(job_id=job_id)
        result.mark_stage("downloading")

        try:
            image = self.image_loader.load(file_key, bucket_name)
        except Exception as exc:  # pragma: no cover - defensive fallback
            result.errors.append(f"Image loading failed: {exc}")
            result.status = "failed"
            return result

        result.mark_stage("detecting")
        try:
            detected_regions = self.detector.detect(image)
        except Exception as exc:
            result.errors.append(f"Object detection failed: {exc}")
            result.status = "failed"
            return result

        result.detected_regions = detected_regions

        if not detected_regions:
            result.mark_stage("completed")
            return result

        result.mark_stage("ocr")
        ocr_results: List[dict] = []
        for index, region in enumerate(detected_regions):
            record = {
                "index": index,
                "region": list(region),
                "text": "",
                "status": "failed",
            }

            try:
                text = self.ocr_service.extract(image, region)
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

        result.mark_stage("matching")
        try:
            result.matched_books = self.matcher.match(ocr_results)
        except Exception as exc:
            result.errors.append(f"Book matching failed: {exc}")

        result.mark_stage("completed")
        return result
