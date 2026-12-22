from google.cloud import storage


def upload_image(file_obj, bucket_name, object_name, content_type=None):
    blob = storage.Client().bucket(bucket_name).blob(object_name)
    blob.upload_from_file(
        file_obj,
        rewind=True,
        content_type=content_type,
    )


def download_image(bucket_name, object_name):
    blob = storage.Client().bucket(bucket_name).blob(object_name)
    return blob.download_as_bytes()
