# docs/

- **porting-hermes-pi.md** — Cross-harness porting design doc (Hermes Agent + pi). Documents the mapping of Claude Code constructs to Hermes and pi equivalents, the shared single-SKILL.md strategy, deployment layout, eval adapter design, and per-platform acceptance gates.
- **host-contract.md** — Host-owned decision transaction, one-use receipt, append-only authority store, independent outcome verification and advisory fallback boundaries for Claude Code, pi and Hermes.
- **adapter-parity.md** — Ask-adapter parity: opaque option IDs, menu revisions, descriptions/tradeoffs, distinct Other, cancellation/expiry/UI-error states, clarification markers and hook limits.
- **install-troubleshooting.md** — Recovery actions for stale Hermes shadows, missing skill dirs, broken pi links, missing extensions, duplicate discovery and runtime prerequisites.
- **phase11-measurement.md**, **phase12-evidence.md**, **phase13-evidence.md**, **phase14-sensitivity.md**, **phase14-preferences.md**, **phase15-evidence.md**, **phase16-evidence.md** — Per-phase verification evidence, frozen-verifier provenance, and explicit UNVERIFIED live/external evidence.
- **study-preregistration.md** / **study-preregistration.json** — Preregistered reference-decision and participant study design; external human/blinded evidence is UNVERIFIED.
- **release-qualification.md** — Multi-host qualification gates, power references, promotion/rollback and release checklist; current live multi-host evidence is UNVERIFIED/UNQUALIFIED.
- **review-2026-09-04/** — Five-model adversarial review evidence. Contains the review brief (`BRIEF.md`), verbatim model responses (`out-gemini.md`, `out-glm.md`, `out-grok.md`, `out-kimi.md`, `out-luna.md`), and the provider config used to run them (`pi-models.json`).
- **review-2026-11-11/** — External critique of the README demo (`CRITIQUE.md`, as recorded; possibly incomplete) and the phased plan answering it (`PLAN.md`, revision 2): reproduced findings, verdict per point, a held-out benchmark baseline, and per-phase exit criteria gated on Wilson bounds.
