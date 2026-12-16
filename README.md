# BookReading

BookReading is a Flask-based image-processing app that uploads files to S3, processes them through a Redis/RQ task queue, and extracts book-related text and metadata from shelf images.

## Project overview

- Flask web app for uploading images and polling job status
- Background image processing using Redis Queue
- S3-backed storage for uploads
- OCR and object detection pipeline for identifying books on shelves
- Book metadata lookup and result ranking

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
