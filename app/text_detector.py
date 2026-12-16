import re
from loguru import logger
import cv2
from paddleocr import PaddleOCR


def normalize_ocr_text(raw_text):
    """Clean OCR output by removing common shelf metadata and noise."""
    if raw_text is None:
        return ""

    text = str(raw_text).replace("\n", " ")
    text = re.sub(r"\s*\|\s*", " ", text)
    text = re.sub(r"\s*(?:ISBN|COPYRIGHT|REVIEW|REVIEWS|EDITION|AUTHOR)\b.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    text = text.strip(" -:;.,()[]{}\"")
    return text


def light_clean_ocr_text(raw_text):
    """Keep useful title and imprint cues while removing the most obvious OCR junk."""
    if raw_text is None:
        return ""

    text = str(raw_text)
    text = text.replace("\n", " ")
    text = re.sub(r"\s*\|\s*", " ", text)
    text = re.sub(r"\s*(?:ISBN|COPYRIGHT|REVIEW|REVIEWS|EDITION)\b.*$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*[-–—]\s*", " ", text)
    text = re.sub(r"\s*\*\s*", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    text = text.strip(" -:;.,()[]{}\"'")
    return text


# Initialize PaddleOCR instance
ocr = PaddleOCR(
    # use_angle_cls=False,  # Disable if books are mostly upright
    lang='en',
    # Disable all extra processing
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    )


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
    result = ocr.predict(roi)
    if result and result[0]:
        text = ' '.join(result[0]["rec_texts"])
        text = normalize_ocr_text(text)
        logger.debug(f"OCR extracted: {text}")
        return text
    else:
        logger.debug("No text detected by OCR.")
        return ""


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

