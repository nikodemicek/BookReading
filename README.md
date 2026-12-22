# BookReading

BookReading is a Flask-based image-processing app that uploads files to Google Cloud Storage, processes them through a Redis/RQ task queue, and extracts book-related text and metadata from shelf images.

## Project overview

- Flask web app for uploading images and polling job status
- Background image processing using Redis Queue
- Google Cloud Storage for uploads
- OCR and object detection pipeline for identifying books on shelves
- Book metadata lookup and result ranking

## Run locally with Compose

Start Docker Desktop with Linux containers enabled, or start a Podman machine
with a Compose provider available. Create a Google Cloud service account with
the **Storage Object User** role on your bucket. Download its JSON key to
`secrets/gcp-service-account.json` (create `secrets/` if needed). Keep this
file private; the `secrets/` directory is excluded from Git and the container
build context.

Create a local `.env` file containing the app's configuration:

- `FLASK_SECRET_KEY`
- `BUCKET_NAME` (for example, `book-scanner-bucket`)
- `OPENAI_API_KEY` (or `OPEN_AI_KEY`)
- `GOOGLE_BOOKS_KEY` (or `GOOGLE_API_KEY`)

Compose starts Redis locally and sets `REDIS_URL` for the web and worker
containers automatically. It mounts the service-account key read-only and sets
`GOOGLE_APPLICATION_CREDENTIALS` inside both containers. The bucket does not
need to be public. Set `BUCKET_NAME=book-scanner-bucket` in `.env`. From the
repository root, build and start the app:

```powershell
podman compose up --build
# Or, with Docker:
docker compose up --build
```

The container uses CPU-only PyTorch; it does not require NVIDIA drivers or
include CUDA runtime packages.

Open [http://localhost:5000](http://localhost:5000). Stop the services with
`Ctrl+C`. The first image-processing job may take longer while the YOLO model
is downloaded and initialized. The first container startup may also take
longer while PaddleOCR downloads and initializes its model.

## Spec-driven development

Use the project specs as the source of truth for new work.

- Start here: [specs/README.md](specs/README.md)
- Feature template: [specs/templates/feature-spec-template.md](specs/templates/feature-spec-template.md)
- Bugfix template: [specs/templates/bugfix-spec-template.md](specs/templates/bugfix-spec-template.md)
- Plan template: [specs/templates/plan-template.md](specs/templates/plan-template.md)
- Tasks template: [specs/templates/tasks-template.md](specs/templates/tasks-template.md)
- Coding-agent guidance: [AGENTS.md](AGENTS.md)

For a feature, capture the user outcome and testable scenarios before coding.
Keep the approach and a short task checklist in the spec; split them into
separate plan/tasks files only when useful. For a small bug fix, a concise
reproduction and regression test may be enough. Close specs with verification
results.

## Key modules

- `app/main.py` — Flask routes and upload flow
- `app/tasks.py` — background job orchestration
- `app/image_processor.py` — image preprocessing
- `app/object_detector.py` — object detection for books or shelf objects
- `app/text_detector.py` — OCR and text extraction
- `app/book_search.py` — external book metadata retrieval
- `app/utils/config.py` — configuration helpers
