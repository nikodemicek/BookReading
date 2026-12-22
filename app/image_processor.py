import numpy as np
import cv2
from app.storage import download_image

def process_image_in_memory(file_key, bucket_name):
    """
    Fetch an image from Google Cloud Storage and process it in memory.
    """
    image_content = download_image(bucket_name, file_key)

    # Convert the image data to a numpy array
    image_array = np.asarray(bytearray(image_content), dtype=np.uint8)

    # Use OpenCV to read the image data
    image = cv2.imdecode(image_array, -1)  # The '-1' flag tells OpenCV to read the image as is (including alpha channel if present)
    
    return image