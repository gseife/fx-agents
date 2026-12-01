# 2. Archive DreamRAG memory by usage

Date: 2026-12-01

## Status

Accepted

## Context

A DreamRAG profile could refuse fact proposals after 256 records and procedure steps after 128. Dreaming can retire rejected and superseded proposals, but it cannot make room when the current memory grows.

## Decision

Use 256 current fact proposals and 128 current procedure steps as active capacity budgets. Track one counter per person/slot fact group or procedure. Count relevance-selected recalls and attributable citations from successful explicit memory answers, at most once per task. Keep the counter when a group moves to or from the capacity archive.

On an accepted addition, reserve room for the incoming group when it fits. Fill remaining room from active and archived groups ordered by usage count, most recent use, latest source and stable ID. Keep groups whole. Journal archives and restorations in the same transaction as the addition. An oversized group stays retrievable in the archive.

## Consequences

Capacity archiving preserves journal rows and their evidence. Archived groups can still be evaluated and retrieved and can gain usage before a later write restores them. Dreaming continues to handle rejected and superseded proposals. FrameX still applies conflicts, corrections and withdrawals across both capacity tiers. The active counts are bounded by placement, while total stored records and rule evaluation can still grow.
