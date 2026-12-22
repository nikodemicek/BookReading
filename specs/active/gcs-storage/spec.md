# Feature: Google Cloud Storage backend

## Outcome

Use the user's private Google Cloud Storage bucket for shelf image uploads and
worker downloads when running the app locally in Compose.

## Scope

- In: Replace S3 upload/download calls with the Google Cloud Storage SDK;
  provide read-only service-account credentials to both Compose services;
  document local configuration.
- Out: Changing the image-processing pipeline, making the bucket public, or
  configuring object lifecycle retention.
- Assumptions or constraints: The bucket name is `book-scanner-bucket` in the
  user's local `.env`. Credentials remain local and are not committed.

## Requirements and scenarios

- **R1 — Private bucket access:** The app and worker use Application Default
  Credentials to access the configured GCS bucket.
- **AC1 — Upload and process:** Given valid credentials and a bucket with
  `Storage Object User` access, an uploaded image is stored and the worker can
  download it by bucket and object name.
- **AC2 — No public access:** The storage integration does not require public
  bucket permissions.

## Approach and tasks

- Approach: Use `google-cloud-storage` for both operations and mount the local
  service-account JSON read-only into the app and worker containers.
- [x] **T1** — Replace S3 upload/download operations and dependencies (`R1`).
- [x] **T2** — Configure protected Compose credentials and update local setup
  documentation (`R1`, `AC2`).
- [x] **T3** — Add mocked storage tests and validate the app suite (`AC1`).

## Verification expectations

- Automated checks: Unit tests assert the correct GCS bucket/object operations.
- Focused command: `poetry check --lock` and `pytest tests/test_storage.py`.
- Manual or deployment check: With a bucket-scoped service account, upload an
  image and verify the worker can read it.

## Open questions / decisions

- Storage backend decision: use the existing GCS bucket (user selected).

## Closeout

- Verified acceptance IDs: AC2; the app and worker use mocked GCS operations for
  AC1. A live bucket upload/download remains to be verified after credentials
  are configured.
- Commands and results: `poetry check --lock` passed; `poetry run pytest
  tests/test_storage.py tests/test_pipeline.py` passed (16 tests); Python
  compile/import checks passed with `REDIS_URL` configured.
- Deviations or follow-ups: Run the manual GCS upload/worker-read check after
  creating the bucket-scoped service account key.
