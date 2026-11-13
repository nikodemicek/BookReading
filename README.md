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

## Typical workflow

1. Draft a spec before implementation.
2. Define user need, requirements, and acceptance criteria.
3. Break the work into tasks linked to the affected modules.
4. Implement the feature or fix.
5. Validate against the spec and test the user-visible behavior.

## Key modules

- `app/main.py` — Flask routes and upload flow
- `app/tasks.py` — background job orchestration
- `app/image_processor.py` — image preprocessing
- `app/object_detector.py` — object detection for books or shelf objects
- `app/text_detector.py` — OCR and text extraction
- `app/book_search.py` — external book metadata retrieval
- `app/utils/config.py` — configuration helpers
