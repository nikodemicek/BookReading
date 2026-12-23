import os
from functools import lru_cache

import cv2
import numpy as np
from ultralytics import YOLO


def _resolve_model_name(model_name=None):
    configured_model = (model_name or os.environ.get('YOLO_MODEL', '11m')).strip()
    if os.path.isabs(configured_model) or os.path.dirname(configured_model):
        return configured_model

    normalized_name = configured_model.lower()
    if normalized_name.endswith('.pt'):
        normalized_name = normalized_name[:-3]
    if not normalized_name.startswith('yolo'):
        normalized_name = f'yolo{normalized_name}'

    model_path = f'{normalized_name}.pt'
    model_dir = os.environ.get('YOLO_MODEL_DIR')
    return os.path.join(model_dir, model_path) if model_dir else model_path


@lru_cache(maxsize=1)
def get_model():
    return YOLO(_resolve_model_name())


def warmup_model():
    get_model()


def refine_book_box(image, box):
    """Tighten the candidate box around the strongest vertical spine signal, not the full ROI."""
    if image is None or box is None:
        return box

    if isinstance(box, (list, tuple, np.ndarray)) and len(box) >= 4:
        x1, y1, x2, y2 = [float(v) for v in box[:4]]
    else:
        return box

    try:
        array_image = np.asarray(image)
    except Exception:
        return box

    if array_image.size == 0:
        return box

    if array_image.ndim == 2:
        gray = array_image.astype(np.float32)
    elif array_image.ndim == 3 and array_image.shape[-1] in (1, 3, 4):
        gray = cv2.cvtColor(array_image, cv2.COLOR_BGR2GRAY) if array_image.shape[-1] in (3, 4) else array_image[:, :, 0]
    else:
        return box

    h, w = gray.shape[:2]
    x1 = max(0, int(x1))
    y1 = max(0, int(y1))
    x2 = max(0, int(x2))
    y2 = max(0, int(y2))
    x1 = min(w - 1, x1)
    y1 = min(h - 1, y1)
    x2 = min(w, x2)
    y2 = min(h, y2)

    if x2 <= x1 or y2 <= y1:
        return box

    roi = gray[y1:y2, x1:x2]
    if roi.size == 0:
        return box

    blurred = cv2.GaussianBlur(roi.astype(np.float32), (3, 3), 0)
    edges = cv2.Sobel(blurred, cv2.CV_64F, 1, 0, ksize=3)
    edge_mag = cv2.magnitude(edges, np.zeros_like(edges))
    energy = edge_mag.mean(axis=0)

    if energy.size == 0:
        return box

    strong_threshold = float(np.percentile(energy, 90))
    active = np.where(energy >= strong_threshold)[0]
    if active.size == 0:
        active = np.where(energy > np.percentile(energy, 85))[0]
    if active.size == 0:
        return box

    left = int(np.min(active))
    right = int(np.max(active)) + 1
    span = right - left
    if span <= 0:
        return box

    if span < max(8, int(roi.shape[1] * 0.22)):
        return np.asarray([x1, y1, x2, y2], dtype=float)

    pad = max(2, min(12, int(span * 0.3)))
    left = max(0, left - pad)
    right = min(roi.shape[1], right + pad)

    if right - left > roi.shape[1] * 0.75:
        return np.asarray([x1, y1, x2, y2], dtype=float)

    left_x = x1 + left
    right_x = x1 + right
    top_y = y1
    bottom_y = y2
    return np.asarray([left_x, top_y, right_x, bottom_y], dtype=float)


def resolve_overlapping_book_boxes(boxes):
    """Resolve duplicate and adjacent boxes only when they overlap in both dimensions."""
    if boxes is None:
        return np.asarray([], dtype=float)

    arr = np.asarray(boxes, dtype=float)
    if arr.size == 0:
        return arr.reshape((0, 4)) if arr.ndim == 1 else arr
    if arr.ndim == 1:
        arr = arr.reshape((1, -1))
    if arr.shape[1] < 4:
        return arr

    normalized = arr.copy()
    normalized = normalized[np.argsort(normalized[:, 0])]

    merged = []
    for box in normalized:
        duplicate_index = None
        for index, existing in enumerate(merged):
            intersection_width = max(0.0, min(existing[2], box[2]) - max(existing[0], box[0]))
            intersection_height = max(0.0, min(existing[3], box[3]) - max(existing[1], box[1]))
            intersection = intersection_width * intersection_height
            existing_area = max(0.0, existing[2] - existing[0]) * max(0.0, existing[3] - existing[1])
            box_area = max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])
            union = existing_area + box_area - intersection
            if union > 0 and intersection / union >= 0.7:
                duplicate_index = index
                break

        if duplicate_index is None:
            merged.append(box.copy())
        else:
            merged[duplicate_index][:4] = [
                min(merged[duplicate_index][0], box[0]),
                min(merged[duplicate_index][1], box[1]),
                max(merged[duplicate_index][2], box[2]),
                max(merged[duplicate_index][3], box[3]),
            ]

    for index, current in enumerate(merged):
        for previous in merged[:index]:
            overlap_width = min(previous[2], current[2]) - max(previous[0], current[0])
            overlap_height = min(previous[3], current[3]) - max(previous[1], current[1])
            if overlap_width <= 0 or overlap_height <= 0:
                continue

            previous_height = previous[3] - previous[1]
            current_height = current[3] - current[1]
            vertical_overlap = overlap_height / max(1.0, min(previous_height, current_height))
            previous_ratio = previous_height / max(1.0, previous[2] - previous[0])
            current_ratio = (current[3] - current[1]) / max(1.0, current[2] - current[0])
            if vertical_overlap < 0.5 or min(previous_ratio, current_ratio) < 1.0:
                continue

            midpoint = (max(previous[0], current[0]) + min(previous[2], current[2])) / 2.0
            min_width = 4.0
            previous[2] = max(previous[0] + min_width, midpoint)
            current[0] = min(current[2] - min_width, midpoint)

    return np.asarray(merged, dtype=float)


