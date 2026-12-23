# Feature: Reduce cold starts and processing latency

## Outcome

Keep ML model downloads out of the web process, avoid repeated model downloads
after container recreation, reduce serial metadata-lookup latency, and correlate
stage timings with their RQ jobs without changing book-result behavior.

## Scope

- In: lazy model loading, worker startup warm-up, persistent worker model-cache
  volumes, bounded concurrent metadata requests with timeouts, PaddleOCR batch
  inference with per-region sequential fallback, job-ID logging, and focused
  documentation/tests.
- Out: changing the default YOLO model without accuracy measurements, scaling
  the number of CPU workers, or removing Goodreads enrichment.

## Requirements and scenarios

- **R1 — Worker-owned models:** Importing the Flask application must not
  initialize OCR or detection models.
- **R2 — Reusable model files:** Worker model caches must survive container
  recreation; model initialization errors must remain visible.
- **R3 — Faster independent lookups:** Enrichment lookups run with bounded
  concurrency, preserve input order, and use explicit network timeouts.
- **R4 — OCR batching with isolation:** OCR batches detected regions when
  supported, and falls back to per-region OCR if batch inference fails so a
  single failed region does not discard other results.
- **R5 — Correlated timings:** Pipeline timings include the RQ job ID.
- **AC1:** Importing `app.main` does not import model-owning modules.
- **AC2:** Batch OCR results preserve region order; a failed batch retries each
  region independently.
- **AC3:** Metadata lookups overlap, retain input order, and pass timeouts to
  HTTP requests.
- **AC4:** Worker startup initializes both models and Compose mounts persistent
  cache volumes.

## Approach and tasks

- Approach: keep normalization helpers lightweight, initialize cached models
  explicitly in the worker, persist only worker caches, batch OCR with a
  sequential fallback, and use a small thread pool for external lookups.
- [x] **T1** — Separate utility imports and make model initialization lazy
  (`R1`, `R2`); verify app imports and model accessor tests.
- [x] **T2** — Warm models in the worker and persist caches (`R2`); inspect
  Compose configuration and startup logs.
- [x] **T3** — Batch OCR with fallback and carry RQ job IDs (`R4`, `R5`); run
  pipeline regression tests.
- [x] **T4** — Parallelize metadata enrichment with request timeouts (`R3`);
  run focused book-search tests.
- [x] **T5** — Update operations guidance and close out the spec.

## Verification expectations

- Automated checks: focused pipeline, book-search, and runtime-import tests.
- Focused command: `.\.venv\Scripts\python.exe -m pytest tests\test_pipeline.py tests\test_book_search.py tests\test_runtime_loading.py -q`
- Manual check: recreate Compose containers and confirm models are not
  downloaded again while named cache volumes remain.

## Open questions / decisions

- Keep `yolo11m` as the default until smaller-model accuracy is compared on
  representative shelf images.
- Keep one CPU worker by default; additional workers are a throughput decision
  that requires memory/CPU measurements.

## Closeout

- Verified acceptance IDs: AC1, AC2, and AC3 passed automated tests. AC4's
  Compose YAML and worker warm-up configuration were verified; live container
  startup was unavailable because Podman is not installed in this environment.
- Commands and results:
  - Full test suite: 26 passed.
  - Python compile check: passed.
  - Compose YAML/cache-mount check: passed.
  - `Image.jpg` local OCR comparison: 15 regions; batched output matched the
    sequential output; 30.840s batched vs. 32.156s sequential in this run.
- Deviations or follow-ups: real-container cache persistence requires a manual
  check in the user's Podman/Docker environment. Keep `yolo11m` as default
  until a smaller model is validated against representative images.
