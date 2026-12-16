# Spec-driven development

Specs here are working agreements between the person requesting a change and
the person or coding agent implementing it. Keep them small, concrete, and
editable as understanding improves. A spec should clarify behavior and how to
prove it; it should not try to predict every file or code detail up front.

## Choose the lightest workflow

- **Small, low-risk change:** capture the expected behavior in the issue or
  conversation, add/update a focused test, and implement. No separate spec file
  is needed.
- **Feature or cross-module change:** create `specs/active/<slug>/spec.md` from
  the feature template. Keep the approach and task checklist in that file when
  they fit; add separate `plan.md` or `tasks.md` only when design detail or
  execution complexity warrants it.
- **Bug fix:** use the bug template when reproduction or root cause is unclear,
  the impact is material, or the fix crosses components. Otherwise, a
  regression test and short fix note are enough.
- **Unclear idea:** put it in `specs/ideas/` while researching or asking
  questions; do not make a speculative implementation plan look like a
  commitment.

## Feature workflow

1. **Explore:** inspect the existing behavior and nearby code; identify
   constraints and ask only questions that change scope or behavior.
2. **Specify:** write outcome, scope, and concrete scenarios in `spec.md`.
   Label requirements `R1`, `R2` and acceptance checks `AC1`, `AC2` when this
   makes implementation and verification easier to trace.
3. **Plan and task:** add the chosen approach and a short, ordered checklist to
   the spec. Split either into `plan.md` or `tasks.md` only when it becomes
   unwieldy in the spec or needs independent review/execution. State
   dependencies only when real.
4. **Implement and verify:** update artifacts when decisions change; run
   focused tests first, then any broader checks warranted by the change.
   Record results, limitations, and follow-ups, then move the folder to
   `specs/archived/`.

For a complex bug fix, use `bugfix-spec-template.md` as `spec.md` and add a
separate plan or task list only if useful. Small changes do not need separate
planning artifacts. Avoid duplicating the same plan in an issue, a spec, and
chat.

## Project context to consider

Call out the affected boundary only when relevant:

- Flask routes and upload/polling behavior in `app/main.py`
- Redis/RQ jobs in `app/tasks.py` and `app/worker.py`
- S3 and image loading in `app/image_processor.py`
- Detection, OCR, and metadata in `app/object_detector.py`,
  `app/text_detector.py`, and `app/book_search.py`
- Configuration and deployment in `app/utils/config.py`, `Dockerfile`, and
  `docker-compose.yml`

For cross-boundary changes, specify the data passed between components and
observable failure behavior. For ML/CV changes, include representative input
images, quality criteria, and inference/performance constraints when applicable.
Never put credentials, private images, or other sensitive material in specs.

## Layout

```text
specs/
  active/
    <change>/
      spec.md   # required: behavior, boundaries, approach, checks, small tasks
      plan.md   # optional: detailed design for complex changes
      tasks.md  # optional: longer or independently executed task breakdown
  ideas/        # uncommitted questions and opportunities
  archived/     # completed specs and decisions
  templates/
    feature-spec-template.md
    bugfix-spec-template.md
    plan-template.md
    tasks-template.md
```

## References and rationale

This repo adopts the practices that best fit a small, existing codebase:
iterative specs, concrete scenarios, explicit verification, and small artifacts.
It does not adopt a separate CLI or mandatory phase gates; add tooling only if
the workflow friction justifies the maintenance cost.

- [GitHub Spec Kit](https://github.com/github/spec-kit) — staged spec, plan,
  tasks, implementation, and convergence workflow; customizable for a project.
- [OpenSpec](https://github.com/Fission-AI/OpenSpec) — brownfield-friendly,
  iterative change artifacts and requirement scenarios; emphasizes fluid
  collaboration over rigid phases.

Use the templates in `specs/templates/` as starting points, not forms that must
be filled out mechanically.
