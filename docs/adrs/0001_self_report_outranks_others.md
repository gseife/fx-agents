# 1. A person's own statement outranks what others say about them

Date: 2026-12-01

## Status

Accepted

## Context

DreamRAG decided which value of a one-value slot (such as `livesIn`) is current by date alone: the later
date wins, and two different values on the same date are a conflict. Who said it was stored on every
memory (`dr#saidBy`) and shown in every proof, but no rule read it.

Measured on the bundled runs (Part A findings M1, M3, T1, C1):
- Rumour questions: a later third-party claim ("George lives in Fribourg now", said by Carol) replaced
  George's own statement. The exact route answered 140 of 140 wrong across all runs, each with a valid proof.
- Conflict questions: the person's own statement and someone else's on the same day were always a conflict.
  The exact route abstained on 139 of 140.
- Anyone could overwrite facts about anyone with the same authority as the person's own words.

## Decision

On a one-value slot a self-report (`dr#saidBy` = `dr#about`) outranks other speakers' claims:

- Same day: the other claim does not count, silently. No conflict, nothing to ask.
- Later: the other claim does not replace the self-report and is not current. It stays visible: the exact
  route's answer names it as a newer claim, with speaker, value, date and message id ("A newer claim: bob
  said Basel on 2026-09-20 (u3). The rules keep dana's own statement."). Search labels the line `outranked`.
- Only a later self-report replaces a self-report.
- A conflict needs two speakers of the same standing on the same day: two self-reports, or two others. An
  outranked claim takes part in no conflict.

There is no date threshold ("after N days the newer claim wins"). Nothing in the data tells us what N
should be, and the answer already shows the newer claim, so a reader sees a real move that only others reported.

Rules: `dr#selfReport`, `dr#outranked`, `dr#newerClaim` and the speaker-aware supersede and conflict rules in
`src/framex_agents/policies/dreamrag.fx`. Python only writes the answer text (`_newer_claims()` in
`dreamrag_pipeline.py`).

## Consequences

- Rumour and conflict questions go from 0/10 to 10/10 correct on M (hybrid and rules strategies), and the
  same on S and L.
- A real change reported only by others (Bob: "Dana moved to Geneva") is not the headline value until Dana
  says it herself. The answer names it, so it is visible, not lost.
- A wrong self-report (for example from noisy extraction) can no longer be overridden by others. Seen once
  in `M_hybrid_..._x-noisy`: Ivan's misextracted city stays, and Rosa's correct later claim is shown as a
  newer claim.
- The agent's own requests are messages of `me`. A request about someone else is a third-party claim, so it
  ranks below that person's own statement in a group memory.
- New verdict state `outranked` («überstimmt») in the panel, `report.md` and the task audit.
- Search-route prompts change wherever a shown line's label changes, so some recorded model calls no longer
  replay (2 to 6 questions per hybrid run). They need a live run.
- Existing DreamRAG profiles move to the new policy automatically the next time they are read (archive
  reset, change recorded with both policy hashes).
