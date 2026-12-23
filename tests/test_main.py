import importlib
from unittest.mock import Mock


def _load_main(monkeypatch):
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    return importlib.import_module("app.main")


def test_results_endpoint_exposes_pipeline_stage_progress(monkeypatch):
    main = _load_main(monkeypatch)
    job = Mock(
        is_finished=False,
        is_failed=False,
        meta={
            "pipeline": {
                "status": "ocr",
                "stage_history": ["downloading", "detecting", "ocr"],
                "stage_statuses": {
                    "downloading": "completed",
                    "detecting": "completed",
                    "ocr": "running",
                },
                "stage_timings": {"downloading": 0.1},
                "errors": [],
            }
        },
    )
    monkeypatch.setattr(main.Job, "fetch", Mock(return_value=job))

    response = main.app.test_client().get("/results/job-123")

    assert response.status_code == 202
    assert response.get_json()["status"] == "ocr"
    assert response.get_json()["stage_statuses"]["ocr"] == "running"


def test_results_endpoint_returns_structured_pipeline_result(monkeypatch):
    main = _load_main(monkeypatch)
    result = {
        "job_id": "job-123",
        "status": "completed",
        "matched_candidates": [{"title": "Inferred title"}],
        "matched_books": [{"title": "Inferred title", "authors": ["A. Author"]}],
        "stage_statuses": {"matching": "completed", "enriching": "completed"},
    }
    job = Mock(is_finished=True, is_failed=False, result=result, meta={})
    monkeypatch.setattr(main.Job, "fetch", Mock(return_value=job))

    response = main.app.test_client().get("/results/job-123")

    assert response.status_code == 200
    assert response.get_json() == result
