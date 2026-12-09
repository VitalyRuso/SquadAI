# Agent contracts — proposed

Each agent is a versioned configuration with allowed tools, model capability requirements, maximum steps/tokens/time, output schema, verification policy and fallback behavior. The user can choose an agent or use Auto. Use a lightweight router for simple turns; do not invoke multiple models on every request. Share tools, not private memory. Save checkpoints at step boundaries. Validate tool calls before execution.

| Agent | Workflow | Acceptance criteria |
| --- | --- | --- |
| General | Chat, contextual answers, writing and translation | Responsive streaming, language follows user, factual uncertainty surfaced |
| Legal Pro | Identify Spanish jurisdiction and relevant date; retrieve BOE/EUR-Lex and permitted case law; analyze issues, rules, application, conclusion; check citations and dates | Every cited authority resolves to source and supports the claim; distinguish facts, assumptions and interpretations; expert review for real legal advice |
| Math Pro | Parse task; choose SymPy, NumPy, Z3 or other suitable tools; solve, check domain and intermediate steps; explain | Distinguish verified result from verified proof; report unsupported cases; solve, hint, explain, verify and practice modes |
| Developer Studio | Inspect authorized repository; plan; create patch in isolated branch/worktree; run allowed tests; review; request approval before applying sensitive changes | No edits outside workspace; reproducible tests; visible diff; no secret disclosure; rollback |
| Document Studio | Parse allowed files; create DOCX/XLSX/PPTX/PDF from structured plan; validate output | Downloadable valid file; check layout and formulas; user-scoped storage |
| Vision | Analyze user-authorized images and screenshots; extract equations or document fields; return uncertainties | Confirm low-confidence text/formulas instead of silently inventing |
| Image Studio | Select curated ComfyUI workflow; construct prompt and validated parameters; reserve GPU; return artifact | Reproducible workflow/model/seed metadata; no arbitrary custom code or unauthorized model downloads; license review |
| Research | Retrieve public sources; rank and cross-check; cite | Source links, dates and clear uncertainty; explicit private-search option |
| Automation | Create approved schedule, trigger durable agent jobs, deliver results | Timezone correctness, bounded retries, no duplicate execution, permission checks per run |

## Evaluation

Start with 30 representative held-out tasks per priority agent, then expand. Include difficult and adversarial cases. Compare against baseline local model and external assistants only on non-sensitive authorized inputs, with matched context and tools documented. Measure correctness, citation validity, tool success, wall time, queue time, token usage and failure rate. Use domain expert review for law. Never claim to outperform Gemini, Codex or any other system without a defined benchmark and measured results. Record hardware, backend, quantization and context length for reproducibility.
