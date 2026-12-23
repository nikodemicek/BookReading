import json
from threading import Barrier

import requests

import app.book_search as book_search


def test_get_books_info_enriches_candidates_concurrently_and_preserves_order(monkeypatch):
    candidates = [
        {"title": "First Book", "author": "Author One"},
        {"title": "Second Book", "author": "Author Two"},
    ]
    barrier = Barrier(2)

    monkeypatch.setattr(
        book_search,
        "refine_search_term",
        lambda query: json.dumps(candidates),
    )

    def search_book(query):
        barrier.wait(timeout=2)
        title = "First Book" if "First Book" in query else "Second Book"
        return [{"title": title, "authors": ["Test Author"]}]

    monkeypatch.setattr(book_search, "search_book", search_book)
    monkeypatch.setattr(
        book_search,
        "get_goodreads_rating_info",
        lambda title: (4.2, 100),
    )

    results = book_search.get_books_info(["First spine", "Second spine"])

    assert [book["title"] for book in results] == ["First Book", "Second Book"]
    assert all(book["goodreads_avg_rating"] == 4.2 for book in results)


def test_title_inference_receives_all_ocr_cues(monkeypatch):
    ocr_text = (
        "THE GREAT RIVER Boyce Upholt || Vintage || "
        "ISBN 978-0000000000 REVIEW 4.5"
    )
    prompts = []
    monkeypatch.setattr(
        book_search,
        "refine_search_term",
        lambda query: prompts.append(query) or '[{"title": "The Great River"}]',
    )

    candidates = book_search.infer_book_candidates([ocr_text])

    assert prompts == [json.dumps([ocr_text])]
    assert candidates == [{"title": "The Great River"}]


def test_http_metadata_requests_have_explicit_timeouts(monkeypatch):
    class FakeSession:
        def __init__(self):
            self.calls = []

        def get(self, url, **kwargs):
            self.calls.append((url, kwargs))
            return type("Response", (), {"status_code": 503})()

    session = FakeSession()
    monkeypatch.setattr(book_search, "_get_http_session", lambda: session)

    assert book_search.search_book("A title") is None
    assert book_search.get_goodreads_rating_info("A title") == (0, 0)

    assert len(session.calls) == 2
    assert all(call[1]["timeout"] == book_search.HTTP_TIMEOUT for call in session.calls)


def test_google_books_timeout_returns_partial_candidate_result(monkeypatch):
    candidates = [{"title": "A Supported Title", "author": "An Author"}]
    monkeypatch.setattr(
        book_search,
        "refine_search_term",
        lambda query: json.dumps(candidates),
    )

    def timeout(query):
        raise requests.Timeout("Google Books timed out")

    monkeypatch.setattr(book_search, "search_book", timeout)
    monkeypatch.setattr(book_search, "get_goodreads_rating_info", lambda title: (0, 0))

    results = book_search.get_books_info(["A Supported Title"])

    assert len(results) == 1
    assert results[0]["title"] == "A Supported Title"
    assert results[0]["authors"] == ["An Author"]
