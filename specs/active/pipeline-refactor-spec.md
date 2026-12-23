# Feature Spec: Rebuild shelf-image processing into a cohesive pipeline

## 1. Summary

Refactor the image-processing flow into explicit, independently injectable stages, preserve structured intermediate results, and surface trustworthy stage progress to the polling endpoint. The goal is to make the workflow more maintainable, testable, and resilient while preserving the book-results experience.

## 2. Problem / opportunity

The current implementation performs upload, object detection, OCR, and metadata lookup in a mostly sequential script-like flow. This is simple to understand at first, but it is difficult to debug when one stage fails, hard to extend as the system grows, and brittle when dealing with empty detections, OCR noise, or external API issues.

Current state:
- A staged pipeline and component adapters exist, but the job task flattens or drops much of the structured result.
- Title inference and external metadata enrichment are combined in one lookup function and one pipeline stage.
- The polling endpoint reports only a generic processing state while the job runs.
- The pipeline needs explicit per-stage outcomes and a tested way to retain partial results on failures.

User impact:
- Job failures are harder to diagnose.
- Partial results are not surfaced cleanly.
- Metadata and OCR quality suffer from brittle downstream logic.
- Future features, such as better matching or alternate OCR backends, will be harder to add safely.

## 3. Goal

Create a modular processing pipeline that executes shelf-image analysis in a clear, staged flow with explicit status tracking, structured results, and graceful degradation when individual stages fail.

## 4. Non-goals

- Replacing the entire Flask application architecture
- Introducing a full event-driven system immediately
- Rewriting the UI in a new framework
- Replacing all external services at once

## 5. Users and actors

- End user: uploads a shelf image and receives book results
- App operator: monitors job status and errors
- Internal services: Redis job queue, S3 storage, OCR, object detection, and metadata APIs

## 6. Functional requirements

1. The system shall process each uploaded shelf image through a clearly defined pipeline.
2. The system shall track a processing state for each job.
3. The system shall return structured intermediate data for detection and OCR stages.
4. The system shall continue processing valid ROIs even when one ROI fails OCR.
5. The system shall return a meaningful empty-result response when no books are detected.
6. The system shall degrade gracefully if metadata lookup fails.
7. The system shall preserve useful OCR and candidate data when matching or metadata enrichment fails.
8. The system shall allow future replacement of detection, OCR, matching, or enrichment implementations without changing the top-level processing flow.
9. The system shall expose the active stage and stage outcomes while the background job is running.

## 7. User flow

1. User uploads an image through the Flask app.
2. The app stores the file in S3 and enqueues a background job.
3. The worker loads the image and begins the pipeline.
4. The pipeline detects book-like regions in the image.
5. OCR extracts text from each ROI.
6. OCR text is normalized and matched against likely book titles.
7. Metadata is enriched from external sources.
8. The app returns a structured result payload to the user or polling endpoint.

## 8. Affected modules

- `app/main.py`
- `app/tasks.py`
- `app/pipeline.py`
- `app/image_processor.py`
- `app/object_detector.py`
- `app/text_detector.py`
- `app/book_search.py`
- configuration and environment setup

## 9. Data contracts and interfaces

### Input
- `file_key`: S3 object key for the uploaded image
- `bucket_name`: S3 bucket name
- `job_id`: unique job identifier

### Output
```
{
  "job_id": "string",
  "status": "queued|downloading|detecting|ocr|matching|enriching|completed|failed",
  "stage_history": [],
  "stage_statuses": {},
  "stage_timings": {},
  "detected_regions": [],
  "ocr_results": [],
  "matched_candidates": [],
  "matched_books": [],
  "errors": []
}
```

`stage_statuses` maps each pipeline stage to `pending`, `running`,
`completed`, `failed`, or `skipped`.

