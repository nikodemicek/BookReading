from functools import lru_cache

import cv2
from loguru import logger
from paddleocr import PaddleOCR

try:
    from app.text_utils import light_clean_ocr_text, normalize_ocr_text
except ImportError:  # pragma: no cover - fallback for script execution
    from text_utils import light_clean_ocr_text, normalize_ocr_text


@lru_cache(maxsize=1)
def get_ocr():
    return PaddleOCR(
        lang='en',
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
    )


def warmup_ocr():
    get_ocr()


def enhance_roi_contrast(roi):
    """Increase local contrast in the ROI without changing its shape."""
    if roi is None or roi.size == 0:
        return roi

    grayscale = roi
    if len(grayscale.shape) == 3:
        grayscale = cv2.cvtColor(grayscale, cv2.COLOR_BGR2GRAY)

    grayscale = cv2.GaussianBlur(grayscale, (3, 3), 0)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(grayscale)

    if grayscale.std() < 30.0:
        _, binary = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary

    return enhanced


def preprocess_roi(roi):
    """Preprocess ROI for OCR with margin, scaling, and contrast enhancement."""
    if roi is None or roi.size == 0:
        return roi

    roi = roi.copy()
    h, w = roi.shape[:2]
    pad_x = max(10, int(w * 0.08))
    pad_y = max(12, int(h * 0.12))
    if len(roi.shape) == 3:
        roi = cv2.copyMakeBorder(
            roi,
            pad_y, pad_y, pad_x, pad_x,
            cv2.BORDER_CONSTANT,
            value=(255, 255, 255),
        )
    else:
        roi = cv2.copyMakeBorder(
            roi,
            pad_y, pad_y, pad_x, pad_x,
            cv2.BORDER_CONSTANT,
            value=255,
        )

    max_dim = 1200
    if max(roi.shape[:2]) > max_dim:
        scale = max_dim / max(roi.shape[:2])
        roi = cv2.resize(roi, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    enhanced = enhance_roi_contrast(roi)
    if len(enhanced.shape) == 2:
        enhanced = cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
    return enhanced


def preprocess_book_roi(image, book_box):
    x1, y1, x2, y2 = map(int, book_box)
    margin_x = max(8, int((x2 - x1) * 0.08))
    margin_y = max(12, int((y2 - y1) * 0.12))

    x1 = max(0, x1 - margin_x)
    y1 = max(0, y1 - margin_y)
    x2 = min(image.shape[1], x2 + margin_x)
    y2 = min(image.shape[0], y2 + margin_y)
    roi = image[y1:y2, x1:x2]

    return preprocess_roi(roi)


def read_book_text(image, book_box):
    roi = preprocess_book_roi(image, book_box)

    # Run OCR
    result = get_ocr().predict(roi)
    if result and result[0]:
        text = ' '.join(result[0]["rec_texts"])
        text = normalize_ocr_text(text)
        logger.debug(f"OCR extracted: {text}")
        return text
    else:
        logger.debug("No text detected by OCR.")
        return ""


def extract_book_texts(image, book_boxes):
    book_boxes = list(book_boxes)
    if not book_boxes:
        return []

    rois = [preprocess_book_roi(image, book_box) for book_box in book_boxes]
    results = get_ocr().predict(rois)
    if len(results) != len(rois):
        raise ValueError(
            f"OCR returned {len(results)} results for {len(rois)} regions"
        )

    extracted = []
    for result in results:
        text = ' '.join(result.get("rec_texts", [])) if result else ""
        normalized_text = normalize_ocr_text(text)
        if normalized_text:
            logger.debug("OCR extracted: {}", normalized_text)
        else:
            logger.debug("No text detected by OCR.")
        extracted.append(normalized_text)
    return extracted


def detect_text_on_objects(processed_image, detected_objects):
    """
    Detects text on each object in the image.
    :param processed_image: The image to be processed.
    :param detected_objects: The objects detected in the image.
    :return: A list of the text detected on each object.
    """
    # Loop through each detected book
    list_of_books = []
    for i, box in enumerate(detected_objects):
        list_of_books.append(read_book_text(processed_image, box))
    
    return list_of_books

