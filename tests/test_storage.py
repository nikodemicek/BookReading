from io import BytesIO
from unittest.mock import Mock, patch

from app.storage import download_image, upload_image


@patch("app.storage.storage.Client")
def test_upload_image_writes_to_the_requested_gcs_object(client_factory):
    client = Mock()
    bucket = Mock()
    blob = Mock()
    client_factory.return_value = client
    client.bucket.return_value = bucket
    bucket.blob.return_value = blob
    image_file = BytesIO(b"image data")

    upload_image(image_file, "book-scanner-bucket", "shelf.jpg", "image/jpeg")

    client.bucket.assert_called_once_with("book-scanner-bucket")
    bucket.blob.assert_called_once_with("shelf.jpg")
    blob.upload_from_file.assert_called_once_with(
        image_file,
        rewind=True,
        content_type="image/jpeg",
    )


@patch("app.storage.storage.Client")
def test_download_image_reads_the_requested_gcs_object(client_factory):
    client = Mock()
    bucket = Mock()
    blob = Mock()
    blob.download_as_bytes.return_value = b"image data"
    client_factory.return_value = client
    client.bucket.return_value = bucket
    bucket.blob.return_value = blob

    image_data = download_image("book-scanner-bucket", "shelf.jpg")

    client.bucket.assert_called_once_with("book-scanner-bucket")
    bucket.blob.assert_called_once_with("shelf.jpg")
    assert image_data == b"image data"