### Background job contract
- Queue: existing Redis/RQ queue used by the app
- Task arguments: `(file_key, bucket_name)`; use the current RQ job ID for correlation
- Retain the structured result using the existing RQ result TTL
- Store only status, stage timings, and errors in live RQ progress metadata; return intermediate OCR and candidate details with the final structured result
- Timeout: keep existing RQ job timeout; isolate failures by stage, without promising per-stage retries

## 10. State and behavior

- Initial state: job queued and accepted by Flask
- Downloading state: image is retrieved from S3
- Detecting state: object detector runs against the image
- OCR state: text is extracted from each candidate region
- Matching state: OCR strings are normalized and mapped to likely book titles
- Enriching state: likely titles are enriched with external metadata
- Skipped state: later stages are marked `skipped` when no detections or candidates make them applicable
- Completed state: metadata results and ranked books are assembled
- Failed state: processing aborts due to a terminal error, with collected error details preserved

## 11. Edge cases and failure modes

- No objects detected in the image
- OCR returns empty text for a box
- One ROI fails OCR while others succeed
- Invalid or corrupted uploaded image
- S3 object retrieval fails
- External metadata service fails or times out
- Class ID mismatch or detector misclassification
- Empty or malformed response from metadata service

## 12. Constraints and assumptions

- The app will continue to use Flask + Redis/RQ for background processing.
- The current YOLO + PaddleOCR stack will remain the initial baseline.
- The refactor must preserve book-result behavior while moving the polling endpoint to a structured result contract; the bundled UI must consume that contract.
- Future improvements may replace OCR or matching components without changing the outer API.

## 13. Acceptance criteria

- [x] Given an uploaded shelf image, when the job runs, then the application exposes active stage and per-stage outcomes.
- [x] Given a single ROI OCR failure, when the rest of the ROIs are valid, then the pipeline continues and returns the successful results.
- [x] Given no detected book regions, when the detection stage completes, then the app returns a meaningful empty-result payload instead of crashing.
- [x] Given metadata enrichment fails, when the pipeline reaches that stage, then inferred candidates are preserved and the error is recorded.
- [x] Given a new detector, OCR, matcher, or enricher implementation is injected, when the pipeline runs, then the orchestration remains unchanged.

## 14. Test plan

### Manual checks
- Process a known shelf image with multiple books
- Process a shelf image with no clear books
- Process a corrupted or low-contrast image
- Trigger a metadata lookup failure and confirm graceful degradation

### Automated checks
- Unit test for detection result normalization
- Unit test for OCR result cleaning
- Unit test for empty-detection fallback
- Unit test for metadata lookup fallback behavior
- Integration test for a full pipeline execution on a sample image

### Observability
- Log each pipeline stage with timing and result counts
- Log the number of detected regions and OCR results
- Capture external service failure messages and job metadata

## 15. Rollout / operational notes

- This change is primarily internal and should be low-risk if the public inputs/outputs remain compatible.
- Add stage logs before rolling out to production to understand timing and failure patterns.
- Preserve a rollback path by keeping the legacy task function until validation is complete.
- Validate with real image samples before considering any model swap or inference optimization.

## 16. Open questions

- Should the system return partial results even when one metadata lookup fails?
- Do we want per-stage retries or only per-job retries?
- Should we explicitly store intermediate artifacts in Redis or S3 for debugging?
- Is the current YOLO class mapping always consistent across images and datasets?

## 17. Implementation checklist

- [x] Define the processing result data model
- [x] Create and test the pipeline orchestrator and injectable stage adapters
- [x] Split title matching from metadata enrichment
- [x] Add per-stage status tracking and correlated timing
- [x] Persist progress and structured intermediate results through the RQ task and polling endpoint
- [x] Add graceful failure handling for empty results and partial OCR or enrichment failures
- [ ] Run integration tests on representative shelf images and verify the loading messages against a live worker
- [ ] Decide whether stage-level retries or persisted intermediate artifacts are needed; these remain out of scope until there is an operational need
