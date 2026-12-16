# Tasks: [feature name]

Keep tasks small enough to verify independently. Link each task to a requirement
or acceptance check from `spec.md`.

- [ ] **T1** — [implementation step] (`R1` / `AC1`)
  - Depends on: none
  - Verify: [focused test or check]
- [ ] **T2** — [implementation step] (`R2` / `AC2`)
  - Depends on: `T1`
  - Verify: [focused test or check]
- [ ] **T3** — Run final verification and update docs (`AC1`, `AC2`)
  - Depends on: `T1`, `T2`
  - Verify: [command and expected result]

## Closeout

- [ ] All acceptance checks verified
- [ ] Spec and plan reflect material changes made during implementation
- [ ] Remaining work recorded as follow-up
