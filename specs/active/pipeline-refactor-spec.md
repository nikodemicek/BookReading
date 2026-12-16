# Feature Spec: Rebuild shelf-image processing into a cohesive pipeline

## 1. Summary

Refactor the current linear image-processing flow into a structured pipeline with explicit processing stages, intermediate data structures, and safer failure handling. The goal is to make the workflow more maintainable, testable, and resilient while preserving the existing user-facing behavior.

## 2. Problem / opportunity

The current implementation performs upload, object detection, OCR, and metadata lookup in a mostly sequential script-like flow. This is simple to understand at first, but it is difficult to debug when one stage fails, hard to extend as the system grows, and brittle when dealing with empty detections, OCR noise, or external API issues.

Current state:
- A single task function orchestrates the processing flow.
- Intermediate outputs are implicit and not strongly typed.
- Errors in a single stage often cause the whole job to fail.
- Metadata lookup logic is coupled to OCR and prompt generation.
- The code is difficult to test at stage boundaries.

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
7. The system shall allow stage-level retries and isolated failure handling.
8. The system shall allow future replacement of detection or OCR implementations without changing the top-level processing flow.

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
  "status": "queued|downloading|detecting|ocr|matching|completed|failed",
  "detected_regions": [],
  "ocr_results": [],
  "matched_books": [],
  "errors": []
}
```

### Background job contract
- Queue: existing Redis/RQ queue used by the app
- Task arguments: `(file_key, bucket_name, job_id)`
- Timeout: keep existing RQ job timeout but add stage-level resilience

## 10. State and behavior

- Initial state: job queued and accepted by Flask
- Downloading state: image is retrieved from S3
- Detecting state: object detector runs against the image
- OCR state: text is extracted from each candidate region
- Matching state: OCR strings are normalized and mapped to likely book titles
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
- The refactor must preserve current end-user behavior but make the implementation easier to evolve.
- Future improvements may replace OCR or matching components without changing the outer API.

## 13. Acceptance criteria

- [ ] Given an uploaded shelf image, when the job starts, then the application tracks stage-by-stage processing state.
- [ ] Given a single ROI OCR failure, when the rest of the ROIs are valid, then the pipeline continues and returns the successful results.
- [ ] Given no detected book regions, when the detection stage completes, then the app returns a meaningful empty-result payload instead of crashing.
- [ ] Given external metadata lookup fails, when the pipeline reaches that stage, then OCR results are preserved and the error is recorded.
- [ ] Given a new detection or OCR backend is introduced, when the pipeline is swapped, then the job orchestration still functions without a total app rewrite.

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

- [ ] Define the processing result data model
- [ ] Create the pipeline orchestrator
- [ ] Split detection, OCR, and matching into service classes
- [ ] Add stage-level status tracking
- [ ] Add graceful failure handling for empty results and partial OCR failures
- [ ] Run integration tests on representative shelf images
- [ ] Validate the refactor against the spec
