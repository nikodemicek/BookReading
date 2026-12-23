import re


def normalize_ocr_text(raw_text):
    """Normalize whitespace without discarding recognized text or metadata."""
    if raw_text is None:
        return ""

    text = str(raw_text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def light_clean_ocr_text(raw_text):
    """Normalize formatting for inference while retaining all OCR cues."""
    return normalize_ocr_text(raw_text)
