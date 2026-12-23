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
include CUDA runtime packages. The worker initializes YOLO and PaddleOCR when
it starts; downloaded model files are kept in named Compose volumes and reused
after container recreation. The first worker startup downloads these models.
Removing the volumes (for example, with `podman compose down -v`) removes the
cached files too. The Flask app does not load the ML models.

Metadata lookups run with a small concurrency limit to reduce per-image
latency. The default remains one CPU worker; adding workers can improve
throughput for multiple uploads but increases memory use and may slow down
individual CPU-bound jobs. To compare a smaller detector, set `YOLO_MODEL=11s`
in `.env` and check its detections against representative shelf images before
keeping that setting; `11m` remains the default.

Open [http://localhost:5000](http://localhost:5000). Stop the services with
`Ctrl+C`. The first worker startup may take longer while the YOLO and PaddleOCR
models are downloaded and initialized. Later worker/container restarts reuse
the named model-cache volumes.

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
- `app/pipeline.py` — staged image processing, stage progress, and structured intermediate results
- `app/image_processor.py` — image preprocessing
- `app/object_detector.py` — object detection for books or shelf objects
- `app/text_detector.py` — OCR and text extraction
- `app/book_search.py` — external book metadata retrieval
- `app/utils/config.py` — configuration helpers