def detect_objects(image, object_class='book', confidence_threshold=0.5):
    """
    Detects objects in an image.

    Parameters
    ----------
    image : numpy.ndarray or str
        The image to process (numpy array or path to image file).
    object_class : str or int
        The class name (e.g., 'book') or yolo class ID (e.g., 73 for books)
    confidence_threshold : float
        Minimum confidence score for detections (0-1)

    Returns
    -------
    object_boxes : numpy.ndarray
        The bounding boxes of the detected objects in format [x1, y1, x2, y2]
    """
    # Make prediction
    results = get_model()(image, conf=confidence_threshold, verbose=False)
    
    # Get the first result (single image)
    result = results[0]

    # YOLO dataset class ID for 'book' is 73
    if isinstance(object_class, str):
        if object_class.lower() == 'book':
            object_class = 73

    # Filter detections by class
    boxes = result.boxes
    class_ids = boxes.cls.cpu().numpy()
    object_indices = np.where(class_ids == object_class)[0]

    if len(object_indices) == 0:
        return np.array([])

    # Get bounding boxes for the specified class
    object_boxes = boxes.xyxy.cpu().numpy()[object_indices]

    if len(object_boxes) == 0:
        return np.array([])

    refined_boxes = []
    for box in object_boxes:
        refined = refine_book_box(image, box)
        if refined is not None:
            refined_boxes.append(refined)

    if not refined_boxes:
        return np.array([])

    resolved_boxes = resolve_overlapping_book_boxes(refined_boxes)
    return np.asarray(resolved_boxes, dtype=float) if len(resolved_boxes) else np.array([])


def detect_objects_with_details(image, object_class='book', confidence_threshold=0.5):
    """
    Detects objects and returns detailed information.

    Parameters
    ----------
    image : numpy.ndarray or str
        The image to process.
    object_class : str or int
        The class name or COCO class ID
    confidence_threshold : float
        Minimum confidence score for detections

    Returns
    -------
    detections : list of dict
        List of detections with boxes, confidence scores, and class info
    """
    results = get_model()(image, conf=confidence_threshold, verbose=False)
    result = results[0]
    
    # Convert class name to ID if needed
    if isinstance(object_class, str):
        if object_class.lower() == 'book':
            object_class = 73
        else:
            class_names = result.names
            object_class = next((k for k, v in class_names.items() if v.lower() == object_class.lower()), None)
            if object_class is None:
                return []

    boxes = result.boxes
    class_ids = boxes.cls.cpu().numpy()
    confidences = boxes.conf.cpu().numpy()
    coordinates = boxes.xyxy.cpu().numpy()

    object_indices = np.where(class_ids == object_class)[0]

    detections = []
    for idx in object_indices:
        box = resolve_overlapping_book_boxes([coordinates[idx]])[0]
        detections.append({
            'box': box,
            'confidence': float(confidences[idx]),
            'class_id': int(class_ids[idx]),
            'class_name': result.names[int(class_ids[idx])]
        })

    return detections


if __name__ == "__main__":
    # Example usage
    import cv2
    
    # Test with an image
    # image = cv2.imread('path/to/your/image.jpg')
    # boxes = detect_objects(image, 'book', confidence_threshold=0.3)
    # print(f"Detected {len(boxes)} books")
    # print(f"Bounding boxes:\n{boxes}")
    
    # Or with detailed info
    # detections = detect_objects_with_details(image, 'book')
    # for i, det in enumerate(detections):
    #     print(f"Book {i+1}: confidence={det['confidence']:.2f}, box={det['box']}")
    
    pass