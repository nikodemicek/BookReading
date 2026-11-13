import json
import os
from pathlib import Path

import cv2

from app.object_detector import detect_objects
from app.text_detector import read_book_text, light_clean_ocr_text
from app.book_search import get_books_info


ROOT = Path(__file__).resolve().parent
IMAGE_PATH = ROOT / "Image.jpg"


def run_pipeline(image_path: str | os.PathLike[str] = IMAGE_PATH, confidence: float = 0.3, limit: int | None = None):
    image = cv2.imread(str(image_path))
    if image is None:
        raise FileNotFoundError(f"Image not found: {image_path}")

    boxes = detect_objects(image, "book", confidence)
    texts = [light_clean_ocr_text(read_book_text(image, box)) for box in boxes]
    texts = [text for text in texts if text]

    if limit is not None:
        texts = texts[:limit]

    print(f"Detected books: {len(boxes)}")
    print(f"OCR text items: {len(texts)}")
    print("\nOCR previews:")
    for index, text in enumerate(texts, start=1):
        print(f"{index}. {text}")

    print("\nInferring titles...")
    matches = get_books_info(texts)
    print(json.dumps(matches, ensure_ascii=False, indent=2))

    return {
        "detected_boxes": boxes,
        "ocr_texts": texts,
        "matches": matches,
    }


if __name__ == "__main__":
    run_pipeline()
