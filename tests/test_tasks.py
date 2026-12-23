from types import SimpleNamespace
from unittest.mock import Mock, patch

from app.tasks import process_image_task


def test_process_image_task_passes_rq_job_id_to_pipeline():
    pipeline = Mock()
    expected_result = {
        "job_id": "rq-job-1",
        "status": "completed",
        "matched_books": [{"title": "A Book"}],
    }
    pipeline.process.return_value = SimpleNamespace(
        status="completed",
        to_dict=lambda: expected_result,
    )
    job = SimpleNamespace(id="rq-job-1", meta={}, save_meta=Mock())

    with (
        patch("app.tasks.get_current_job", return_value=job),
        patch("app.tasks.ShelfProcessingPipeline", return_value=pipeline),
    ):
        result = process_image_task("shelf.jpg", "books")

    pipeline.process.assert_called_once()
    args, kwargs = pipeline.process.call_args
    assert args == ("shelf.jpg", "books")
    assert kwargs["job_id"] == "rq-job-1"
    assert callable(kwargs["progress_callback"])
    snapshot = {
        "status": "ocr",
        "stage_statuses": {"ocr": "running"},
        "ocr_results": [{"text": "Private text"}],
    }
    kwargs["progress_callback"](snapshot)
    job.save_meta.assert_called_once()
    assert job.meta["pipeline"] == {
        "status": "ocr",
        "stage_statuses": {"ocr": "running"},
    }
    assert result == expected_result
