import numpy as np

import app.text_detector as text_detector


def test_extract_book_texts_runs_one_batch_and_preserves_order(monkeypatch):
    regions = [[0, 0, 10, 10], [10, 0, 20, 10]]
    prepared_rois = [np.zeros((4, 4, 3)), np.ones((4, 4, 3))]
    seen = {}

    monkeypatch.setattr(
        text_detector,
        "preprocess_book_roi",
        lambda image, region: prepared_rois[regions.index(region)],
    )

    class FakeOCR:
        def predict(self, rois):
            seen["rois"] = rois
            return [{"rec_texts": ["First"]}, {"rec_texts": ["Second"]}]

    monkeypatch.setattr(text_detector, "get_ocr", lambda: FakeOCR())

    results = text_detector.extract_book_texts(np.zeros((20, 20, 3)), regions)

    assert results == ["First", "Second"]
    assert all(actual is expected for actual, expected in zip(seen["rois"], prepared_rois))
