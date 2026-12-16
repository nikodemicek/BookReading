# Guidance for coding agents

## Start with the repository

- Read `README.md` and inspect the relevant code/tests before proposing or
  changing behavior.
- For a scoped feature or cross-component change, read its `spec.md` and any
  optional `plan.md` or `tasks.md` in `specs/active/<change>/`; follow
  `specs/README.md` for when and how to create them.
- Treat repository code and tests as authoritative over stale spec assumptions.
  Update the spec when implementation reveals a material requirement change.

## Make changes safely

- Keep changes surgical and preserve existing interfaces unless the request
  explicitly changes them.
- For bug fixes, add a focused regression test. For features, map important
  acceptance scenarios to tests or explicit manual checks.
- Prefer existing helpers and project conventions. Avoid new dependencies,
  broad refactors, and boilerplate that do not directly improve the requested
  outcome.
- Do not overwrite or discard unrelated work in the working tree.
- Never put credentials, private image data, or other secrets in tracked files.

## Verify and report

- Run the smallest relevant test command first. The project test suite can be
  run with `.\.venv\Scripts\python.exe -m pytest`.
- Run broader checks when the change affects shared behavior or the focused
  tests expose risk.
- Report changed files, verification commands/results, and any unverified
  behavior or follow-up work.

