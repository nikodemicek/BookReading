import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import local
from time import perf_counter

import requests
from bs4 import BeautifulSoup
from loguru import logger
from openai import OpenAI

try:
    from app.text_utils import normalize_ocr_text, light_clean_ocr_text
except ImportError:  # pragma: no cover - fallback for script execution
    from text_utils import normalize_ocr_text, light_clean_ocr_text


HTTP_TIMEOUT = (3.05, 10)
MAX_METADATA_WORKERS = 4
_http_sessions = local()


def _get_http_session():
    session = getattr(_http_sessions, "session", None)
    if session is None:
        session = requests.Session()
        _http_sessions.session = session
    return session


def jsonify_python_list(py_list):
    """
    Returns a json string from a python list
    """
    return json.dumps(py_list)


def listify_json_string(json_string):
    """
    Returns a python list from a json string in a format of chatGPT response.
    Handles markdown fences and extra prose that sometimes appear in LLM output.
    """
    if json_string is None:
        return []

    text = str(json_string).strip()
    if not text:
        return []

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)

    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\[[\s\S]*\]", text)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        raise


def _find_title_match(search_results, candidate_title):
    candidate_tokens = {
        token
        for token in re.findall(r"[a-z0-9]+", str(candidate_title).casefold())
        if token not in {"a", "an", "the"}
    }
    if not candidate_tokens:
        return {}

    for result in search_results or []:
        if not isinstance(result, dict):
            continue
        result_tokens = set(re.findall(r"[a-z0-9]+", str(result.get("title", "")).casefold()))
        if candidate_tokens.issubset(result_tokens):
            return result
    return {}


def infer_book_candidates(list_of_books):
    clean_books = [light_clean_ocr_text(book) for book in list_of_books if book]
    clean_books = [book for book in clean_books if book]

    if not clean_books:
        return []

    chatgpt_json_input = jsonify_python_list(clean_books)
    inference_started_at = perf_counter()
    chatgpt_response = refine_search_term(chatgpt_json_input)
    chatgpt_books_list = listify_json_string(chatgpt_response)
    logger.info(
        "Book title inference completed: candidates={} duration_seconds={:.3f}",
        len(chatgpt_books_list),
        perf_counter() - inference_started_at,
    )

    return [book for book in chatgpt_books_list if isinstance(book, dict)]


def enrich_book_candidates(candidates):
    if not candidates:
        return []

    enrichment_started_at = perf_counter()
    with ThreadPoolExecutor(
        max_workers=min(MAX_METADATA_WORKERS, len(candidates))
    ) as executor:
        predicted_books = list(executor.map(_enrich_book_candidate, candidates))

    logger.info(
        "Book metadata enrichment completed: candidates={} duration_seconds={:.3f}",
        len(candidates),
        perf_counter() - enrichment_started_at,
    )
    return [book for book in predicted_books if book is not None]


def get_books_info(list_of_books):
    """Infer likely book titles, then enrich them with external metadata."""
    candidates = infer_book_candidates(list_of_books)
    return enrich_book_candidates(candidates)


def _enrich_book_candidate(book):
    candidate_title = book.get("title") or book.get("book_title") or "Book not found"
    candidate_author = book.get("author") or book.get("authors") or ""
    candidate_publisher = book.get("publisher") or ""

    search_query = candidate_title
    if candidate_author:
        search_query = f"{candidate_title} {candidate_author}"
    try:
        search_results = search_book(search_query)
        predicted_book = _find_title_match(search_results, candidate_title)
    except requests.RequestException as exc:
        logger.warning(
            "Google Books lookup failed for candidate '{}': {}",
            candidate_title,
            exc,
        )
        predicted_book = {}
    except (IndexError, TypeError):
        predicted_book = {}

    if not predicted_book:
        predicted_book = {
            "title": candidate_title,
            "authors": [candidate_author] if candidate_author else [],
            "publisher": candidate_publisher,
        }

    book_title = predicted_book.get("title", "Book not found")
    if book_title == "Book not found":
        return None

    book_authors = ", ".join(predicted_book.get("authors", []))
    full_title = f"{book_title} {book_authors}"
    try:
        ratings = get_goodreads_rating_info(full_title)
    except requests.RequestException as exc:
        logger.warning("Goodreads lookup failed for '{}': {}", book_title, exc)
        ratings = (0, 0)
    predicted_book["goodreads_avg_rating"], predicted_book["goodreads_rating_count"] = ratings
    return predicted_book


def _load_local_env():
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


_load_local_env()

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY") or os.environ.get("OPEN_AI_KEY")
GOOGLE_BOOKS_KEY = os.environ.get("GOOGLE_BOOKS_KEY") or os.environ.get("GOOGLE_API_KEY")
client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None


