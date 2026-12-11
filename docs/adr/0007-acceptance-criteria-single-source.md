# ADR-0007: Acceptance criteria live only in `03-Acceptance-Criteria.md`

## Status
Accepted (2026-11-29)

## Context
The same acceptance criteria were kept in two files: headline ACs in `02-User-Stories.md` and the full
Given/When/Then set in `03-Acceptance-Criteria.md`. They drifted (different numbers and seed counts). Test names
did not say which AC they prove, so traceability for the assessment ("testing evidence", learner brief §5) had to be
reconstructed by hand.

## Decision
- ACs exist only in [03-Acceptance-Criteria.md](../03-Acceptance-Criteria.md). Stories, specs and other documents
  link to the AC section instead of copying criteria.
- New ACs get the next free ID in their story (`AC-<story>.<n>`); IDs are never reused.
- Tests carry the AC ID: pytest `test_ac_<story>_<n>_<what>`, Vitest `it("AC-<story>.<n> …")`.
- [09-Test-Evidence.md](../09-Test-Evidence.md) holds the AC → test traceability table, built by searching test
  names for the IDs.

## Consequences
- One place to change when behaviour changes (CLAUDE.md definition of done).
- Older tests named before this rule are listed as "not yet traced" in `09` until renamed; renaming must not weaken
  a test.

## Source
[03-Acceptance-Criteria.md](../03-Acceptance-Criteria.md) "Follow-up to this rewrite"; CC-01 §8 (test naming);
[CC-02](../specs/CC-02-documentation-maintenance.md) approved 29 Nov 2026.
