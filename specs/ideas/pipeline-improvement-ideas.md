# Ideas: pipeline and workflow improvements

## 1. Pipeline refactor
- Replace the monolithic sequential job function with a proper staged pipeline object.
- Track per-stage status and preserve intermediate results for debugging.
- Separate image loading, object detection, OCR, matching, and metadata enrichment into independent components.

## 2. OCR quality improvements
- Normalize OCR output before title matching.
- Remove shelf metadata such as ISBN, review text, publisher names, and repetitive noise.
- Preprocess ROIs before OCR with grayscale conversion, denoising, resizing, and thresholding.

## 3. Performance improvements
- Parallelize OCR across each detected book region.
- Reduce duplicate model calls and cache matching results for repeated text strings.
- Measure time spent per stage and identify bottlenecks.

## 4. Matching and metadata reliability
- Improve title normalization before calling the metadata service.
- Reduce reliance on brittle scraping for Goodreads.
- Prefer a more stable metadata source or a controlled fallback strategy.

## 5. Operational hardening
- Log stage-by-stage timings and counts.
- Add partial-failure handling so one OCR failure does not kill the whole job.
- Return structured results that support easier debugging and monitoring.

## 6. Model upgrades and benchmarking
- Benchmark YOLOv8m against lighter and heavier variants.
- Evaluate OCR alternatives for speed and quality.
- Compare accuracy on real shelf images before choosing the next model upgrade.

## 7. Validation ideas
- Build an end-to-end smoke test using a sample shelf image.
- Save representative outputs for successful and failed jobs.
- Use these as regression fixtures for future changes.
