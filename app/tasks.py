import logging
from rq import get_current_job

try:
    from app.pipeline import (
        BookDetector,
        BookMatcher,
        ImageLoader,
        MetadataEnricher,
        OCRService,
        ShelfProcessingPipeline,
    )
except ImportError:  # pragma: no cover - fallback for script execution
    from pipeline import (
        BookDetector,
        BookMatcher,
        ImageLoader,
        MetadataEnricher,
        OCRService,
        ShelfProcessingPipeline,
    )


def process_image_task(file_key, bucket_name):
    logging.info("Starting shelf processing pipeline")
    job = get_current_job()
    job_id = job.id if job else None

    def save_progress(snapshot):
        if job is not None:
            progress = (
                "job_id",
                "status",
                "stage_history",
                "stage_statuses",
                "stage_timings",
                "errors",
            )
            job.meta["pipeline"] = {
                key: snapshot[key] for key in progress if key in snapshot
            }
            job.save_meta()

    pipeline = ShelfProcessingPipeline(
        image_loader=ImageLoader(),
        detector=BookDetector(),
        ocr_service=OCRService(),
        matcher=BookMatcher(),
        metadata_enricher=MetadataEnricher(),
    )

    result = pipeline.process(
        file_key,
        bucket_name,
        job_id=job_id,
        progress_callback=save_progress if job is not None else None,
    )
    logging.info(f"Pipeline status: {result.status}")
    return result.to_dict()