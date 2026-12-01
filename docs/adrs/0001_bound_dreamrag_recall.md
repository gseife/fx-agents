# 1. Bound DreamRAG recall into model context

Date: 2026-12-01

## Status

Accepted

## Context

DreamRAG evaluates its journal to resolve current values, procedures and conflicts. The projected view can grow independently of the task, and the former shared 64 KiB check could block both recall and writes.

## Decision

Evaluate the full journal before projecting recall. Send the full view through 16 KiB. Above that size, rank groups with the local DreamRAG scorer and send up to 64 within the same byte budget. Keep person/slot facts and whole procedures together. Preserve conflict details ahead of ranked entries. If they cannot fit, ask for clarification with the full audit snapshot reference. Pin settings from `configs/memory.yaml` when creating a DreamRAG task.

The offline sweep in `evaluation/dreamrag/recall_budget.py` tested k from 4 through 256 against the bundled S/M/L gold evidence and three targeted cases. Coverage rose from 42/63 at k=4 to 51/63 at k=32 and 56/63 at k=64. Values of 96, 128 and 256 gave the same coverage and prompt sizes as 64. At 64 it was 12/13 current, 6/12 list, 12/12 gift, 13/13 procedure and 13/13 conflict cases. We chose the smallest tested k with the highest observed coverage. The 60 questions outside the untrimmed view's gold-answer coverage were excluded.

## Consequences

At 64, median and p95 recall bytes were 16,357 and 16,382 versus 62,576 and 473,492 untrimmed. Ranking took about 17 ms at p95. FrameX dataset projection took about 40 ms, 137 ms and 4.69 s for S, M and L in one local run. The L benchmark uses a raised match budget. The benchmark measures evidence coverage and latency. It makes no model calls. The prompt is bounded while journal evaluation can still grow.