def refine_search_term(query):
    if client is None:
        raise RuntimeError("Missing OpenAI API key. Set OPENAI_API_KEY or OPEN_AI_KEY in a local .env file.")

    response = client.chat.completions.create(
      model="gpt-4o-mini",
      messages=[
                    {"role": "system", "content": "You identify books from OCR text on individual book spines. Ground each title in words visible in that same snippet. Correct obvious OCR errors and reconstruct a title only when the visible words strongly support it. Use author and publisher clues to disambiguate a title, but never use them alone to replace it with another book by the same author, a related/series title, or a more famous book. Keep title, author, and publisher evidence in their separate fields. If the title is incomplete or ambiguous, return the closest text-supported title with lower confidence; do not invent missing words or choose an unrelated title."},
          {"role": "user", "content": f"""
                        Given this JSON list of OCR snippets, return exactly one result per snippet in the same order:
                        {query}

                        Each item is from one book spine and may contain OCR errors, broken words, or mixed title, author, and publisher text.
                        Prefer the title words actually present. Do not treat a publisher/imprint as part of the title or mistake an author's other book for the visible title.
                        When evidence is insufficient, make the smallest plausible correction and explain the uncertainty in notes.
            Return only valid JSON in this exact shape:
            [
              {{"title": "Book Title", "author": "Author Name", "publisher": "Publisher Name", "confidence": 0.85, "notes": "Brief reason"}},
              {{"title": "Another Book", "author": "Author Name", "publisher": "Publisher Name", "confidence": 0.7, "notes": "Brief reason"}}
            ]
            """}
      ]
    )

    return response.choices[0].message.content

# Your API Key
GOOGLE_API_KEY = GOOGLE_BOOKS_KEY

def search_book(search_string):
    """
    Returns a list of books matching the search string
    """

    url = "https://www.googleapis.com/books/v1/volumes"
    response = _get_http_session().get(
        url,
        params={
            "q": search_string,
            "langRestrict": "en",
            "key": GOOGLE_API_KEY,
        },
        timeout=HTTP_TIMEOUT,
    )

    if response.status_code == 200:
        data = response.json()
        book_list = []
        for item in data.get('items', []):
            volume_info = item.get('volumeInfo', {})
            book_metadata = {}
            book_metadata["title"] = volume_info.get('title', 'Unknown Title')
            book_metadata["authors"] = volume_info.get('authors', [])
            book_metadata["description"] = volume_info.get('description', 'No Description')
            
            # Adding thumbnail URL
            image_links = volume_info.get('imageLinks', {})
            book_metadata["thumbnail"] = image_links.get('thumbnail', 'No Thumbnail')

            # Adding average rating and ratings count
            book_metadata["average_rating"] = volume_info.get('averageRating', 'No Rating')
            book_metadata["ratings_count"] = volume_info.get('ratingsCount', 0)
            book_list.append(book_metadata)
        return book_list

    logger.warning("Google Books returned HTTP {}", response.status_code)
    return None



def get_goodreads_rating_info(book_title):
    """
    Returns the average rating and number of ratings for a book
    """

    search_string = f'{book_title} \"Goodreads\"'
    google_search_url = "https://www.google.com/search"

    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
        'Accept-Language': 'en-US,en;q=1'
    }

    response = _get_http_session().get(
        google_search_url,
        params={"hl": "en", "q": search_string},
        headers=headers,
        timeout=HTTP_TIMEOUT,
    )

    if response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')

        # Find all elements with the class 'z3HNkc'
        search_results = soup.find_all(class_='fG8Fp uo4vr')
        
        rating_results = []
        for result in search_results:
            # Use regex to find the rating pattern
            avg_rating_match = re.search(r"Rating: (\d\,\d{1,2})", result.text)
            ratings_count_match = re.search(r"([\d,]+) (?:votes|reviews)", result.text)


            avg_rating = float(avg_rating_match.group(1).replace(",", ".")) if avg_rating_match else None
            ratings_count = int(ratings_count_match.group(1).replace(",", "")) if ratings_count_match else None
            
            if avg_rating and ratings_count:
                rating_results.append((avg_rating, ratings_count))

        if len(rating_results)>0:
            most_likely_rating = max(rating_results, key=lambda x: x[1])
            if most_likely_rating:
                return most_likely_rating
            else:
                return (0, 0)
        else:
            return (0, 0)
    else:
        logger.warning("Goodreads search returned HTTP {}", response.status_code)
        return (0, 0)
    

def display_book_info(books, sort_key, descending=False):
    filtered_books = [book for book in books if book.get(sort_key) is not None]
    return sorted(filtered_books, key=lambda x: x.get(sort_key), reverse=descending)
