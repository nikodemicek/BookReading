import logging

try:
    from app.pipeline import (
        BookDetector,
        BookMatcher,
        ImageLoader,
        OCRService,
        ShelfProcessingPipeline,
    )
except ImportError:  # pragma: no cover - fallback for script execution
    from pipeline import (
        BookDetector,
        BookMatcher,
        ImageLoader,
        OCRService,
        ShelfProcessingPipeline,
    )


def process_image_task(file_key, bucket_name):
    logging.info("Starting shelf processing pipeline")

    pipeline = ShelfProcessingPipeline(
        image_loader=ImageLoader(),
        detector=BookDetector(),
        ocr_service=OCRService(),
        matcher=BookMatcher(),
    )

    result = pipeline.process(file_key, bucket_name)
    logging.info(f"Pipeline status: {result.status}")

    if result.matched_books:
        return result.matched_books
    if result.ocr_results:
        return [item.get("text", "") for item in result.ocr_results]
    return {
        "status": result.status,
        "detected_regions": result.detected_regions,
        "ocr_results": result.ocr_results,
        "matched_books": result.matched_books,
        "errors": result.errors,
    }