## Bounded LLM recall

DreamRAG evaluates the full journal, then sends the full memory view if it fits in 16 KiB. Larger views contain up to 64 relevant entries within the same byte budget. The offline sweep chose 64 by measuring gold evidence coverage. Facts for one person and slot, and all steps of a procedure, stay together. Conflicts take priority. If their details do not fit, the agent asks for clarification with an audit snapshot reference.

## Usage-based DreamRAG archiving

DreamRAG tracks usage for each person/slot fact group and each procedure. Relevant recall or a cited memory answer adds at most one use per task, including for archived entries. When an addition fills active capacity, lower-use groups move to the archive. Each accepted addition also considers archived groups for restoration. Archived evidence stays retrievable and subject to the same correction and withdrawal rules.
