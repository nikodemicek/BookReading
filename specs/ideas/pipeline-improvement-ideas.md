# Ideas: pipeline and workflow improvements

This is an exploratory backlog, not a commitment or implementation spec. Before
starting related work, check this list for overlap. Check an item off only when
the behavior is implemented and verified; update or split items as scope becomes
clear. Some pipeline instrumentation and concurrent metadata lookups already
appear in the current worktree, but still need verification before being marked
complete.

## 1. Pipeline refactor
- [x] Replace the monolithic sequential job function with a staged pipeline.
- [x] Track per-stage status and preserve useful intermediate results for debugging.
- [x] Separate image loading, object detection, OCR, matching, and metadata enrichment into independent components.

The implementation and automated coverage are in place. Representative-image
and live-worker validation remain open in
[`pipeline-refactor-spec.md`](../active/pipeline-refactor-spec.md).

## 2. OCR quality improvements
- [x] Normalize OCR formatting while preserving recognized text, punctuation, line boundaries, and metadata cues before title inference.
- [x] Pass author, publisher/imprint, ISBN, review, edition, and other recognized cues through to the LLM; do not strip shelf text before inference.
- [x] Preprocess regions of interest before OCR with grayscale conversion, blur/contrast enhancement, downscaling of oversized regions, padding, and conditional thresholding.
- [x] Add a PaddleOCR quality check on two reference regions from a bundled shelf-image fixture, comparing preprocessed OCR against raw-crop OCR and checking that metadata cues remain available.
- [ ] Expand quality validation across more shelf images and conditions; the bundled image test runs when PaddleOCR models are cached and skips rather than downloading them in a test run.

## 3. Performance improvements
- [ ] Parallelize OCR across detected book regions where it improves measured latency.
- [ ] Reduce duplicate model calls and cache matching results for repeated text strings.
- [ ] Measure time spent per stage and use it to identify bottlenecks.

## 4. Matching and metadata reliability
- [ ] Improve title normalization before calling the metadata service.
- [ ] Reduce reliance on brittle scraping for Goodreads.
- [ ] Prefer a more stable metadata source or a controlled fallback strategy.
- [ ] Improve displayed author and rating data, including clear handling of missing, uncertain, or mismatched metadata.
- [ ] Make matching quality and metadata provenance visible enough to distinguish a confident match from a fallback.

## 5. Operational hardening
- [ ] Log stage-by-stage timings and counts.
- [ ] Add partial-failure handling so one OCR failure does not kill the whole job.
- [ ] Return structured results that support easier debugging and monitoring.

## 6. Model upgrades and benchmarking
- [ ] Benchmark YOLOv8m against lighter and heavier variants.
- [ ] Evaluate OCR alternatives for speed and quality.
- [ ] Compare accuracy on representative shelf images before choosing a model upgrade.

## 7. Validation ideas
- [ ] Build an end-to-end smoke test using a sample shelf image.
- [ ] Save representative outputs for successful and failed jobs.
- [ ] Use these as regression fixtures for future changes.

## 8. Product and UX ideas
- [ ] Improve the interface beyond its intentionally minimal current presentation.
- [ ] Add an attractive loading experience that communicates real pipeline stages and gives useful feedback while external lookups are pending. Avoid suggesting precise percentage progress unless it can be measured reliably.
- [ ] Improve the current results presentation alongside metadata quality, especially unknown or incorrect author names and ratings.
- [ ] Let people try the app without an account initially, then consider sign-in or usage limits when guest usage becomes substantial. Define the limits and user experience before implementation.
- [ ] Explore optional donations or a non-mandatory Stripe payment flow to test willingness to support the service before making payment a requirement.

## 9. Scan analytics and future enrichment
- [ ] Explore recording aggregate book-scan statistics from lookup results, using stable identifiers such as ISBN or Google Books volume ID when available.
- [ ] Define how to count successful, ambiguous, duplicate, and unmatched scans so the stats are useful rather than implying every lookup is correct.
- [ ] Minimize collected data: prefer book-level aggregate events over uploaded images, raw OCR, or account-identifying data; decide retention and disclose collection to users.
- [ ] Check Google Books terms and applicable privacy requirements before storing or reusing lookup data, particularly for future affiliate-link opportunities.
- [ ] Use validated scan trends to inform future UI enrichment and affiliate-link experiments.

## 10. API boundaries and performance
- [ ] Evaluate whether any pipeline stages should become separate network APIs, using measured latency, throughput, scaling needs, and operational cost to make the decision.
- [ ] Do not assume splitting Python modules into HTTP services will make an individual scan faster: network calls, serialization, and service coordination can add latency. Prefer separate services only where independent scaling, parallel execution, isolation, or deployment justifies that overhead.
- [ ] Compare service boundaries with the existing in-process pipeline, background RQ jobs, and concurrent metadata lookups before choosing an architecture.
