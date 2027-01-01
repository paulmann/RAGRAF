# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning: [SemVer](https://semver.org/).

## [Unreleased]

## [0.43.0] — 2027-01-01

### Added

- **Multiple-comparison correction in bench (`bench-multiple-comparison-correction`,
  7/10).** `bench.holm_adjust(p_values)` applies Holm–Bonferroni step-down and
  preserves order; `bench.compare_runs(..., comparisons=N)` adds a separate
  `multiple_comparison` block (`method="holm_bonferroni_bound"`,
  `n_comparisons`, `alpha`, `p_value_raw`, `p_value_adjusted`,
  `significant_raw`, `significant_adjusted`, family warning) while leaving the
  raw `sign_test.p_value`/`significant` fields unchanged for compatibility.
  Measured (synthetic, 6 up/0 down): raw `p=0.03125`, `significant=true`; with
  14 comparisons adjusted `p=0.4375`, `significant_adjusted=false`, raw fields
  unchanged; 14-comparison family `[0.03, 0.04, 0.5×12]` gives `0.42`/`0.52`.
  `tests/test_bench_harness.py` — 149 checks (9 new); document
  `docs/03_implementation/BENCH-HARNESS.md` §12. No operation/surface change.

- **Two-arm answer judge and code-checked refusals (`judge-context-leak`, 8/10).**
  `bench.judge_answer_two_arms(expect, answer, hits, judge_model=…, judge_fn=…)`
  returns a `with_context` arm (sees fragments) and a `reference_only` arm (no
  fragments); disagreement yields `verdict="needs_review"` and `needs_human=True`
  instead of a silent pick. `bench.judge_code_checks` rejects empty answers,
  refusals when the fact is present and self-contradictions/numeric conflicts by
  code (`decided_by="code"`), with separate numeric comparison so `1%` and `0,5%`
  never mix. Run rows record `judge_arm`/`judge_model`, `summary.judges` carries
  arms/models, and `rescore_saved(..., judge_model_now=…)` reports
  `model_changed`/`rerun_required` when the judge model changes. Measured with
  `tools/measure_judge_arms.py` (5 cases): traps caught 2/3 before → 3/3 after,
  arm agreement 0.8, κ 0.5455, disagreement 1/5 (wrong-rate), code-rejected
  `empty`/`refusal`; tests `tests/test_bench_harness.py` 161 checks (12 new);
  document `docs/03_implementation/BENCH-HARNESS.md` §13. No operation/surface
  change.

- **Fusion-tax diagnostic (`fusion-tax-diagnostic`, 8/10).**
  `src/ragraf/fusiondiag.py` compares per-query hybrid rank with the best
  single channel (lexical BM25 / vector): `classify_fusion` → `up`/`down`/
  `unchanged`, `diagnose` reports counts, regression share/ids, single-channel
  queries, channel coverage and MRR, exact sign p-value and paired bootstrap;
  `recommend_weights` decides from measured balance. Tool
  `tools/measure_fusion_tax.py` runs code (`bench/eval.yaml`, n=16) and docs
  (`bench/eval_docs.yaml`, n=6): code 8 up / 2 down / 6 unchanged
  (regressions 0.125, p=0.109, bootstrap +6.25 pp [−12.5, 25.0]); docs 3 up /
  2 down / 1 unchanged (0.333, p=1.0, +16.67 pp [0, 50]); hybrid covers gold
  more often (11 vs 8 code, 6 vs 5 docs) and MRR is higher; default weights
  unchanged (`lex=1.0`, `vec=1.0`) because MRR gap <0.15 on both layers.
  Tests `tests/test_retrieval_metrics.py` (59 checks); document
  `docs/03_implementation/FUSION-TAX.md`. No operation/surface change.

- **PDF grid table rows (`pdf-grid-table-rows`, 8/10).**
  `src/ragraf/pdfgrid.py` reconstructs table rows from PDF line grids
  (horizontal segments → bands, vertical → cells), joins cells of a band into one
  block, attaches currency/column headers to values (`RUB: —`), drops superscript
  footnotes and text outside the page box, and carries the header onto the next
  page. `documents._pdf` uses the grid via PyMuPDF when a page has a table and
  keeps the pypdf fallback; `--- page N ---` markers and `path:line` addressing
  are preserved; a broken container still returns `error` with a reason.
  Measured with `tools/measure_pdf_grid.py` (3-column table PDF, 4 row
  questions): hit@1 0.0 → 1.0, evidence recall 0.0 → 1.0 (n=4). Tests
  `tests/test_extractors.py` 45 checks (9 new); document
  `docs/03_implementation/DOCUMENT-LAYER.md`. No operation/surface change.

- **Multi-hop sourceRecall and bridge second pass
  (`multi-hop-bridge-second-pass`, 9/10).** `src/ragraf/multihop.py` adds
  `source_recall` (ALL mandatory sources in the delivered context, not at least
  one), `bridge_queries` (entity confirmed by the first passage + partner
  relation + question targets), `second_pass_search` (runs only on incomplete
  coverage or an explicit bridge, preserves the bridge passage first, dedups
  new hits and rechecks sufficiency) and `evaluate_source_recall`.
  `Facade.op_answer` invokes the second pass and records `multihop` in the
  envelope (`multihop_second_pass=False` disables it for measurement).
  Measured with `tools/measure_multihop.py` (4 doc questions: 2 two-source,
  2 single-page controls): all-sources questions 2/4 (0.5) before → 4/4 (1.0)
  after, mean sourceRecall 0.75 → 1.0; single-page questions do not trigger
  the pass; code corpus n/a (graph hop `neighbors`). Tests
  `tests/test_retrieval_metrics.py` 67 checks; document
  `docs/03_implementation/MULTIHOP-BRIDGE.md`. No operation/surface change.

## [0.42.0] — 2026-12-31

### Added

- **GGUF embedder is wired in: llama.cpp backend, artifact manifest and settings
  (`gguf-embedder-manifest`).** `gguf` 0.19.0 and `llama-cpp-python` 0.3.38
  (Vulkan wheel for Python 3.14.7; RTX 5080 offload 13/13 layers) are installed; the
  paraphrase-multilingual-MiniLM-L12-118M-v2 Q8_0 model (384 dims) is
  downloaded to `~/.ragraf/models/gguf`. `src/ragraf/ggufmanifest.py`:
  `runtime()`, `read_gguf_info()` (SHA-256, architecture, name, window, dim,
  quant, tokenizer, special tokens; quant from tensors when
  `general.file_type` lags; refusal names the reason; the file is not held),
  `draft_from_gguf()`, `verify_artifact()`/`artifact_refusal()`. New
  `src/ragraf/ggufembed.py`: `manifest_for_config()` (manifest from the file
  and settings, checked with `validate`/`verify_artifact`),
  `effective_model_name()` (`base#gguf:quant:fp16`), `GGUFBackend` through
  llama-cpp-python (L2-normalised vectors, input truncated to the window,
  `n_ctx` aligned up to a multiple of 32, one shared `Llama` per process).
  `Embedder`, indexing (`vec_meta.model/backend`, manifest in
  `control.sqlite.meta`), search (backend parity), `index_status`
  (`embedding.gguf`), `embedding_drift` (gguf fingerprint, quant, window, SHA)
  and `embedding_contract` use the backend; enable via `gguf_enabled` and
  `gguf_model_path`, `gguf_pooling`, `gguf_role_prefixes`,
  `gguf_projection`/`_path`, `gguf_llama_build`, `gguf_n_threads`,
  `gguf_n_gpu_layers` in the `embedding` section and admin panel;
  `config_hash` and the model name change with settings so old ONNX vectors
  are not reused. The `embedder_manifest` operation is unchanged — surface
  and contract pin stay the same (131/138/28/37). Checks:
  `tests/test_gguf_embedder_manifest.py` — 83 properties,
  `tests/test_gguf_embedder.py` — 88 properties (settings, fake backend,
  GPU device detection, auto-detect, real model end-to-end). Boundary: model
  and runtime are not downloaded automatically; Vulkan GPU layers verified on
  RTX 5080 (13/13 layers); CUDA build verified separately with CUDA Toolkit
  13.5.1 (prebuilt 0.3.37-cu132 wheel, 13/13 layers, `device=cuda`), `.venv`
  keeps Vulkan 0.3.38; one `Llama` per process. Document
  `docs/03_implementation/GGUF-EMBEDDER.md`.

- **GGUF settings in the admin panel with auto-detect; CUDA build checked
  (31.12.2026).** The settings panel now has a dedicated “GGUF embedder and
  GPU” card containing the GGUF switch, all nine `gguf_*` keys and the three
  GPU embedder keys (`use_gpu`, `gpu_min_texts`, `gpu_batch_size`) on both the
  Defaults and By development tabs. “Auto-detect optimal” calls the read-only
  `GET /api/settings/gguf-auto` (`ggufembed.optimal_settings()`): it detects
  the llama.cpp build (`cpu`/`vulkan`/`cuda`), torch CUDA, model path and
  runtime without loading the model, fills the form (99 GPU layers on a GPU
  build, 0 on CPU) and leaves persistence to the normal Save button.
  `tools/check_admin_frontend.mjs` verifies the card, all keys and the fill
  action (63 checks). CUDA Toolkit 13.5.1 (`nvcc` V13.5.79) is installed;
  the prebuilt CUDA wheel 0.3.37-cu132 was tested separately (CUDA0 = RTX
  5080, offload 13/13 layers, `Embedder` reports `gguf-gpu`/`device=cuda`,
  384-d vectors norm 1.0); `.venv` stays on Vulkan 0.3.38; building from
  sources was not attempted because MSVC `cl` is absent.

- **Closed-card verification against missing dependencies (31.12.2026).**
  Installed `faiss-cpu` 1.16.1 and the Vulkan `llama-cpp-python` 0.3.38 wheel;
  `hnswlib` could not be built without MSVC Build Tools (named boundary).
  `annthreshold.FaissHNSWIndex` measures real HNSW: at 500k recall@10=0.056
  (efSearch=64), exact numpy stays cheaper and more accurate. GGUF Q8_0 and
  Q4_K_M are measured in `measure_quantized_embedder.py` (Q8_0 min cos 0.8755,
  Q4_K_M 0.8694 vs f32; Q4_K_M requantized from Q8_0); `general.file_type`
  mapping fixed (`15 → Q4_K_M`, not enum `gguf`'s Q8_K).
  `bench_embedding_parity.py` adds GGUF/Vulkan: gguf-vulkan vs ONNX/torch
  min_cos 0.4855 (below 0.999) on long texts, not mixed.
  `measure_query_rewrite.py --local-model` tests Ollama
  `ragraf-qwen35-9b`: no gain, ~15.5 s/query. Tests updated:
  test_gguf_embedder 82, test_ann_threshold 26, test_quantized_embedder 18.

- **Form bias ranking audit (`form-bias-ranking`, 6/10).**
  `tools/measure_form_bias.py` measures, on `op_search` top-10 (RAGRAF
  10-question set and `bench/eval.yaml` 16 questions, modes auto/code), how
  score and rank relate to chunk length, first term position, exact word share
  (`lex_share`, same 5-letter stem as `evidence.coverage`, unrounded), prefix
  share (first 400 chars), markup style (fence/table/heading/list/prose) and
  material; two form controls re-rank the returned hits without touching the
  index — `length_norm` (score / (len/median)^0.5) and `truncate`
  (score × prefix/full ratio) — with overlap@k, rank-1 changes and gold
  recall@5/@10/MRR before/after. Measured (rev-2303): lexical match drives
  score everywhere (0.09–0.39); early term and prefix evidence are visible on
  eval auto (0.34 / 0.41); length bias is weak on RAGRAF (0.03–0.06) and
  stronger on eval auto (0.23, rank-1 length ratio 0.24); `table` chunks sit
  lower in auto (mean percentile 0.37–0.41). Both controls degrade gold in 7
  of 8 set×control pairs (e.g. eval auto MRR 0.539 → 0.278 under length_norm),
  so no ranking rule is introduced; `src/` unchanged, surface unchanged
  (131/138/28/37). Check `tests/test_form_bias.py` (39 properties);
  document `docs/03_implementation/FORM-BIAS.md`.

- **Context redundancy control (`redundancy-control-context`).** `src/ragraf/redundancy.py` + context assembly in `op_answer`: a passage is dropped when it duplicates an already kept one — same path with overlapping lines, chunk cosine (`vec_chunk`) ≥ 0.92, or Jaccard of significant words ≥ 0.8 when vectors are absent. The answer envelope names `redundancy.dropped`, `limits` and `served_context` marks `cut="redundant"` with `dup_of`; facade attribute `passage_dedup=false` disables it for measurement (separate cache key). Measured 30.12.2026 (rev-2301): RAGRAF 2/256 duplicate hits (0.8 %, 0.4 % text), CONBAT 7/98 (7.1 %, 8.5 % text), same-path 0 on both; answers on the rubric set unchanged (3/12, 5/12, 6/12, 6/12 at 1/2/5/8 passages). Tool — `tools/bench_context_redundancy.py`, check — `tests/test_redundancy_context.py` (26 properties).

## [0.41.0] — 2026-12-30

### Added

- **Stale tool approval: what expanded in the schema (`stale-tool-authority-mcp`,
  6/10).** MCP hosts remember a tool approval by name; a server can widen the
  input schema while keeping the name. The contract pin now stores the approved
  form (`op_pin.form_json`, catch-up migration, `PRAGMA user_version = 2`) and
  `contract_pin_status` classifies every mismatch with `schema_delta`:
  `expanded` (new argument, removed `required`, extended `enum`), `contracted`,
  `mixed`, `changed`, `same`, `unknown` (old pin without a form — named, not
  guessed). Each mismatch carries `schema` (`classification`, `expanded`,
  `events`, `annotations_changed`, `summary`); the response adds
  `schema_warnings`, `totals.expanded`, `totals_tools.expanded`,
  `schema_unknown` and a `limits` line «одобрение устарело: схема входа
  расширена у N расхождений …» (plus a separate line for old pins without a
  form); re-approval updates the form and clears the warning. Safety
  annotations are compared apart from the input schema. No new operation, the
  surface is unchanged (131/138/28/37). Check
  `tests/test_stale_tool_authority.py` (34 properties); document
  `docs/03_implementation/STALE-TOOL-AUTHORITY.md`; `CONTRACT-PIN.md` §5.

## [0.40.0] — 2026-12-30

### Added

- **Versioned memory: old identifier raises the successor
  (`versioned-memory-superseded`, 6/10).**
  `tools/measure_versioned_memory.py` runs an in-memory `FactStore` scenario
  (fact `account:42 plan=free` @t0 superseded to `pro` @t1): the old fact_id
  resolves to the current version, `superseded_by → v2` and
  `active_version=2`, the old version stays reachable at t0 (asof → `free`),
  `recall` returns only the current value, and the `supersedes` edge exists —
  6/6. Nothing enabled, `src/` unchanged. Check
  `tests/test_versioned_memory.py` (11 properties, CORE); document
  `docs/03_implementation/VERSIONED-MEMORY.md`.

- **Temporal direction measurement on facts (`temporal-direction-rerank`,
  6/10).** `tools/measure_temporal_direction.py` runs a date-swap test on the
  fact layer in-memory sandbox (v1 @t0 superseded by v2 @t1): `recall(now)`
  returns only 2.0, `asof(t0+1)` → 1.0, `asof(t1+1)` → 2.0, `asof(t1−1)`
  (swapped date) → 1.0, `history` names the predecessor with `superseded_by`
  and `active_version=2`, `timeline` returns both intervals — 7/7. Direction
  is distinguished; the reranker gets no time feature (facts are already
  dated). Nothing enabled, `src/` unchanged. Check
  `tests/test_temporal_direction.py` (12 properties, CORE); document
  `docs/03_implementation/TEMPORAL-DIRECTION.md`.

- **Quantized embedder measurement (`quantized-embedder-repair`, 6/10).**
  `tools/measure_quantized_embedder.py`: GGUF runtime/model is absent
  (`llama_cpp`, `gguf` missing) — Q8_0/Q4_K_M numbers are not invented; the
  report names the boundary (`gguf.available=false`). `quantize_dynamic` is a
  no-op in torch 2.11, so a manual symmetric per-tensor int8 weight
  quantization (fake-quant, 73 nn.Linear) of the local
  `paraphrase-multilingual-MiniLM-L12-v2` was measured on 40 chunks and 10
  questions: min cosine 0.9784, mean 0.9847, top-1 flips 3/10, top-6 overlap
  0.90, weight size ×0.25. Nothing enabled, `src/` unchanged. Check
  `tests/test_quantized_embedder.py` (16 properties, CORE); document
  `docs/03_implementation/QUANTIZED-EMBEDDER.md`.

- **Post-retrieval paragraph filtering measurement
  (`longrag-postretrieval-filtering`, 6/10).**
  `tools/measure_postretrieval_filter.py` compares three variants on
  `bench/eval_docs.yaml` (6 doc questions, limit=10): no filter
  (recall@5 0.8333, prompt 28 696 chars, 878 ms), current
  `evidence_share=0.5` (0.8333, 24 086, 545 ms) and paragraph cross-encoder
  (`cross-encoder/ms-marco-MiniLM-L-6-v2`, adaptive τ(q)=max(τ_min, μ−ασ),
  cosine dedup): recall@5 0.3333, prompt 13 180, 394 ms. Not confirmed as a
  default improvement (long docs win by best paragraph; τ_min=0 lets too
  many paragraphs through); nothing enabled, `src/` unchanged. Check
  `tests/test_postretrieval_filter.py` (17 properties, CORE); document
  `docs/03_implementation/LONGRAG-FILTER.md`.

- **Document structure and provenance measurement
  (`doclayout-provenance-bench`, 6/10).** `tools/measure_doc_structure.py`
  checks `op_doc_search` hits on `bench/eval_docs.yaml` (6 questions): locator
  resolves 30/30, lines 24/30, heading_chain 24/30, structure level 24/30,
  extraction_ok 30/30, version_id 30/30 (the 6 fragment hits are `record`
  entries of bench/eval_docs.yaml); recall@3 0.6667, recall@5 1.0, MRR 0.4555,
  Evidence@5 1.0 with `text_width=1600` (default 240 clips the evidence
  phrase). Core unchanged, nothing enabled. Check
  `tests/test_doc_structure_provenance.py` (16 properties, CORE); document
  `docs/03_implementation/DOCLAYOUT-PROVENANCE.md`.

- **Silent tool failure measurement (`silent-tool-failure-abstain`, 7/10).**
  `tools/measure_silent_failure.py` builds, for 12 answer scenarios, a variant
  where witness passages (reference path or required fact) are removed and
  plausible decoys remain, answers with a deterministic stub and judges with
  the model-free rubric: silent failure answers in 4/12 (0.3333) and all 4
  answered are wrong; the `evidence.judge` gate would abstain in 8/12
  (0.6667) and misses decoys that repeat the question words (coverage 1.0).
  The core is unchanged, nothing enabled by default. Check
  `tests/test_silent_failure_abstain.py` (21 properties, CORE); document
  `docs/03_implementation/SILENT-TOOL-FAILURE.md`.

- **Rare identifier channel measurement (`imprint-rare-identifier-recall`,
  7/10).** `tools/measure_rare_identifier.py` measures an IDF-weighted exact
  match channel over identifier-like question tokens (snake_case, CamelCase,
  paths, numbers) on 26 code-QA questions (9 with identifiers): baseline
  recall@1/@5/@10 0.3077/0.5385/0.7692, channel alone 0.0385/0.1154/0.1538,
  RRF fusion 0.3077/0.5769/0.7308 (1 up, 2 down). The channel is **not**
  enabled: common identifiers appear in dozens of chunks (docs/tests), so IDF
  does not tell a definition from a mention; conclusion recorded, no `src/`
  change. Check `tests/test_rare_identifier.py` (21 properties, CORE);
  document `docs/03_implementation/RARE-IDENTIFIER-RECALL.md`.

- **Hidden positives in code-QA benchmarks (`hidden-positives-code-bench`,
  7/10).** `tools/measure_hidden_positives.py` takes top-10 hits of each
  `bench/eval.yaml` (16) and `.work/bench-questions-ragraf.json` (10) question,
  judges candidates outside the reference with a deterministic heuristic
  (`judge: heuristic`: question symbol in text, same reference file, a question
  identifier, or ≥2 shared words in a code file) and counts hidden positives;
  references are not changed — recall is reported as `strict_recall` and
  `loose_recall`. Measured 29.12.2026 (rev-2290, top-10): eval 14/16 (0.875) →
  16/16 (1.0), ragraf_json 6/10 (0.6) → 10/10 (1.0); hidden positives 97 and
  35, in every question. Check `tests/test_hidden_positives.py` (20
  properties, CORE); document `docs/03_implementation/HIDDEN-POSITIVES.md`.

- **RAG pipeline mutation testing (`mutation-testing-rag-pipeline`, 7/10).**
  `tools/measure_rag_mutations.py` runs nine mutation operators over the answer
  pipeline (`op_search` → `passages_from_hits` → `build_prompt` → `validate` →
  `run_rubric`, model-free judge) across query, retrieval, context, generation
  and config stages with a deterministic stub model; a scenario that passed
  the rubric without a mutation and fails after it counts as killed. Measured
  29.12.2026 (rev-2288, 12 scenarios, 9 pass at baseline): query word loss and
  both grounding-instruction mutations kill 7/9 (0.778), query noise 5/9,
  `max_passages=1` 4/9, context mutations 1/9, `limit=1` 0/9. Nothing is
  enabled by default; boundary `model: "stub"` and relaxed `allowed_sources`
  are named in the report. Check `tests/test_rag_mutations.py` (24 properties,
  CORE); document `docs/03_implementation/RAG-MUTATIONS.md`.

- **Fact revocation by live basis (`revocation-residue-facts`, 7/10).** Two
  revocation error classes measured on the fact layer and closed
  (`tools/measure_fact_revocation.py`): **over-redaction** — a consolidated
  fact with two bases was rejected after one basis was revoked while the other
  lived (now kept: `kept_dependents` names it with `remaining_bases`, and
  `fact_basis` rows pointing to non-live bases are removed, `basis_removed`);
  a derived fact is rejected only when no live basis remains. **Over-retention**
  — `fact_erase` left `fact_edge` rows (including `:vN` version refs) of the
  erased fact in the table; now erased and counted in `edges_removed`, next to
  history, observations, `fact_basis` and `fact_consolidation`. Responses of
  `fact_forget`, reject and `fact_erase` carry `kept_dependents` and
  `basis_removed`; no new operation, surface unchanged. `fact_edge` on soft
  `forget`/`reject` stays and is hidden by `fact_neighbors`. Check
  `tests/test_fact_revocation.py` (35 properties); updated
  `tests/test_fact_consolidation.py` (two-basis derived survives one revoked
  basis); document `docs/03_implementation/FACT-REVOCATION.md`.

## [0.39.0] — 2026-12-29

### Added

- **Answer passage count measurement (`evidence-averaging-second-passage`).** `tools/measure_answer_passages.py` runs op_answer at max_passages 1/2/5/8 on an answer set built from bench/answer_rubric.yaml plus definition questions of bench/eval.yaml (required symbol and path source), judges with the model-free rubric and reports pass shares and per-question comparison. Measured 29.12.2026 (rev-2278, one run): 3/12, 5/12, 6/12, 6/12 — no question regressed, so the rule «one strong passage over two medium» is not introduced; note in ANSWER-BUDGET.md and section 11 of ANSWER-LAYER.md. Check — `tests/test_answer_passages.py` (22 properties, no network).

- **Table region check (`table-region-check`, 7/10).** New module
  `src/ragraf/tablecheck.py` and stand `tools/measure_table_regions.py`:
  crops the table REGION via `docvisual.render` (`sheet=`, `table=N`,
  `slide=N#table=M`), runs deterministic `structural_checks` (ragged rows,
  empty rows/header, numeric cells), builds the vision prompt and parses the
  model's JSON verdict (`number|shift|merged_cell|missing|extra|other`);
  `check_table` returns a report with `discrepancies`, `verdict` and
  `rewrites_data: false`. Since `LLMClient` accepts no images, the report
  states the boundary `vision_unavailable` and the stand gives
  `structural_only`; the test's fake vision covers the model path. Check
  `tests/test_table_region_check.py` (28 properties, CORE); document
  `docs/03_implementation/TABLE-REGION-CHECK.md`; manifest tool count
  `oneoff_shipped_now` 376 → 377.

- **Fact consolidation: external conclusions in `pending` (`fact-consolidation`,
  4/10).** New operation `fact_consolidate` (`src/ragraf/facts.py`,
  `facade.py`, `cli.py`, `mcp_server.py`; Pro `memory-facts`, +1 operation)
  accepts ready candidates from outside (no model inside the core) with
  `because_of`, checks existing active bases in the same scope, self-
  confirmation, duplicate candidates/active keys, confidence ≤ 0.7 and the
  limit of 3 outputs per run, requires `confirm_derived_depth` for
  `derived_depth > 1`; `dry_run=true` by default writes nothing, a write stores
  only `review_state="pending"` + `source_kind="derived"`. Tables
  `fact_consolidation`/`fact_basis`; conclusions are revoked with their basis
  on `fact_forget`/`fact_reject`/`fact_erase` (`revoked_dependents`). Check
  `tests/test_fact_consolidation.py` (32 properties); document
  `docs/03_implementation/FACT-CONSOLIDATION.md`.

- **Contract and data-shape hashes split (`contract-data-split`, 7/10).**
  `src/ragraf/pin.py` gains `result_shape(value)` / `shape_hash(value)` (types
  and field names only — no values, no order; lists reduce to the sorted set
  of item shapes; int/float are one JSON `number`) and
  `split_hashes(root, op, sample, kind="op")` returning `{contract,
  data_shape}`. Existing contract hashes, pin tables and pins are unchanged;
  changing normalisation/key order in a result sample changes only
  `data_shape`; adding/removing a field or changing a type changes the shape.
  Check `tests/test_contract_data_split.py` (20 properties); document
  `docs/03_implementation/CONTRACT-DATA-SPLIT.md`.

- **Neighbor hop discount across corpora (`neighbor-hop-discount`, partial
  slice, 7/10).** `op_neighbors` (`src/ragraf/neighbors.py`,
  `apply_hop_discount`) now gives every cross-corpus hit `weight = score ×
  0.85` (`relation_weight`, `hop = 1`, `hop_discount`; `totals.hop_discount`,
  `totals.rejected_no_evidence`) and keeps only hits with their own evidence
  when text is requested: a non-empty `snippet` or a `symbol` block; a hit
  without either is not entered and is named in `limits`. With
  `with_text=False` the floor is not applied, the discount is. Order is
  unchanged. Check `tests/test_neighbors_hop_discount.py` (16 properties);
  `tests/test_neighbors.py` green; document
  `docs/03_implementation/DOCGRAPH-OPS.md` §2a.

- **Composite `index_rev` for corpus inlets (`code-docs-split`, slice 6,
  9/10).** `inlets.composite_rev` / `parse_composite_rev`
  (`src/ragraf/inlets.py`) build and split `code:rev-N/docs:rev-M` from
  `rev.json.inlets`; an empty side is `-`, equal revisions stay composite.
  `Envelope.index_rev_composite` (`src/ragraf/facade.py`, `make_env`) and
  `index_status.result.index_rev_composite` carry it next to the single
  `index_rev` (unchanged meaning); MCP `structuredContent` receives it with
  the envelope and the corpus block names `index_rev_composite`. Live corpus
  28.12.2026: `code:rev-2261/docs:rev-2263` at rev-2263. Check
  `tests/test_index_rev_composite.py` (23 properties); document
  `docs/03_implementation/INLET-SPLIT.md` slice 6.

- **Neighbor hop discount (`neighbor-hop-discount`, 7/10).** `entity_neighbors`
  (`src/ragraf/docgraph_ops.py`) now enters a neighbor with weight
  `relation_weight × 0.85**step` (hop 1 0.85, hop 2 0.7225, hop 3 0.614125;
  `relation_weight` and `hop_discount` are returned too) and only when its own
  passage (`document_chunk.text` of the relation) names the neighbor — exact
  case-folded match (ё/е equal) or word-stem coverage ≥ 0.5 as in
  `evidence.coverage`. A neighbor without such a passage is not entered and is
  not expanded (what it links to does not enter through it); the refusal is
  counted in `rejected_no_evidence`, separate from `rejected_no_citation`.
  Depth 1..3 is unchanged (`HOP_DISCOUNT = 0.85`, `EVIDENCE_MIN_SHARE = 0.5`);
  no facade/CLI/MCP/surface change; `neighbors` across corpora is one hop and
  untouched. Check `tests/test_docgraph_hop_discount.py` (25 properties);
  document `docs/03_implementation/DOCGRAPH-OPS.md` §2a.

- **Surface gate coverage (`surface-gate-coverage`, 4/10).**
  `Test-DocumentedNumbers` (`tools/Invoke-ProjectDoctrine.ps1`) now checks
  live-tree docs beyond README×6: the internal agent-context document,
  `docs/03_implementation/INTEGRATION.md`, `HARNESS_INTEGRATION.md`,
  `docs/skills/ragraf-core/SKILL.md` and `reference/operations.md`; mismatches
  stay errors. Numbers refreshed to 130 facade ops / 137 MCP tools / 28 CLI
  subcommands / 37 capabilities (surface fingerprint `1b898d57d275`).
  `ragraf-improvement-research.html` is absent from the live tree; external
  wiki/site untouched. Check `tests/test_surface_gate_coverage.py`
  (20 properties); document `docs/03_implementation/SURFACE-GATE-COVERAGE.md`.

- **Fact import sources (`fact-import-sources`, 5/10).** Registry
  `fact_import_source`/`fact_import_message`; `source_add` (idempotent by
  scope+kind+locator), `source_import`, `source_status`; adapters `file`
  (line per message), `mbox`, `chat-export` (JSON/JSONL), `imap` registered
  with a named network boundary. Claims are first non-empty line ≤500 chars;
  candidates are `pending`, `source_kind=stated`,
  `source_ref=<source_id>#<message_id>`, dedup by
  `sha256(kind+message_id+normalized text)`; secrets are filtered before
  storage and counted skipped; full text is not copied into facts. Check
  `tests/test_fact_import_sources.py` (21 properties); document
  `docs/03_implementation/FACT-IMPORT-SOURCES.md`.

- **Fact edge graph (`fact-edge-graph`, 5/10).** Table `fact_edge` with closed
  `about | contradicts | supports | supersedes`; automatic `about` edges between
  facts of one scope/namespace/subject and `supersedes` edges between versions
  `fact_id:vN` (from replace/observe and history backfill). `fact_neighbors`
  traverses 1..3 hops within one scope, returns nodes/edges with provenance and
  direction, hides deleted/rejected/pending nodes with `hidden` counts; edges
  never cross a scope. Check `tests/test_fact_edge_graph.py` (26 properties);
  document `docs/03_implementation/FACT-EDGE-GRAPH.md`.

- **Fact scope isolation (`fact-scope-isolation`, 6/10).** Facts carry
  `scope_id` (project/domain/tenant); `namespace` stays inside the scope and
  the unique key now includes the scope. Old rows migrate to `default`; no
  explicit scope means the session scope (`Facade.task`/gate session, then
  `RAGRAF_SCOPE`, then `default`), never all scopes. A foreign scope without a
  reason is refused with `scope_violation` without revealing values;
  cross-scope requires the explicit `cross_scope` reason and writes an audit
  row (actor, scopes, operation, reason) to `fact_scope_audit`.
  `fact_recall_many(scopes=[...])` returns separate blocks; `fact_erase` and
  `fact_export` stay within the scope. Check `tests/test_fact_scope.py`
  (27 properties); document `docs/03_implementation/FACT-SCOPE-ISOLATION.md`.

- **Question period filter.** `src/ragraf/period.py` parses an explicit period from the question (previous/current month and quarter, Q3 2025, year, «недавно»/last N days, today/yesterday, latest) into a half-open ISO interval; `doc_search` filters document versions by overlap with `valid_from`/`valid_to` (in-period superseded editions included, out-of-period counted in `period.filtered_out`, undated kept with `period_unknown`), sorts by date for «последняя версия», and reports `period` plus a limits line. Explicit `asof` wins over the text period; without a period the answer is unchanged. Check — `tests/test_question_period.py` (36 properties).

- **ANN threshold measurements (`ann-threshold-measurement`, 6/10).** Tool
  `tools/measure_ann_threshold.py` on 50k/100k/500k synthetic 384d vectors:
  exact numpy 1.7/3.5/26.0 ms, sqlite-vec exact 14.3/29.4/157.0 ms, IVF
  recall@10 0.76/0.74/0.66 at nprobe=64 (8.0/54.1 ms at 500k shows no win over
  numpy exact; HNSW/faiss/qdrant unavailable). Check
  `tests/test_ann_threshold.py` (19 properties); document
  `docs/03_implementation/ANN-THRESHOLD.md`.
- **Contextual embedding layer evaluation (`contextual-embedding-layer-eval`,
  6/10).** Tool `tools/measure_contextual_embedding.py` on 6017 RAGRAF document
  chunks: baseline Document@10 0.833/MRR 0.325; late-chunking context prefix
  1.0/0.347; ConTra query prefix 0.833/0.256; doc+query 0.667/0.232;
  pplx-embed-v2-context unavailable in model cache. Check
  `tests/test_contextual_embedding_eval.py` (9 properties); document
  `docs/03_implementation/CONTEXTUAL-EMBEDDING-EVAL.md`.
- **Evidence gate ablation (`evidence-gate-ablation`, 6/10).** Tool
  `tools/measure_evidence_gate.py` on 22 questions (eval_docs, paraphrases,
  RAGRAF): share=0.5 drops 181 hits, 4 of them correct, recall@5 unchanged
  0.5455, MRR 0.2775→0.2682; glossary terms save 38 correct hits, name channel
  1; floor 0.2/0.3 changes nothing. Check
  `tests/test_evidence_gate_ablation.py` (9 properties); document
  `docs/03_implementation/EVIDENCE-GATE-ABLATION.md`.
- **Local embedder runtime memory (`local-embedder-runtime-memory`, 6/10).**
  Tool `tools/measure_embedder_memory.py`: load 1.38 s, RSS 27.3→623.7 MB
  (+596.4), peak 1165.7 MB; batches 8/32/128 = 1.67/1.03/0.92 ms/text,
  RSS up to 683.8 MB; batch determinism cosine 1.0; 3 s idle delta 0 MB, no
  idle unload; CUDA allocated 0 because ONNX CPU used below gpu_min_texts.
  Check `tests/test_embedder_memory.py` (9 properties); document
  `docs/03_implementation/EMBEDDER-MEMORY.md`.
- **Fact quarantine (`fact-quarantine`, 6/10).** `fact.review_state`
  (  `pending|active|rejected`; old rows active), default active for
  `stated`/`document` with source_ref and legacy calls, pending for
  derived/inferred and explicit kinds without source;
  `fact_recall(include_pending)` and `pending_hidden`, operations
  `fact_approve`/`fact_reject` with history entries, rejected hidden and not
  holding the unique key; MCP/CLI/surface updated. Check
  `tests/test_fact_quarantine.py` (12 properties); document
  `docs/03_implementation/FACT-QUARANTINE.md`.
- **Query rewrite gate measurements (`query-rewrite-gate`, 7/10).** Module
  `src/ragraf/queryrewrite.py` (deterministic normalization + glossary,
  `detect_leak` over added paths/numbers/code-like identifiers/secret-like
  strings and vault hits by secret name only, `gate_decision` default OFF —
  strong model only, refuses weak/local models, leaks, numeric questions and
  token budget overflow). Tool `tools/measure_query_rewrite.py` measured on 10
  RAGRAF questions (rev-2228, top=10): auto original 6/10 (MRR 0.194),
  deterministic 8/10 (0.253), configured strong LLM 6/10 (0.196) at ~610 ms and
  ~76 tokens per question, 0 leaks; local 4B/35B unavailable (Ollama
  `127.0.0.1:11434` refused). Check `tests/test_query_rewrite_gate.py`
  (27 properties); document `docs/03_implementation/QUERY-REWRITE-GATE.md`.
- **Rerank depth and cost measurements (`rerank-depth-and-cost`, 7/10).**
  Module `src/ragraf/rerank.py` (cheap feature score: term hits in name/path,
  density, proximity; stopwords filtered) and tool
  `tools/measure_rerank_depth.py` on pure hybrid RRF candidates at depth
  20/50/100 (10 RAGRAF questions): neither cheap feature rerank (MRR
  0.079→0.082 at 20, worse at 50/100) nor English cross-encoder
  `ms-marco-MiniLM-L-6-v2` (MRR 0.055/0.029/0.016, 50–119 ms/question) improves
  the baseline; existing `rerank-second-pass` is not implemented (planned).
  Check `tests/test_rerank_depth.py` (18 properties); document
  `docs/03_implementation/RERANK-DEPTH.md`.
- **Section search ablation (`section-search-ablation`, 7/10).** Module
  `src/ragraf/sectioneval.py` (Evidence@k, foreign top-1, heading boost,
  section vote, neighbour expansion) and tool
  `tools/measure_section_search.py` on RAGRAF eval_docs (6), RAGRAF bench (10)
  and MD.Scribe (12): heading boost helps document questions (recall@1
  0.167→0.333, MRR 0.458→0.597, foreign top-1 0.833→0.667) and is neutral on
  code; section vote changes nothing; neighbour expansion raises Evidence@5 to
  1.0 but displaces exact hits; `doc_search_levels` degrades chunk ranking
  (MD.Scribe MRR 0.444→0.166). Nothing enabled by default; prefix simulated as
  boost (no reindex). Check `tests/test_section_search_eval.py` (20
  properties); document `docs/03_implementation/SECTION-SEARCH-ABLATION.md`.
- **Vector precision profiles (`vector-precision-profile`, 7/10).** Module
  `src/ragraf/vectorprecision.py` and tool
  `tools/measure_vector_precision.py` on 14 096 active vectors (dim 384,
  rev-2228, storage untouched): f16 10.32 MB (half) recall@10 1.0;
  int8 5.22 MB (~4×) recall@10 1.0 rules / 0.998 self-query;
  binary 0.65 MB breaks search (recall@10 0.28 / 0.485). Exact KNN vs ANN
  remains card `ann-threshold-measurement`. Check `tests/test_vector_precision.py`
  (19 properties); document `docs/03_implementation/VECTOR-PRECISION.md`.
- **Denied name reached prompt audit (`denied-name-reached-prompt-audit`,
  7/10).** Module `src/ragraf/deniedaudit.py` (unified refusal code
  `scope_denied`/`edition_denied`/`feature_unavailable`/fact codes without
  revealing existence; `refused_name_in_prompt` 1/0/NULL over question, prompt
  trace `served_context`, schema/examples when available); `usage_call` catch-up
  column `refused_name_in_prompt` via `ALTER TABLE` in `try/except`; `Facade._record`
  fills the two fields without writing names or values. Scope for facts is not
  yet modelled (`fact-scope-isolation` planned); `refused.scope` is already
  read. Check `tests/test_denied_name_audit.py` (24 properties); document
  `docs/03_implementation/DENIED-NAME-AUDIT.md`.

### Changed

- **Rerank second pass (`rerank-second-pass`, 6/10) — disproved, not wired.**
  Measured `feature_rerank` over top-50 hybrid candidates on 7 CONBAT
  token-economy questions and 10 RAGRAF questions (RAGRAF rev-2244, CONBAT
  rev-0024, same settings): CONBAT top-1 0/7→0/7, hit@5 0/7→0/7, MRR depth-50
  0.0273→0.0420, tokens 5513→4079; RAGRAF top-1 0/10→0/10, hit@5 2/10→1/10,
  MRR depth-50 0.1052→0.0721, tokens 9231→8492. No top-1 win and retrieval
  worsened on RAGRAF, so no `search_rerank` setting, no `rerank` response field
  and no call from `search_hybrid`/`op_search`. Check
  `tests/test_rerank_second_pass.py` (6 properties); document
  `docs/03_implementation/RERANK-SECOND-PASS.md`.

## [0.38.0] — 2026-12-28

### Added

- **Embedding backend parity: backend fingerprint in `vec_meta` and a mixing
  gate.** `compute.backend_fingerprint(kind, device)` gives a deterministic
  fingerprint (`onnx|device=cpu|onnxruntime=1.30.0`,
  `torch|device=cuda:0|torch=2.11.0+cu128|cuda=12.8|gpu=…`);
  `Embedder.last_backend_fingerprint` records the backend of the last encode.
  `vec_meta.backend` (DDL + catch-up migration) stores the fingerprint for new
  vectors, copies inherit the source's, reused rows keep their previous one,
  old rows stay NULL. `compute.parity_compare` measures min cosine, max
  coordinate diff and top-1/top-6 neighbour mismatches on the same texts;
  `embedding_parity` in `control.sqlite` stores confirmed pairs;
  `compute.parity_allows` (threshold `PARITY_MIN_COSINE = 0.999`) gates
  mixing: `op_search`/`op_doc_search_levels`/`op_doc_search` drop the query
  vector with a named reason when the query backend differs from the index
  backend without a confirmed parity record (lexical search still answers),
  and `indexer._build_lexvec` refuses to create new vectors with another
  backend without parity (reason in `notes`). Tool
  `tools/bench_embedding_parity.py` measures ONNX CPU, torch CPU and CUDA on
  the same texts, names llama.cpp/Vulkan as unavailable in RAGRAF and
  `--record` stores the pairs. Check — `tests/test_embedding_parity.py`
  (43 properties). Details — `docs/03_implementation/EMBEDDING-PARITY.md`.

- **Two inlet revisions and two write locks (`code-docs-split`, slice 5).**
  Per-inlet write locks: `Catalog.corpus_lock_path(category, inlet=...)` gives
  `locks/<corpus>.code.lock` / `locks/<corpus>.docs.lock` (without an inlet
  the old single lock stays); `acquire_corpus_lock`, `release_corpus_lock`,
  `touch_corpus_lock`, `corpus_lock_info` and the `inlet` field in
  `lock_report`; `corpus_lock(category, inlets=...)` takes the inlets' locks
  in order and releases already held ones when a later one is busy.
  `watch.run_reindex(..., inlets=...)` holds only the rebuilt inlet's lock
  (`watch.check` picks it from `inlets_changed`), CLI index/reindex, ensure
  and the panel take both. Per-inlet revisions: `rev_history.inlet`
  (`code|docs|all`; migrated in `store.init_control`), `rev.json` map
  `inlets: {code: rev-N, docs: rev-M}` (`ControlStore.inlet_revs`),
  `index_status.inlets.<inlet>.rev` (status snapshot 7 → 8);
  `ControlStore.reserve_rev` reserves the revision number atomically so
  concurrent code and docs rebuilds never share a `rev-NNNN`; a code-only
  rebuild carries the docs inlet (`Indexer._reuse_source` gives
  `("code", donor)`, docs files are not parsed, `_carry_code_rows(...,
  inlet="docs")` and `_carry_docs_layer` copy document tables). Also:
  `Indexer.beat()` refreshes both the corpus lock and
  `rev_history.heartbeat_at`, and `_progress` calls it, so a long CPG merge
  stage (measured 1724 s) no longer lets another process close the live
  revision as abandoned and take over the silent lock. Checks —
  `tests/test_inlet_revisions.py`, 41 properties.

- **Doc-only reindex without the code AST pass (`code-docs-split`, slice 4).**
  When only the docs inlet changed since the active revision
  (`inlets.changed_inlets` gives exactly `["docs"]`, donor `ready`, equal
  `config_hash` and `extractor_versions`), `Indexer.run` takes code rows from
  the donor (`_code_reuse_source`, `_carry_code_rows`: file/node/edge/
  text_chunk/web_route; `_carry_code_chunks`: code `ChunkRec` from the donor
  lexvec for `_build_lexvec`) and skips parsing the code-inlet files and the
  `resolve` block; resolve counters come from the donor coverage. Live check:
  rev-2198 (usual fast) 31.8 s, ast 8.412 s → rev-2199 (doc-only) 24.6 s, ast
  2.960 s, resolve 0 s, graph counters equal (1229/9792/153480). Checks —
  `tests/test_doc_only_reuse.py`, 23 properties.

- **Channel weights per inlet (`channel-weights-per-inlet`).** Fusion channel
  weights (lexical, vector, terms, symbol name) are now set per inlet
  (`lexvec.INLET_CHANNEL_WEIGHTS`, `inlet_channel_weight`,
  `override_channel_weights`, `search_hybrid(..., channel_weights=...)`); the
  defaults repeat the previous shared values (lex 1.0, vec 1.0, terms 0.8,
  name 1.0), so behavior is unchanged. Tool
  `tools/measure_channel_weights.py` (declared in `tools/release/manifest.toml`,
  `oneoff_shipped_now` 367) measured `lex` 0 / 0.4 / 1.0 per inlet on the golden
  sets (rev-2194, k=5): code — hit@5 0.8125 at 1.0 vs 0.5625 at 0.4/0.0 (lexical
  channel is essential); docs — hit@5 1.0 in all variants, MRR 0.50 → 0.75 →
  0.87 as lexical weight falls to 0. Defaults are not changed; numbers are in
  `docs/03_implementation/CHANNEL-WEIGHTS.md`. Checks —
  `tests/test_channel_weights.py`, 39 properties.

- **Doc chunk budget measurement (`doc-chunk-vector-budget`).**
  `src/ragraf/docbudget.py`: `budgets(max_tokens)` (temporary uniform budget
  maximum, state restored in `finally`), `summarize` (`chunks`,
  `vector_partial`, share, chars, `vector_chars`, `max_chunk_chars`, by kind),
  `rechunk` from stored `document_node`, `compare_variants`. Tool
  `tools/measure_doc_chunk_budget.py` (declared in `tools/release/manifest.toml`,
  `oneoff_shipped_now` 366): on rev-2193 the live index has 5936 doc chunks and
  9 `vector_partial` (0.15 %); node-path re-chunk gives 1200 → 36 partial,
  950 → 0, 800 → 0 (+13 / +27 chunks). Outline chunks (Markdown/JSON) use
  `BUDGETS["section"][0] = 500` (2100 chars), so the maximum 1200→950 does not
  change them. Checks — `tests/test_doc_chunk_budget.py`, 14 properties.

- **Named document boost (`named-doc-boost`).** A file name in the query
  (`README.md`, `manifest.toml`, `src/ragraf/facade.py`) is stripped from the
  vector query (`docname.extract`) while the lexical query keeps it, and chunks
  of the named file get their `score` multiplied (`docname.boost`, factor 1.5,
  re-sorted, `why` marked «имя документа»). It never filters: a wrong file
  name boosts nothing and the result stays the same (0 boosted, order and
  composition unchanged). `extra.named_doc_vector_without` /
  `extra.named_doc_boost` report the fact; a boost error only adds a `limits`
  note. Number-like tokens (`1.2`, `v1.2.3`) and `README.md.bak` are traps.
  Checks — `tests/test_named_doc_boost.py`, 24 properties.

- **Read position in `bench_run` (`rank-buckets-and-read-position`).** The
  `bench_run` operation now accepts `read_position` (CLI `--read-position`,
  MCP parameter `read_position`, default 1): the value is passed to `bench.run`
  and recorded in `config.read_position`, so a run with another read position
  is visible in the response and reproducible; `read_position <= 0` normalises
  to 1. Closes the boundary «read position is fixed at 1 in the bench_run
  response». Checks — `tests/test_bench_harness.py`, 140 properties
  (`summarise`/`run` read_position already covered; 140/140).

- **Embedding output contract: pooling, role labels, window, baseline
  (`embedding-pooling-contract`).** `embedding_contract` operation (enterprise
  feature `embedding-contract`, importance 8): on a three-text control set it
  measures `dimension`, `normalization` (L2 norm 0.99..1.01), `determinism`
  (two calls, cos ≥ 0.999999), `role_labels` (`[Q]`/`[D]` as ordinary text —
  the contract is NOT to add prefixes) and `window` (a text longer than 4000
  chars and its 4000-char truncation give one vector); the baseline (rounded
  vectors + sha256) lives in `control.sqlite.meta` (`embedding_contract`) and
  `action=check` compares cosine against it (`ok` / `changed` / `no_baseline`),
  `action=record` overwrites it. CLI `query embedding_contract --action
  check|record [--threshold 0.999]`, MCP `ragraf_embedding_contract`. Checks —
  `tests/test_embedding_contract.py`, 18 properties (traps: foreign dimension,
  unnormalised vector, non-deterministic embedder, baseline length, broken
  meta).

- **GGUF/llama.cpp embedder manifest and build compatibility
  (`gguf-embedder-manifest`).** `embedder_manifest` operation (enterprise
  feature `gguf-embedder`, importance 9): a closed manifest schema
  (`ragraf.gguf-embedder-manifest/1`) — `gguf_sha256`, `projection_sha256`,
  `llama_build`, `tokenizer`, `special_tokens`, `role_labels` ([Q]/[D]),
  `pooling_query`/`pooling_doc`, `projection`, `window`, `dim`, `quant`;
  `validate()` names every problem, `fingerprint()` is sha256 of the canonical
  required fields, `compatible()` compares an index manifest with a query one
  and `refusal()` returns a named mixing refusal; the saved manifest lives in
  `control.sqlite.meta` (`gguf_manifest`), `save=true` stores a valid one.
  CLI `query embedder_manifest --manifest <file|JSON> [--save]`, MCP tool
  `ragraf_embedder_manifest`. Checks — `tests/test_gguf_embedder_manifest.py`,
  43 properties (traps: missing field, foreign schema, bad sha, empty quant,
  pooling outside the list, dim<=0/bool, empty tokens, role doc missing,
  different quant/build/pooling/sha/dim/labels, non-object, JSON array).

- **Embedding drift probe and build passport (`embedding-drift-probe`).**
  `embedding_drift` operation (enterprise feature `embedding-drift`, importance
  9): samples chunks of the active revision (`sample` 1..200, `seed`), recomputes
  their embedding text with the current embedder and compares cosine against the
  stored vector; verdict `ok` / `drift` / `empty` / `unavailable`, minimum and
  mean cosine, per-chunk rows. The build passport — model, `model_version`
  (SHA-256 of the model artifact, short prefix; also filled into
  `vec_meta.model_version`), `artifact_sha256`, pooling, window, backend — and
  the last probe are stored in `control.sqlite.meta`; `index_status` (live part)
  shows `embedding.vector_state` = `ok` / `degraded` / `stale` / `unknown`.
  `lexvec` now stores the actually-embedded text in `vec_embed_text`
  (`semkey.embedding_key`), so a symbol chunk is probed by its semantic key, not
  its body; a legacy index without that table skips symbols instead of raising
  a false drift. A query longer than the 4000-char embedder window is named in
  `limits` instead of being cut silently. Checks —
  `tests/test_embedding_drift.py`, 33 properties (traps: wrong build, wrong
  dimension, legacy index, foreign revision, broken meta).

- **Question groups: authentic phrasings reported separately
  (`authentic-phrasing-eval-group`).** An optional `group` field on a question
  (slug `[a-z0-9][a-z0-9_-]{0,31}`, default `synthetic` when absent) marks
  questions written the way a user writes them — kept verbatim (only an outer
  strip in `normalise`). `rows[].group` carries the group, `summary.groups`
  and `summary.by_group` report `n`/`judged`/`unknown`/`hit`/`partial`/`miss`/
  `hit_share` per group so clean canned questions cannot hide rough ones;
  `paired_bootstrap`, `paired_sign_test` and `compare_runs` accept `group=…`
  and filter before counting. A question without the field gets no key, so
  `set_sha256` of existing sets does not move (`bench/eval.yaml` stays
  `50e63e7e4704…`). Checks — `tests/test_bench_harness.py`, 120 properties
  (22 new).

- **Rank buckets and precision at the read position
  (`rank-buckets-and-read-position`).** `bench.rank_bucket(rank)` maps a rank to
  `1` / `2-3` / `4-10` / `miss` (None, 0, >10, non-number are `miss`) and
  `bench.rank_buckets` histograms them; the summary carries
  `by_kind.definition.file_rank_buckets`, `by_kind.feature.rank_buckets` and
  the combined `rank_buckets`. `judge_passage` now records
  `metrics.answer_at_chunk` — the smallest prefix of hits that already contains
  the answer (or None) — and `summarise(rows, k, read_position=1)` reports
  `precision_at_read_position` per kind (definition/file_rank, feature/rank,
  passage/answer_at_chunk; callpath has no position) and overall; old passage
  rows without the field are skipped, not counted as misses. `run(...,
  read_position=…)` passes the position through; the `bench_run` operation
  signature is unchanged (position 1 in the response). Live run on
  `bench/eval.yaml`: rank_buckets {1: 3, 2-3: 4, 4-10: 2, miss: 5, total: 14},
  precision at position 1 — definition 28.6 %, feature 14.3 %, overall 21.4 %.
  Checks — `tests/test_bench_harness.py`, 140 properties (20 new).

- **Source drift signal for facts (`stale-model-drift-signal`).** A fact now
  reports whether the source it was stated from has changed since
  `stated_at`: `stale=true` when the file referenced by `provenance.source_ref`
  has mtime later than `stated_at` (reason names the change) or no longer
  exists, `stale=false` when the file is present and not newer (actually
  checked), and `stale=null` with a reason when it cannot be checked (external
  URL, empty reference, missing `stated_at`, unknown corpus root). A
  `:line`/`:start-end` suffix on the reference is stripped before the check.
  Computed in `FactStore._row_to_fact` for both recall paths; additive fields
  `stale`/`stale_reason`, no new operations. Checks —
  `tests/test_fact_source_stale.py`, 13 properties.

- **Memory telemetry fields (`memory-telemetry-fields`).** The call journal
  (`usage_call`) gains two additive columns: `mem_expired_hidden` (expired facts
  hidden in a memory answer, NULL when not measured) and `mem_refused_code`
  (machine refusal code as its own field, from `refused.code` or
  `FactError: <code>:`; fact values and secrets are never written). `usage`
  summary gains a `memory` block: recall calls/answered/empty/empty_rate,
  nearest-rank p95, refused counts by code, expired-hidden total, `extracted`
  (successful `fact_store`) and `confirmed` (successful `fact_observe`) as two
  different numbers, top-10 recall arguments with hit rate, active-fact TTL
  class distribution (`fact.ttl_class` now persisted), confirmed facts
  (`observations >= 2`), and `not_recorded` naming `review_state`/`scope` as
  fields not yet in the fact model. `usage` prints the block; `usage --json`
  carries it under the new key. Checks —
  `tests/test_memory_telemetry_fields.py`, 28 properties.

## [0.37.0] — 2026-12-27

### Added

- **Paired sign test on flipped questions (`paired-sign-test-ranks`).**
  `bench.paired_sign_test(rows_a, rows_b, level=0.05, split="all",
  by_fact=True)` reports how many units went up, down or unchanged between two
  runs, excludes ties from the denominator (`n_effective = up + down`), and
  computes the exact two-sided binomial p-value (no normal approximation:
  5 up / 0 down is still noise at p=0.0625, 6 / 0 is significant at
  p=0.03125). The unit is a question (repeats averaged, `unknown` excluded);
  paraphrases of one fact (same `kind` and recorded `expected`) collapse into
  one unit before comparison (`unit="fact"`). `compare_runs` now carries
  `sign_test` next to `same_set`/`rev` inside `bootstrap`, so
  `bench_run --baseline` delivers it without new operations. Checks —
  `tests/test_bench_harness.py`, 98 properties (17 new: 6/6, 5/5, downward
  symmetry, 4/1, ties out, fact variants, unknown/empty, level, split,
  compare_runs, determinism).

## [0.36.0] — 2026-12-26

### Added

- **Input source in the call record: the revision and hash of what was read
  (`input-source-in-intent-record`).** A third dimension of the call record
  besides protocol and effect: which document, on which revision and with
  which hash was read when the agent made the decision — «on what source
  revision was the call based». `usage_call` (control.sqlite) gets the
  `input_source` column (tailing ALTER migration; old rows NULL — «not
  recorded», not an error): JSON `{rev_id, corpus_hash, count, unresolved,
  truncated, docs[{path, sha256, rev_id, in_index}]}`. The document id is a
  path actually issued in the answer (`path`/`source_path`/`doc_path`, walk
  depth 6, duplicates collapsed, order as issued); the revision is the
  envelope's `rev_id` plus `corpus_hash` of the active revision; the hash is
  `graph.file.sha256` of that revision — the source revision, not the current
  disk file. A path absent from `file` of the revision (neighbour corpus, not
  indexed) is counted in `unresolved` and not passed off as a document with an
  empty hash; no paths (refusal, `found=false`, pathless op like `catalog`) →
  NULL, the source is not invented. Ceiling: 25 documents and 4000 chars of
  JSON (`MAX_INPUT_DOCS`, `MAX_INPUT_SOURCE_CHARS`), `truncated=true` when hit.
  Collected in `Facade._input_sources` from `Facade._record` (errors never
  take the record or the answer); `Telemetry.summary` reports
  `input_source_calls` (like `served_context_calls`). Only paths, revision
  and sha256 go to the journal — never document contents or arguments.
  Surface unchanged: 120 operations, 127 tools, 34 capabilities, fingerprint
  `67323cb169ae`. Check — `tests/test_input_source_journal.py` (25
  properties). Document — `docs/03_implementation/INPUT-SOURCE-JOURNAL.md`.

- **Fact memory: append-only superseded plus the observation count N
  (`memory-append-only-superseded-n`).** A rule rewritten three times with a
  flip between right and wrong is cured by append-only + superseded; a rule
  from a single run must carry N and be stored as «one observation» — N=1 is a
  hypothesis, not a law. RAGRAF's fact memory already had append-only history
  and superseded links; the missing piece was the count N. Added: the
  `observations` column in `fact` and `fact_history` (tailing ALTER
  migration, old facts get N=1); the append-only observation log
  `fact_observation` (one row per observation with its provenance; only
  INSERT; the migration backfills one observation for old facts from their
  provenance); the new operation `fact_observe` (facade, CLI
  `query fact_observe`, MCP `ragraf_fact_observe`) which confirms the ACTIVE
  statement: value unchanged, version v → v+1, N → N+1, the previous version
  goes to `fact_history` with its own N (`action=observed`,
  `superseded_by="{id}:v{v+1}"`), the observation is written to
  `fact_observation`, provenance of the active row is the latest
  observation's; `expected_version` is a CAS precondition (`version_conflict`);
  TTL is not extended and an expired fact is not revived; new value is a
  `fact_replace`/`fact_supersede` and restarts N at 1. Every fact carries
  `observations` (N), `strength` (`single_observation` at N=1, otherwise
  `multiple_observations`) and `observation_note` («одно наблюдение (N=1 —
  гипотеза, не закон)» / «подтверждено наблюдениями: N») in store, observe,
  replace, recall, asof and timeline; `fact_history` returns N for every
  version plus `observation_rows`; `fact_export` adds `observation_log` and
  `total_observations`; `fact_erase` deletes the log rows too. Provenance of
  an observation is checked by source kind (stated/document need a ref,
  system only in a system namespace, empty kind → legacy with a warning);
  confidence rules stay with the statement. Capability `memory-facts` (Pro)
  is unchanged; surface: 120 operations, 127 MCP tools, 28 subcommands, 34
  capabilities, fingerprint `67323cb169ae`. Check —
  `tests/test_fact_observations.py` (49 properties). Document —
  `docs/03_implementation/FACT-OBSERVATIONS.md`.

- **Graph-justification gate: the graph walk runs only for the kind of
  question that needs it (`graph-justification-gate`).** Before the graph
  channel, `route_question` classifies the question by a rule, not a setting
  and not a model: `single_fact` / `chain` / `summary` (`routing.question_kind`,
  `routing.graph_gate`). On a single fact the graph channel is NOT invoked:
  the answer goes through the flat hybrid search and the refusal is named —
  `graph_skipped: {reason: "single fact, chain length 0"}`. On a chain the
  channel is used (`walk: true`, `hop_budget: 3`, ops `callers`/`callees`/
  `impact`); with a start node `entity` (new optional parameter of
  `op_route_question`, CLI `--entity`, MCP `ragraf_route_question`) the gate
  walks the call graph (the same `_bfs` as `callers`: confidence floor,
  evidence per step) and returns `graph.walk {entity, direction, hop_budget,
  path_length, count, nodes [{fqn, name, kind, path, level, edge_kind,
  provenance, confidence}]}` — the path length and the nodes named, levels
  beyond the hop budget excluded, and a `limits` line. On a summary the walk
  is skipped on purpose: the corpus-level channel is `communities`/`repo_map`
  (`walk: false`, `hop_budget: 0`). A chain without `entity` or with an
  unknown symbol answers with `walk.found=false` and the reason named while
  the route itself stays `found=true`; `single_fact`/`summary` never walk even
  when `entity` is passed. Measured on CONBAT (10 questions of three types,
  `tools/bench_graph_gate.py`, `tools/data/graph_gate_conbat.json`, rev-0024),
  by type: single_fact — gate 4/4, flat top-1 4/4, graph not called (0 ms),
  decision 1 ms; chain — gate 3/3, graph reaches the target 3/3 (mean hop 1.3,
  41 ms) against flat top-1 2/3 (365 ms); summary — channel named 3/3 (0.2 ms).
  Along the way the §4a base caught a neighbouring defect: `search mode=code`
  fetched only `limit*3` candidates before the material filter, so documents
  about the same words crowded the code out (R10 returned 2 hits instead of 3).
  `mode=code` now uses the chunk-kind filter's pool (`max(limit*20, 200)`):
  code found 8/10 → 9/10 (R08 found, R10 back at rank 3), `auto` unchanged;
  check — `tests/test_search_code_fetch.py` (6 properties).
  Surface: 119 operations, 126 tools, 34 capabilities, fingerprint
  `9f410a2a1030`. Check — `tests/test_graph_gate.py` (67 properties),
  `tests/test_routing.py` 28/0. Document —
  `docs/03_implementation/GRAPH-GATE.md`.

### Fixed

- **Static-analysis pass over `src/ragraf` (`python-review`: ruff → bandit →
  pylint → mypy → ruff format).** The whole package was run through one chain;
  the registered set of findings went from 1 255 to 816 (ruff 290 → 0, pylint
  86 → 16, mypy 369 → 311, bandit 364 → 344, format 146 → 145), the rest is the
  known baseline (ratchet): a new finding fails the check. Removed and fixed:
  missing imports in annotations (`Any`, `Path`, `sqlite3` and others; 13 ruff
  F821 + 12 mypy name-defined), redefined functions and duplicated dictionary
  keys (`cpg.parse_calls_export`, `analysis.alive_files_total`,
  `settings.dedupe_report`), unreachable code after `return` in `lexvec`, a
  duplicate module docstring in `evidence_graph`, `raise … from` inside `except`
  (25), `zip(..., strict=…)` (10), unused imports and variables, import order,
  `datetime.UTC`/`collections.abc`. Security: `hashlib.sha1(…,
  usedforsecurity=False)` (8 places), XML parsing of Word/Excel/PowerPoint/EPUB
  containers moved to `defusedxml` (B314/B405; the dependency was already
  declared), `os.system("icacls …")` in `vault.py` replaced by
  `subprocess.run([...])` (B605). No operation signature, answer field or surface
  fingerprint changed (120 operations, 127 tools, 34 capabilities,
  `67323cb169ae`); checks — core suite 179/183 (4 environment failures named in
  the run), doctrine 57/0/0, a repeat run of the chain reports 0 new findings.

## [0.35.0] — 2026-12-26

### Added

- **Answer budget: a declared token ceiling and visible spend for read
  operations (`answer-budget`).** Five read operations (`search`, `symbol`,
  `code`, `callers`, `live_read`) now declare a token ceiling (tiktoken
  `o200k_base`) and return `budget {limit, used, truncated, reason}` with the
  result: `used` is the token count of the JSON `result` the agent receives,
  the method of counting is always named (`tiktoken:o200k_base`, or
  `approx:chars/4` without tiktoken). Over the ceiling the answer is cut
  deterministically by rank — a prefix of the list (`search`/`symbol`/`code`,
  `items` of `callers`, leading lines of `live_read` text); no element is ever
  cut in the middle; `kept`, `omitted`, `omitted_unit` and `rest` name how much
  was dropped and how to get the rest. `full=true` / CLI `--full` lifts the
  ceiling (`truncated=false`); an `answer_mode` answer is never cut; a refusal
  carries `used=0`; a counting error does not take the answer — it is named in
  `limits`. Ceilings come from measurement, not by eye:
  `tools/measure_answer_budget.py` over the fixed set
  `tools/data/answer_budget_ragraf.json` (10 questions, RAGRAF corpus) and
  `tools/data/answer_budget_conbat.json` (7 questions, CONBAT corpus) gives the
  maximum normal answer per operation and the ceiling is that maximum rounded
  up to 500 — search 5500, symbol 3000, code 20000, callers 3500, live_read
  6000 — so normal calls stay intact and only abnormal output is trimmed.
  `--check` verifies the declared ceilings against the measurement.
  The parameter `full` was added to the four operations' signatures and MCP
  schemas; surface: 119 operations, 126 tools, 34 capabilities, fingerprint
  `ef63997a1f16`. Check — `tests/test_answer_budget.py` (74 properties).
  Document — `docs/03_implementation/ANSWER-BUDGET.md`.

- **Visual-evidence crop of a document: page, sheet range, slide, table
  (`doc_crop`).** A `file:line` address is checkable for code and nearly
  useless for a table, slide or scan where the value is visible only on the
  image. Operation `doc_crop` (tool `ragraf_doc_crop`, capability
  `visual-evidence`, Enterprise, importance 8) returns a PNG crop at the same
  document-layer locator as `doc_get`: a PDF page (`path:page=N`; with `quote`
  a crop around the rectangle found by `search_for`, otherwise the whole page
  with a reason when the quote is missing or the page has no text layer), an
  Excel sheet range (`path:sheet=Name[!A1:C5]`; a Pillow layout over the cell
  values records every cell box and crops by the recorded bounds — named as
  not being the Excel engine), a PowerPoint slide or slide table
  (`path:slide=N`, `path:slide=N#table=M`; geometry of the shapes), a Word
  table (`path:table=N`; grid over the rows), an image (`path:image`). The
  crop lands in `.ragraf/crops/<sha20>.png` (state dir, outside `corpus_hash`);
  the key is deterministic, a repeated call returns the same file and bytes;
  `inline=true` adds `data:image/png;base64,...`. `doc_get` hints
  `visual_evidence` for croppable addresses. Absent renderer library,
  unsupported form or missing unit answer with a machine code and reason; on
  non-Enterprise editions — `EditionRefusal`. New dependencies are optional:
  `visual = [pymupdf>=1.24, pillow>=10]`. Surface: 119 operations, 126 MCP
  tools, 34 capabilities, fingerprint `3cb8055c3f28`. Check —
  `tests/test_visual_crop.py` (77 properties). Document —
  `docs/03_implementation/VISUAL-EVIDENCE.md`.

- **Answer cache bound to the index revision and the build.** `answer`
  now consults an `answer_cache` table in `control.sqlite` keyed by
  `sha256({op:"answer", args:{question, mode, limit, max_passages}, rev_id,
  code_fingerprint, exact_only})`; `code_fingerprint` is
  `mcp_server.build_fingerprint()`. A hit returns the stored envelope
  (`result`, `found`, `limits`, `stale_warnings`, `provenance`, extras such as
  `served_context`, `faithfulness`, `llm`) without search or model call —
  byte-identical to the miss path except the `cache {hit, key_rev, age_s,
  exact_only}` field; only accepted answers (`found` and `result.ok`) are
  cached, refusals are not. `answer_cache_put` deletes rows of other
  revisions (a reindex invalidates the whole cache) and keeps at most 200
  rows; a broken cache row or a cache I/O error is a miss (the full path
  runs) and never breaks the answer. Questions with an identifier or literal
  are marked `exact_only=true`; there is no semantic matching (named limit).
  Check — `tests/test_answer_cache.py` (50 properties); `answer` params and
  `returns` unchanged, surface fingerprint `d755c035b7da`. Details —
  `docs/03_implementation/ANSWER-CACHE.md`.

- **Registry is checked against the actual index (catalog_mismatch).** After a run, `ensure` compares the registry entry with the latest ready graph revision (`rev_id`, `corpus_hash`, `file_count`, `node_count`, `edge_count`, `capability`). A mismatch sets `status=catalog_mismatch` with the named fields, marks the registry entry `catalog_status=catalog_mismatch` + `catalog_note`, and never cancels the indexing; `catalog.summary()`/`ragraf catalog` show the last run date and trigger and the accounting line; `ragraf_context` reports registry-vs-disk revision in `catalog_consistency` with a stale warning. Check — `tests/test_registry_index_consistency.py` (26 properties).

## [0.34.0] — 2026-12-25

### Added

- **Retrieval metrics on provenance (RAGAs-style, no LLM judge).** The
  quality-loop measurement gains a `retrieval` block with three deterministic
  metrics on both layers: **Context Relevance** (share of top-k hits whose
  address belongs to the question's gold — to the code layer's `bench/eval.yaml`
  and a new `bench/eval_docs.yaml`, 6 document questions with expected paths
  and verbatim evidence), **Evidence Recall** (definition symbol / callpath
  callers / feature paths / document evidence phrases by normalized token
  recall ≥ 0.8) and **Faithfulness** (share of addressed hits that resolve to
  an existing non-empty corpus line, the expected symbol for definition
  questions). `quality_suite` passes the facade as `ops`; without it the block
  is `ok=false` with a reason. `retrieval` is excluded from `digest` (like
  `cases`, C7); `quality_diff` reports `retrieval_changed` and treats a
  change on the same revision as «расхождения». Check —
  `tests/test_retrieval_metrics.py` (45 properties). Details —
  `docs/03_implementation/RETRIEVAL-METRICS.md`.

- **Outline passages for Markdown and JSON.** A section that fits the section
  budget (`docchunk.BUDGETS["section"][0]`, 500 tokens → 2100 chars, 120 lines) is
  one passage with a file-line address (`path:start-end`) and an importance
  estimate; a big section is split by subheadings, a bigger leaf by lines; a
  large JSON document is split by top-level members (object keys or array
  elements; braces/commas inside strings and nesting do not move boundaries).
  Importance is a deterministic function of structure — Markdown heading level
  L: `1.0 − 0.15·(L−1)` (H1 1.0 … H6 0.25), preamble/headingless 0.5, JSON
  top-level member 0.9 — stored in `chunk_map.importance REAL` with the
  catch-up migration (`LexVecStore._migrate_doc_role`); code chunks and
  structureless windows keep NULL. The document layer holds the same passages
  (`document_chunk`: `kind="section"`/`"record"`, `heading_chain`, `part_of`,
  `provenance.reader`), so `doc_search`/`doc_get` resolve the address and
  `doc_validate` stays clean. Check — `tests/test_outline_passages.py`
  (47 properties). Measured (§4a, CONBAT unchanged): RAGRAF `mode=code`
  7/10 → 8/10 (= base 0.21.0), `mode=auto` found 6/10 before and after (6 < 7
  base predates this change; auto ranks mixed, mean 3.5 → 4.67 — named in the
  card). Details — `docs/03_implementation/PASSAGE-OUTLINE.md`.

- **Round 2 A/B follow-up: honest `dead_code`, exact-first `symbol`, complete
  measurement journal.** From the MD.Viewer.Windows round 2 comparison (8 ideas):
  `dead_code` classifies candidates by confidence — a file with incoming edges
  on its SYMBOLS from other files is `alive` (WindowChrome.cs: 19 edges from 8
  files; MathNodes.cs: 171 edges from 6 files; Localization.De/Es/Hi/Zh.cs:
  partial class L called from switch T), a partial class without symbol edges
  is `possibly_dead` with a reason, and only the rest is `dead`; symbols are
  split too (override / constructor / `On…` handlers and names mentioned in
  other files' text go to `possibly_dead`). The default answer is compact
  (confidence counters + first candidates with `path:line`, 7 913 chars on
  MD.Viewer rev-0001 instead of 55 975; the named request is in `query`);
  `full=true` / CLI `--full` returns full records and all lists (the whole
  call went from 167 925 to ~2×7.9k chars). `symbol` puts the exact match
  first (full name → type name → symbol name → file stem), and with more than
  10 hits returns the exact item in full plus the others as
  `name — kind — path:line` lines with «ещё M» and an inexact-match note
  (`symbol Cli` on MD.Viewer rev-0001: 50 hits, 3 979 chars measure instead of
  36 204); `--full`/`--limit` control the list. `measure.record` hashes the
  canonical JSON of args+kwargs into `args_digest`, adds the readable
  `args_label` (e.g. `detail=compact; budget_tokens=500`), writes an explicit
  `no_args` marker for argument-less calls and records `phase_source` /
  `query_id_source` (cli/env/none); `facade._record` derives the journal
  argument from kwargs too. A separate `query_id_conformance` (Qnn or
  `named:`) is reported next to `journal_completeness` with warnings listing
  «-» and free-text labels; `ab_audit --allow-label` accepts free labels.
  `replaces` is now verified only (the fact is found and `facts_with_span>0`);
  `replaces_claimed` stores the operation's claim, `usage` returns both
  counters and `replacing_output_chars` over the verified set (round 2: 26 of
  29 calls, 73 953 of 73 959 chars; empty `references`/`symbol` are `found=false`,
  `replaces=0`). New `tools/ab_metrics.py` computes the A/B metrics block from
  `measure.jsonl` + `control.sqlite` + `phases.jsonl` + logs + git (fixture:
  calls 50, chars 350 860, tokens 113 037, facts_with_file_line 813,
  usage_call 48, builds 16, commits 18, added 27). `tools/ab_audit.py` treats
  `tokens_total: null` as not named, accepts an arm without `measure.jsonl` as
  `not_applicable` (A/no-ragraf) unless its metrics claim RAGRAF, counts only
  paired phase intervals (REPORT 20.802 s, not 502; A P1 975.5 s with
  end-without-start listed), warns about zero-call phases P2/P3 and gaps
  without calls, and cross-checks `metrics.json` against the journal (catching
  `facts_with_file_line=0`, `phases.report=502`, `builds.attempts=0`,
  `files.created=0`). Tests: `tests/test_dead_code_candidates.py` (20),
  `tests/test_symbol_multi_hit.py` (16), `tests/test_ab_metrics.py` (29),
  `tests/test_ab_journal_v2.py` extended to 96 properties.

## [0.33.0] — 2026-12-24

### Added

- **Skill, CLI help and telemetry semantics aligned with the actual CLI
  (`skill-help-telemetry-sync`, `usage-agent-filter-flag`).** The `ragraf-core`
  skill promised `ensure <project dir>` that failed with `ConfigError`; it now
  passes (config is looked up in the registry/config dir, a broken registry
  entry is repaired). The skill and `reference/operations.md` say that
  `freshness` only reads (`read_only=true`, `stale_reason`, `recommendation`)
  and reindexes only with an explicit `freshness --reindex` (or
  `ensure`/`reindex`), name `repo_map.detail` `compact`, distinguish
  `replacing_output_chars` (actual replacing output) from
  `replaces_candidates_chars` (candidates, NOT savings) and mark
  `est_lines_not_read` as an estimate, mention `RAGRAF_MEASURE` in A/B and the
  `usage --agent AutoClaw` filter. `usage` gains `--agent-name` alias and
  `--json`; an unknown agent name now exits with code 2 and a hint listing
  known agents instead of silently returning zeros. New grep invariant
  `tests/test_skill_help_sync.py` (26 properties) fails when the skill/help
  drift from the code; `tests/test_usage_agent_filter.py` (14 properties)
  covers the filter; skill copies are re-synced (36 checked, 0 findings).
  Details — `docs/03_implementation/SKILL-HELP-SYNC.md`.

- **Light corpus profile (`index.light_profile`) and a size estimate before
  indexing.** The A/B run's `.ragraf` was 153.9 MiB (graph 44.8 + lexvec
  106.35) on ~300 files. `index.light_profile: true` (or `--light` on
  `index`/`reindex`/`ensure`) disables the vector layer for every indexing
  path: probe on MD.Viewer.Windows 1.7.0 (244 files) gives 71 MiB `.ragraf`
  (index 45 MiB: graph 19.8 + lexvec 27.3 + cpg residue 23), lexical `search`
  and `symbol` work, `vectors_indexed=0`/`vector_available=false` are named;
  `coverage.vector_layer` now reflects actual vectors (`created+reused`).
  `preflight.scan()["size_estimate"]` returns `light_mb`/`full_mb`/
  `light_saves_mb`/`basis`/`method` (linear estimate from the 244-file
  measurement, marked as estimate). Default stays full. Check —
  `tests/test_index_light_profile.py` (19 properties). Details —
  `docs/03_implementation/LIGHT-PROFILE.md`.

- **Duplicate name share: source breakdown and `artifacts/` excluded by
  default.** In the A/B snapshot 126 of 235 paths (53.6 %) had repeated names:
  101 files came from `artifacts/` (old package docs in .gitignore but not in
  the corpus excludes). Current MD.Viewer.Windows 1.7.0 measures 2 of 244
  (0.8 %, `Program.cs×2` in `src/`), so the warning does not reproduce on the
  fresh clone. ``CorpusScan.repeated_name_share` now returns `by_dir`; `ensure`
  prints «источники: docs/×1, wiki/×1» and names `artifacts/`; `artifacts/`
  added to `DEFAULT_EXCLUDES`/`EXCLUDE_DIRS` (CONBAT: 8 files zip/png/txt/md,
  no code, now out). Arbitrary `.gitignore` is intentionally not parsed — other
  dirs go through `query excludes add` (works pre-index). Check —
  `tests/test_duplicate_paths_share.py` (11 properties). Details —
  `docs/03_implementation/DUPLICATE-PATHS.md`.

- **Retrieval facts separated from diagnostic items; span ratio; compact
  repo_map; nearest-rank p95.** The A/B run had 183 «facts» / 43 spans
  (hit_rate 74.2 % by `fact_count > 0`, growing from `index_status` 29 items
  and `task_stats` 8/10/10), `repo_map` 65 facts / 11 spans, and p95
  1180.777 where nearest-rank gives 7033.479. `telemetry.DIAGNOSTIC_OPS` lists
  report-only operations; `Telemetry.summary` and `feedback.collect` return
  `retrieval_calls`/`diagnostic_calls`/`retrieval_facts`/
  `retrieval_facts_with_span`/`diagnostic_items`/`span_ratio` separately, and
  `hit_rate` = retrieval calls with `facts_with_span > 0` / retrieval calls
  (diagnostics excluded; old measure kept as `calls_with_any_fact`). `p95_ms`,
  `median_ms`, `max_ms` use `percentile_nearest_rank` (a real observation, no
  interpolation; `p95_ms_method` names it). `repo_map detail="compact"` returns
  `path`/`line`/`symbols` only (no `top`/`top_centrality`), every fact with a
  span; CLI/MCP accept `normal|deep|compact`. Check —
  `tests/test_fact_count_vs_span.py` (28 properties). Details —
  `docs/03_implementation/FACT-SPAN.md`.

- **Revision counters come from one source.** In the A/B run the indexer
  journal said rev-0001 `nodes=2242, edges=13304` while `rev_history` had
  `2906/13116`, and snapshot rev-0005 had `coverage.edges_stated+derived=14947`
  against `edge_kinds.total=14802`. `report.files/nodes/edges` now equal the
  sealed table counts (`actual_files/unique_nodes/actual_edges`), and
  `_write_coverage` computes `symbols`, `edges`, `edges_stated`, `edges_derived`
  from `node`/`edge` tables (same source as `edge_kinds` and `rev_history`).
  `indexer.revision_counter_check` compares coverage vs edge total vs
  `rev_history`; `index_status.result.counter_check` (snapshot version 7) adds
  a `limits` and `quality.problems` warning on mismatch; CLI `status` and
  `check` print the counters and say whether they agree. Check —
  `tests/test_revision_counters.py` (16 properties). Details —
  `docs/03_implementation/REVISION-COUNTERS.md`.

- **Two different numbers: `replaces_candidates_chars` vs
  `replacing_output_chars`.** The A/B run read `sum(replaces_chars)` = 1 324 497
  next to the replacing estimate 23 271 (a 57× gap), and «517 lines» was
  23271/45, not a measurement. `Telemetry.summary` now returns
  `replaces_candidates_chars` (`SUM(replaces_chars)` — candidates, NOT saving)
  and `replacing_output_chars` (`SUM(result_chars) WHERE replaces = 1`), with
  `*_formula`, `field_aliases`, `baselines` (4 chars/token, 45 chars/line) and
  `assumptions`; `est_lines_not_read` carries `est_lines_not_read_means`
  («ОЦЕНКА (не измерение): replacing_output_chars / 45») and
  `est_lines_not_read_label="оценка"`. `feedback.collect`/`render`,
  `analytics.export_payload` and CLI `usage` print both names with formulas;
  `by_kind`/`by_task` lines are marked «(оценка)». Check —
  `tests/test_replaces_chars_names.py` (24 properties). Details —
  `docs/03_implementation/REPLACES-CHARS.md`.

- **`freshness` is read-only by default; reindexing needs an explicit flag.**
  After the A/B run `freshness --force` reindexed the corpus inside the call
  (11.84 s and 7.03 s; rev-0004→5→6) and broke audit R3 (`rev_before ==
  rev_after`). `op_freshness(force=False, auto_reindex=False, reindex=False)`
  now only checks (`watch.check(auto_reindex=False)`): a stale corpus gives
  `stale=true`, `stale_reason`, `recommendation` and `read_only=true` without
  touching the index or `rev_history` (< 1 s on a small corpus). Explicit
  `query freshness --reindex` (with `--force`) reindexes and returns
  `reindex_seconds`, `rev_before`, `rev_after`, `rev_change`; in A/B mode the
  event `freshness_reindex` (phase, query_id, new rev, ms) is appended to
  `measure.jsonl`. `index`/`reindex`/`ensure` remain the explicit rebuild
  commands. Check — `tests/test_freshness_read_only.py` (25 properties).
  Details — `docs/03_implementation/FRESHNESS-READ-ONLY.md`.

- **Agent service directories stay out of the first index; `excludes`
  works before the first build.** The A/B run's first index included
  `.ghagent` (11 markdown; rev-0001 235 files → 224 after `excludes add`), and
  `excludes add` before the first build failed with «нужен существующий
  индекс». `DEFAULT_EXCLUDES` and `init_corpus.EXCLUDE_DIRS` now list
  `.ghagent`, `_work`, `BASE`, `.tmp` (`.work`, `_ab`, `_ab-*` were already
  there), so a fresh clone's first `index` skips them. The CLI `excludes`
  operation runs through `facade.excludes_preindex` / `_excludes_apply` when
  `graph_db`/`lexvec_db` do not exist yet (same logic as `Facade.op_excludes`:
  impact, refusal on code files without `force`, settings write). The
  duplicate-name share «путей с повторяющимся именем файла: N из M (P %)» is
  printed before indexing. Check — `tests/test_exclude_agent_dirs.py`
  (21 properties). Details — `docs/03_implementation/EXCLUDES.md` §7.

- **Test gate sessions are isolated from `task_stats`.** The A/B run had 63
  decisions of test sessions (`test-cli-plugin`, `ragraf-preflight`, `t-1`,
  `t-3`: `index_unused_warn` 35, `stale_index` 28) counted as task activity.
  `gate.is_test_session` marks a session as test by `RAGRAF_GATE_TEST` or by a
  known name (`test-*`, `ragraf-preflight`, `t-N`); their decisions go to
  `counters_test`, working ones stay in `counters`, and a decision carries
  `test: true/false`. Old state files split legacy test counters on open.
  `task_stats` counts `decisions_for_task` only for decisions of the task, its
  root and not test sessions (0 with no label); the report has separate
  `counters_test`/`sessions_test` and a line «тестовые сессии — отдельно».
  Checks and the installer preflight run hooks with `RAGRAF_GATE_TEST=1` and a
  temporary `RAGRAF_GATE_STATE`, so they no longer write into live counters.
  Check — `tests/test_task_stats_gate_isolation.py` (20 properties). Details —
  `docs/03_implementation/TASK-LABEL.md`.

- **C# 15 (`closed`/`union`) parses fully and the C# graph is sharper.**
  `csharp_parse_shim` masks the C# 15 contextual keywords `closed` and `union`
  for tree-sitter only (same byte length and line count, name position kept;
  PHP `.php:` forms untouched), so `MermaidDiagram.cs`, `Ast.cs`,
  `FrontMatter.cs` are no longer partial: probe on MD.Viewer.Windows 1.7.0
  (244 files) gives `files_partial = 0` and the `closed`/`union` types become
  class nodes with resolved inheritance (external inheritances left: 22 — only
  `Form`/`Control`/`IDisposable`/`Exception`). C# call receiver inference now
  keeps builtin types (`string.Trim`, `char.IsLetter`, `string.Join` →
  `@ext:cs:ext:builtin.…`), follows field/property chains declared in the file
  (`ctx.G`), foreach variables and casts; member chains over types declared
  elsewhere become `@ext:cs:ext:member.…` instead of being looked up by bare
  method name. Ambiguous method edges on the probe: 744 vs 2031 before (A/B
  revision had 1034 on smaller code). `repo_map` puts `path` on every `top`
  symbol and `line: 1` on `top_centrality` entries: span share 100 % (90/90;
  was 16.9 %). `indexer.parse_health` reports `files_partial` and
  `partial_warning`, and `index_status` adds the partial warning to `limits`.
  Check — `tests/test_csharp_partial.py` (21 properties). Details —
  `docs/03_implementation/CSHARP-SEMANTICS.md` §8.

- **CPG disabled reason, initiator and C# CPG support.** After the docs
  reindex of the A/B run rev-0005/rev-0006 became `capability=degraded` with
  `joern_used=0` while `joern_enabled: true`, and the cause was recorded
  nowhere. `cpg_disabled_decision` now names it (`budget:`, `config:`,
  `fast_mode:` with initiator `indexer`/`config`/`watch`, or the Joern
  failure); `rev_history` gains `cpg_disabled_reason`, `cpg_initiator`,
  `cpg_downgrade_reason` (catch-up migration), `rev.json`'s `cpg` block and
  `index_status.result.cpg` gain `disabled_reason`/`initiator`/
  `downgrade_reason` (`STATUS_SNAPSHOT_VERSION = 6`), coverage gets
  `cpg_disabled`/`cpg_initiator`, and `status` prints the reason. C# CPG:
  `csharpsrc2cpg` is discovered and selected when C# is the majority language
  (previously only PHP/Python were counted, so MD.Viewer's 78 C# files were
  ignored for its one build Python script and CPG «confirmed 0 of 95»);
  `normalize_joern_name` strips the C# signature; the fqn resolver matches
  `props.qname` (`fullname_qname`, `cpg_call`). Probe: 3 C# files, 6 calls after
  filter, 5 confirmed by C# semantics, `capability=full`. Check —
  `tests/test_cpg_reason.py` (32 properties). Details —
  `docs/03_implementation/CPG-REASON.md`.

- **A/B v2 journal fields and full CLI journaling.** `usage_call` and
  `usage_session` gain `phase` and `query_id`; `usage_call` gains `accepted`
  (layer heuristic: found and no error), `hits` (result length via
  `result_hits`) and `exit` (layer/command exit code); the catch-up migration
  keeps old rows with NULLs («not recorded»). `measure.record` writes `hits`
  and `accepted`, takes empty `phase`/`query_id` from `RAGRAF_PHASE` /
  `RAGRAF_QUERY_ID`, and in A/B mode (either variable set) enables the journal
  by default at `<cwd>/.work/measure.jsonl`. Every CLI command except `query`
  (journaled per operation by the facade) writes a journal row with its real
  exit code: `ensure`, `index`, `catalog`, `usage`, … `measure` gets
  `journal_completeness(rows)` and `Telemetry.summary` reports
  `journal_completeness` and `calls_with_ab_fields`; `summary(since_ts=…,
  until_ts=…)` cuts a consistent snapshot by ts. `tools/ab_audit.py` gates a
  two-arm fixture (100 % rows have `phase`/`query_id`, non-query CLI present,
  completeness ≥ 0.95, `summary.json` recomputed from JSONL, control.sqlite
  columns and fill, `--until-ts` boundary). Check —
  `tests/test_ab_journal_v2.py` (66 properties). Details —
  `docs/03_implementation/AB-JOURNAL-V2.md`.

### Fixed

- **Task labels live per corpus root and reach every CLI process.**
  `GateState` kept ONE `current_task` record for the whole registry, so a
  `task_set("", root=other)` or a label of another project overwrote the label
  of the working root (A/B run 23.12.2026: 8 of 31 `usage_call` rows carried a
  label). Labels are now a dict `tasks[_path_key(root)]`: clearing or setting
  one root never touches another; the legacy single `current_task` file is
  migrated. `Facade.task_source` names where the label came from (`explicit` /
  `named` / `session`), `task_set` returns `applied` / `label_source` / `root`
  and the CLI prints the applied label; a live facade (MCP) picks up a label
  set later via `_pickup_named_task` and `Telemetry.set_task` updates the open
  session row. Gate decisions now carry the named task of their root and the
  `root`; `task_stats` with no label reports `decisions_for_task = 0` instead
  of counting every decision in the file. `RAGRAF_GATE_STATE` isolates the
  state file for tests and A/B runs. Check — `tests/test_task_label.py`
  (34 properties, including 27 independent facades of one root all writing
  the same label). Details — `docs/03_implementation/TASK-LABEL.md`.

- **`ensure <directory>` no longer fails with ConfigError on a broken registry
  entry.** A registry entry whose `config` pointed at a directory (or was
  empty) made `ensure` call `load_config(entry.config)` and return
  «каталог, а не файл конфигурации». `ensure._entry_config_path` resolves a
  real YAML: the entry's file, or a candidate in `paths.config_dir()` by root,
  category or project name (`<name>.yaml`, `<slug>.yaml`) whose `root` matches
  the entry's root; a repaired entry is written back and named in `notes`
  («запись реестра починена: config = …»), and with no suitable YAML `ensure`
  returns `status="error"` naming the broken value, the candidates tried and
  the `register` command — never an exception. `Catalog.register` stores only
  an existing file in `config` (a directory or empty string is not written);
  `cmd_register` passes the actually loaded `cfg.config_path`. Checks —
  `tests/test_ensure_entry_config.py` (21 properties) and
  `tests/test_ensure.py` (29/29). Details —
  `docs/03_implementation/ENSURE-ENTRY-CONFIG.md`.

- **Ensure no longer calls a deleted index «actual».** After `.ragraf` was
  removed while the registry still remembered `rev-0001`, `ensure` answered
  `actual` (creating only `watch_fingerprint.json`) and the next `search`
  failed with `IndexNotBuilt`. `watch.storage_gap(cfg, rev_id)` now checks
  that `graph.sqlite` and `lexvec.sqlite` exist and that the graph has a ready
  revision; `indexed_hashes` does not fall back to the registry while a gap
  exists; `watch.check`/`quick_check` treat it as «индекс не создан», the
  freshness cache is invalidated, and recovery uses a full rebuild
  (`forced=missing_storage`); `ensure --no-index` with a gap returns `error`
  «индекс отсутствует». Check — `tests/test_ensure_missing_index.py`
  (20 properties).

## [0.32.0] — 2026-12-23

### Added

- **Fact export and physical erasure with backup and audit.**
  `fact_export(namespace, subject, fact_id)` returns every version and source
  (`facts` + `history`, provenance, intervals, `reason`, `superseded_by`;
  deterministic order; an empty slice is an answer, not an error).
  `fact_erase(fact_id, subject, namespace, reason, confirm)` physically deletes
  `fact` and `fact_history` rows and their `fact_fts` entries: a reason
  (`reason_required`), a scope (an empty call is `scope_required`) and
  `confirm=True` are required — without confirm `confirmation_required` reports
  `facts`/`history`/`fact_ids` and changes nothing. Before deletion a backup is
  written to `<ragraf_dir>/backups/facts-erase-<UTC>.json` (failure aborts with
  `backup_failed`); after it an audit note (`task=fact_erase`: how many facts,
  the reason, who) is added, its failure is named `audit_error` without
  cancelling the deletion. The answer carries `residual_fts` (0 — no leftovers),
  `fts_removed` and `elapsed_ms`. `ragraf_fact_erase` requires the `admin`
  scope (a read token cannot call it); `ragraf_fact_export` is a read; `forget`
  stays soft. CLI `fact_export` / `fact_erase` (`--confirm`), MCP
  `ragraf_fact_export` / `ragraf_fact_erase`; surface 118 operations, 125
  tools, 28 subcommands, 33 capabilities, fingerprint `3f8c76f04d9d`. Check —
  `tests/test_fact_export_erase.py` (37 properties). Document —
  `docs/03_implementation/HARNESS-MEMORY.md`.

- **Fact supersession: a replacement carries a reason, history keeps
  `superseded_by`, contradictions are reported.** `fact_supersede(fact_id,
  value, reason, valid_to)` requires a non-empty `reason` (`reason_required`)
  and takes an optional end of validity for the new value (`valid_to`, half-open
  interval; unparsable date or `valid_to <= now` → `bad_date`). The history row
  of the replaced version stores `reason` and `superseded_by =
  "{fact_id}:v{version}"`; `fact_history` and the `replace`/`supersede` answers
  carry it. `fact_store` with confidence >= 0.8 on the same subject and a close
  predicate with a different value now requires `reason` (`reason_required`,
  detail names the conflicting fact); close predicates are normalized forms
  equal or one a word-boundary prefix of the other ("цена" and "цена за штуку"
  are close, "цвет" and "размер" are not). New `fact_contradictions(namespace,
  subject, min_confidence=0.8)` lists pairs of active facts of one subject with
  close predicates, different values and confidence above the threshold, with
  the provenance of both. Additive migration adds `fact_history.superseded_by`
  and `fact.reason`; `fact_replace` keeps its contract (reason optional) and
  also fills `superseded_by` and accepts `valid_to`. CLI `fact_supersede` /
  `fact_contradictions` (`--valid-to`, `--reason`), MCP `ragraf_fact_supersede`
  / `ragraf_fact_contradictions`; surface 116 operations, 123 tools, 28
  subcommands, 33 capabilities, fingerprint `3dcd6f920a6f`. Check —
  `tests/test_fact_supersession.py` (40 properties). Document —
  `docs/03_implementation/HARNESS-MEMORY.md`.

- **Flaky vs regression classification for flipped cases.** `quality_pair` and `ragraf_quality_pair` accept optional `reruns` (`{case_id: [statuses]}` or `{case_id: {statuses, owner}}`). A flipped case is blocked first (`blocked=true`, verdict `worse`); `classify_flip` then reports `<3` reruns → `needs_reruns`, all fail → `regression` (`fix`), 0–1 fail of ≥3 → `flaky` (`block=false`, `debt=true`, `quarantine_allowed=true`, owner required: `assign_owner` / `track_with_owner`), 2+ not all → `mixed` (block), `unknown` → `mixed`. When every regression is classified `flaky`, the verdict is `flaky`. Check — `tests/test_flaky_classification.py` (27 properties).

## [0.31.0] — 2026-12-22

### Added

- **Fact quality bench: a golden set and metrics for the facts memory.**
  `bench/facts_eval.yaml` — 40 questions of four families (10 each):
  `fact_recall` (what is known about X; recall@3 on relevance order),
  `fact_asof` (what was true on a date; half-open interval), `fact_changes`
  (what changed over a period; timeline intervals) and `fact_related` (what
  is linked to tag Y). The fixture plants 18 facts about the corpus with dates,
  sources and tags, history replacements, one forgotten fact, one TTL-expired
  fact, two derived facts without a source and six deliberate conflicts
  (`fact_exists` before the answer). Metrics: `recall_at_k`, `asof_accuracy`,
  `changes_accuracy`, `related_accuracy`, `source_share`,
  `contradictions_detected`/`expected`, `tokens_est` (chars/4), per-question
  verdicts and a deterministic `digest`. The runner reuses `bench.py`
  (`canonical_json`, `compare_runs` paired bootstrap, `same_set` by set
  sha256 that now includes the fixture); `tools/bench_facts.py` runs a set
  and compares with a baseline. No new operations or tools: surface unchanged
  (114/121/33, fingerprint `1bfaad2e8393`). Enterprise extension of
  `bench-harness` (module and tool excluded from the Community build). Check —
  `tests/test_fact_quality_bench.py` (32 properties; measured 40/40 hit,
  recall@3 100, as-of 100, source share 88.2 %, contradictions 6/6,
  ~986 tokens). Document — `docs/03_implementation/FACT-QUALITY-BENCH.md`.

- **Answer scenario strata.** A rubric scenario may carry `stratum` from the closed list `normal`, `multi_source`, `insufficient`, `untrusted_context`, `stale_source`, `scope_limited`, `follow_up` (default `normal`; a value outside the list is a schema problem). `evaluate`/`run_rubric` rows carry the stratum; `summarise.by_stratum` reports per stratum `scenarios`, `judged`, `unresolved`, `passed`, `pass_share`, `failed` ids and `reasons`; `validator_compare` reports per stratum corrections and regressions by id. The shipped `bench/answer_rubric.yaml` labels three `normal` and three `insufficient` scenarios. Check — `tests/test_generate.py` (117 properties).

## [0.30.0] — 2026-12-21

### Added

- **Served-context journal: what actually reached the prompt.** `answer` now
  returns `served_context` in the envelope and writes it to the call journal
  (`usage_call.served_context`, catch-up column): for every search hit before
  truncation — `rank` and `score` — plus `chunk_id`, `path`, `start_line`,
  `end_line`, `in_prompt` and `cut` (`passages` / `max_passages` /
  `prompt_chars` / empty). `generate.context_trace` computes the trace from
  the same `build_prompt` blocks the model sees, so a document dropped at the
  top-k boundary is told apart from one that was in the prompt. Migration
  adds the column (old rows keep NULL — "not recorded"); `usage` summary adds
  `served_context_calls`. No new operations or tools: surface unchanged
  (114/121/33, fingerprint `1bfaad2e8393`). Check —
  `tests/test_generate.py` (103 properties). Document —
  `docs/03_implementation/ANSWER-LAYER.md`.

### Fixed

- **Cycle guard sees another RAGRAF run in the same tree.** Measured 21.12.2026:
  the weekday 01:00 cycle started while the release run (another task, another
  session, continued after a host restart) was still in progress — `cycle_guard`
  looked only at the last occurrence of its own task and answered "free", so the
  cycle began writing into the tree during the release. `foreign_active()` now
  also reads fresh active runs (`running`/`waiting_approval`/`queued`) whose
  `workspace_root` is this tree: a writer task (label with `Ideas` or `выпуск`)
  or an unlabelled manual session with activity not older than `--idle-minutes`
  yields verdict 10 naming the run; read-only tasks (schedule keeper, git bot,
  roadmap) and silent runs are ignored. Check — `tests/test_cycle_guard.py`
  (15 properties, 3 new).

## [0.29.0] — 2026-12-21

### Added

- **Multi-corpus hub: verified by measurement; single-corpus `fanout` calls go
  through the sticky worker; cheap fingerprint freshness.** The multi-corpus mode
  (federation `fanout.py`, per-thread `FacadePool`, one embedding model per
  process, corpus as a call argument, MCP dispatcher thread pool, machine-level
  JVM gate, indexing slots) was checked against its acceptance numbers on
  19.12.2026 on 54 corpora (8 threads): 54 corpora in one fan-out — 1.83 s warm
  (cold 5.19 s); 108 corpus tasks warm — 3.70 s; 100 separate single-corpus calls
  across 8 client threads — 3.48 s; all corpora open — 897 MB; second
  `index_status` — 0.48 ms; an unknown corpus is named in `not_consulted`.
  Fixed: (1) `fanout.search` used to spawn its own `ThreadPoolExecutor` per call
  when `workers < 8` and routed a single-corpus target past the sticky workers
  (corpus → thread by crc32, facade already open there) — a single target and
  `workers=1` now use the sticky executor (multi-target `workers=1` runs in the
  calling thread); 100 separate single-corpus calls 9.63 s → 3.48 s. (2)
  `check_stale=True` used to run the full content hash per corpus inside the
  fan-out (13.0 s on 54, budget exhausted, 34 not consulted) — it now uses the
  cheap fingerprint check (`watch.quick_check`, no file reads): `stale=false`
  only on proof, otherwise `stale=true` with the reason and a limits note; 54
  corpora with `check_stale=True` — 4.3 s, 12 not consulted. Boundaries named:
  five corpora over 5 GB (`iya.ru` lexvec 32.8 GB, `176.99.5.35` 29.4 GB)
  excluded from the acceptance set; `use_project` remains process-scoped (stdio:
  one process per client), the corpus is selected per call. No new operations or
  tools: surface counts unchanged (114/121/33). Check — `tests/test_fanout.py`
  (40 properties). Document — `docs/03_implementation/MULTI-CORPUS-HUB.md`.

- **Corpus inlets, slice 3: readers do not wait for a rebuild; `inlet` on grep and
  literal hits.** The guard checked freshness with `run_reindex`, which took the
  corpus lock with the default 120 s wait: any read of the same corpus during a
  documents rebuild (callers, impact, search) hung for up to two minutes before
  answering from the previous revision. Now `run_reindex`/`watch.check` accept
  `lock_wait_sec` (None keeps 120 s for writers: ensure, index) and the facade
  guard and explicit `freshness` pass 0.05 s — a busy lock yields `stale=true`
  with the reason naming the holder (`Catalog.corpus_lock_info`: pid, heartbeat
  age) and the answer carries the previous revision. `grep` and `search_multi`
  (literal hits) now carry `inlet` like `search`. No new operations or tools:
  surface counts unchanged (114/121/33), fingerprint `1bfaad2e8393`. Check —
  `tests/test_inlet_split.py` (73 properties, incl. the busy-lock bait).

- **Entity and relation descriptions in document-graph extraction
  (rich-entity-relation-extraction, slice 1).** The extraction prompt now asks
  for a `description` — a one-sentence retelling, not a quote — on every entity
  and relation; `quote` stays a mandatory verbatim substring of the chunk, so a
  description never rescues a fact without a citation (`quote_not_in_chunk`).
  Additive columns `entity.description` and `entity_relation.description` with
  a catch-up migration in `docgraph.ensure_schema` (PRAGMA table_info + ALTER
  TABLE); descriptions are whitespace-collapsed, capped at 240 chars, a
  non-string gives an empty description while the fact still lands; the first
  non-empty description per fact wins deterministically. The global level of
  `doc_search_levels` (`duallevel.facts_of_chunks`) now returns `description`
  and falls back to a legacy SELECT on a database without the column. Default
  `llm_prompt_version` bumped `docgraph-v1` → `docgraph-v2` (a new input: old
  cache answers are not reused). Checks — `tests/test_docgraph_extract.py`,
  50 properties (19 new: stored descriptions, stats, skipped run keeps them,
  bait without quote, migration, legacy read, default prompt version).

- **Global questions get top-level community reports (hierarchical communities,
  slice 1).** A `search` call classified as `global` by the router ("how is it
  built", "architecture", "subsystem") now carries a `communities_global`
  block: up to three top-level community reports (`communities` operation,
  `paths` mode, level 2 of 3), ordered by matched query words (plus glossary
  terms: «поиск» → search) and then by size, with `matched_tokens`,
  `matched_members`, `title`, `summary`, `basis` and the build digest. The hits
  and their order are unchanged — the block is a separate envelope key plus a
  `limits` line. Capability `community-hierarchy` is enterprise: without it the
  block arrives with `available=false` and a reason; without `routing.py`
  (Community build) there is no block at all. The communities build (~260 ms)
  is cached on the facade per revision (first global search 1.65 s, repeat
  269 ms on RAGRAF). Checks — `tests/test_communities.py` (33 properties,
  section 8) and `tests/test_communities_global.py` (16). Surface unchanged
  (114/121/28/33, fingerprint `1bfaad2e8393`).

### Fixed

- **Federated search freshness no longer eats the answer budget (multi-corpus
  hub, slice 4).** Measured 20.12.2026 on 54 corpora: `check_stale=True` (the
  default) took 5.60 s against a 4 s budget and left 12 corpora in
  `not_consulted` — the per-corpus freshness check ran inside the sticky worker
  after the search, so one slow tree walk (rdpmon 1.1 s, GIT 0.9 s) held the
  thread and the queue behind it never started. Now the cheap fingerprint check
  runs in daemon threads outside the search pool, only for corpora whose search
  actually succeeded (a `no_index` corpus is never walked — `sysadministrator.ru`
  cost 6.4 s for nothing), and the queue is closed at the deadline: an unfinished
  check reports `stale=true` with a budget reason while the corpus keeps its
  hits. The walk itself was halved: the exclude pattern set is compiled into one
  regex with a group per pattern (967,363 per-pattern matches on one tree →
  one match per set; rdpmon scan 2.35 → 1.23 s under profiler). Result:
  **4.02 s**, `budget_exhausted` **0** (was 12), 49 of 52 checks decided by the
  deadline. Checks — `tests/test_fanout.py` (48 properties, section 11) and
  `tests/test_exclude_defaults.py` (29, section 6).

- **Federated search cold start: one glossary parse per process instead of one
  per facade (multi-corpus hub, slice 5).** Measured 20.12.2026: a cold `fanout`
  across 54 corpora took 5.03 s against 1.88 s warm; profiling showed the first
  `op_search` on every fresh pool facade spent ~115 ms of ~155 ms parsing the
  shared glossary YAML (`glossary.load`) — 54 times per process. The parsed
  glossary is now cached per process by (path, size, mtime_ns); edits get a new
  key, errors are not cached. Result: cold fanout **3.15 s** (was 4.97–5.03 s),
  first search on a new facade 155 → 39 ms (warm 25 ms). Check —
  `tests/test_glossary_terms.py`, 40 properties (section 8: same object, an
  edited file is re-parsed, an error does not stick, different paths are
  separate entries).

## [0.28.0] — 2026-12-19

### Added

- **Fact TTL by knowledge class.** `TTL_CLASSES` maps a closed set of classes
  to days: `identity` 0, `topic` 90, `stance` 180, `tone` 14, `link` 365,
  `rule` 0 (0 means no expiry). `fact_store` accepts `ttl_class` and an
  explicit `ttl_days` (including 0) overrides the class; the answer names
  `ttl_class`, the resolved `ttl_days` and `ttl_source`
  (`explicit`/`class`/`default`); an unknown class is refused with
  `bad_ttl_class` and the class list, and nothing is stored. Expiry still
  only hides (`expired_hidden`, `include_expired`), rows are never deleted,
  and `fact_replace` without `ttl_days` does not extend the deadline. CLI
  `--ttl-class`, MCP `ttl_class` in `ragraf_fact_store`; surface counts
  unchanged (114/121/33), fingerprint `1bfaad2e8393`. Check —
  `tests/test_fact_ttl_classes.py` (19 properties).

- **Corpus inlets: code and docs have their own hashes.** `inlets.py` splits the
  scanned files into two inlets by one rule — a file parsed by a tree (`code`) or
  everything else (`docs`) — and computes each inlet's hash with the same formula
  as `corpus_hash` (`inlet_hashes()["all"]` equals `corpus_hash` byte for byte).
  On a sum mismatch the watcher derives the expected inlet hashes from the
  `file` table of the active revision and names the diverged inlets in
  `inlets_changed` (`freshness`, `ensure`). When only `docs` changed,
  `choose_mode` picks the fast mode without CPG — regardless of the index age or
  the change count, and even when the drift journal is empty (the previous rule
  read the journal, saw "unknown" and chose the full CPG rebuild — 1333 s vs
  25–36 s for a single Markdown edit, measured 13.12.2026). A changed config
  disables the shortcut. No new operations or tools: surface counts unchanged.
  Check — `tests/test_inlet_split.py` (40 properties, incl. the empty-journal
  trap and an end-to-end doc-only `watch.check`). Document —
  `docs/03_implementation/INLET-SPLIT.md`.

- **Corpus inlets, slice 2: hit provenance and visible inlets.** Every `search`
  hit now carries `inlet` (`code` or `docs`, the same rule as the inlet hashes)
  and the envelope carries `inlet_mix` (hits per inlet); it is not a replacement
  for `material` — a `.json` file is `material=data` and `inlet=docs`. `freshness`
  reports `inlet_hashes` (`code`, `docs`, `all` = `corpus_hash`) on the full
  check; `index_status` gains an `inlets` block (`code`/`docs`/`all` with file
  counts and hashes from the active revision's `file` table); the status snapshot
  format version is 5 so a snapshot without the block is not served. No new
  operations or tools: surface counts unchanged (114/121/33), fingerprint
  `1bfaad2e8393`. Check — `tests/test_inlet_split.py` (53 properties).

## [0.27.0] — 2026-12-18

### Added

- **Fact recall ranking: FTS5, explicit order and a scored relevance order.**
  A virtual table `fact_fts` (subject, predicate, object_value; `unicode61`)
  lives in `control.sqlite` next to the facts and is maintained in the same
  transactions as `store`/`replace`/`forget`; the catch-up migration fills it
  with active facts and drops stale rows. The index finds words and prefixes
  (`"версия"*`) with AND across terms — no morphology, which is named as a
  boundary; FTS keywords and quotes are neutralised, a query without letters
  falls back to LIKE. New column `importance` 1..10 (default 5) on `fact` and
  `fact_history`; `fact_store` accepts it and `fact_replace` keeps the old
  value when omitted. `fact_recall` gains `order_by` (`updated` default —
  the previous format and order unchanged — `confidence`, `relevance`,
  `importance`), `min_confidence` and `as_of` (facts valid at a moment via the
  temporal model, forgotten-later marked `deleted_later`). The relevance
  order scores `0.5·relevance + 0.2·confidence + 0.2·recency + 0.1·importance/10`
  (`RECALL_WEIGHTS` constants; relevance is normalised −bm25, recency decays
  over 30 days), exposes `score` per fact and `weights` in the answer, ties
  break by `fact_id DESC`. No new operations or tools: surface counts stay
  114/121/33, fingerprint 3f98798c67f3. Check — `tests/test_fact_recall_ranking.py`
  (41 properties).

- **Graph ranking: PageRank and personalized PageRank over the code graph.**
  New closed module `graph_rank.py`, operation `ranking` (tool `ragraf_ranking`,
  capability `graph-ranking`, enterprise, 8/10). Without seeds — classic
  PageRank (a node is important if important nodes link to it); with `seeds`
  (names/fqn separated by commas) — personalized PageRank whose restart mass
  starts at those symbols and spreads along links; `reverse` flips the
  direction (who calls the seed instead of whom the seed calls). Scores are
  normalized to 1 and comparable within one revision; the top is deterministic
  (score descending, then `node_id`), limited to symbol nodes with a path so
  external stubs do not answer "start reading here". Engines `torch` and pure
  Python with the backend named in `status`; the graph is read via
  `graph_algo.load_graph`. Measured on rev-1992: PPR from `stable_id` —
  `util.py:stable_id` 0.498 → `compute.py:encode` 0.071 → `GpuUnavailable`
  0.016; 9051 nodes, 123 095 edges. Surface: 114 operations, 121 tools,
  33 capabilities. Check — `tests/test_graph_rank.py` (19 properties).

- **Term map auto-expansion: transliteration and identifier splitting.** `synonyms.py` gains `split_identifier` (camelCase/snake_case via `util.split_words`), `translit_ru` / `translit_latin_to_ru` (fixed language tables) and `auto_expand`: Russian query words are matched against corpus identifier names through forward/reverse transliteration and a joined phrase, and Latin camelCase/snake_case tokens are split; everything is restricted to the revision's name vocabulary, limited to four additions, only ADDS words and reports `terms_applied` with `source=auto`, `rule=translit|split`. Auto words also feed the name channel; the vector query is unchanged. Check — `tests/test_synonyms.py` (26 properties).

## [0.26.0] — 2026-12-17

### Added

- **Graph coverage: the limit of the evidence named in the answer itself.**
  New closed module `graph_coverage.py`, operation `graph_coverage` (tool
  `ragraf_graph_coverage`, capability `graph-coverage`, enterprise, 8/10) and a
  `coverage` field in the answers of `callers`, `callees` and `impact`: how many
  code entities were extracted, how many external stubs exist, and for call
  edges (`calls`, `calls_heuristic`, `calls_builtin`) — total, resolved, to an
  external stub, to a missing node — plus `resolved_share`, `complete`, the
  number and the top examples of unresolved names. The field stands in every
  answer: non-empty, empty, unknown symbol, and when the evidence cannot be
  computed it is `{known: false, reason}` instead of a silent gap. Measured on
  rev-1982: 123 144 call edges, 85 956 to external stubs, resolved share
  30.2 %. Cached per (connection, revision). Surface: 113 operations, 120 tools,
  32 capabilities. Check — `tests/test_graph_coverage.py` (19 properties).

- **Answer validator on and off over the same generations: the price of the
  faithfulness gate in numbers.** Operation `answer_validator_regressions`
  (tool `ragraf_answer_validator_regressions`, capability `answer-generation`,
  enterprise, 8/10) judges the SAME saved generations (model text plus context
  passages) twice — with citation validation off (raw text delivered; citations
  split into confirmed and invented by the passages) and on (`validate`: an
  answer without citations or with an address outside the passages is rejected
  with its code). The summary counts corrections (raw failure → passed with the
  validator), regressions (raw pass → validator rejected), false refusals of
  the validator, rejections by code (`rejected_no_citations`,
  `rejected_invented_citations`, `rejected_other`), and citation precision and
  coverage before and after, separately. An acceptance rule is enforced in the
  report: rejecting a correct answer shows up in `regressed_ids` and
  `false_refusals_on` instead of being hidden behind "became cautious". No
  model and no regeneration are needed. Surface: 113 operations, 120 tools.
  Check — `tests/test_generate.py` (78 properties, 25 in the validator
  section).

- **Bench judge validation: word forms, strict and normalized measures, κ, rescoring.** `judge_passage` now keeps both measures side by side: the strict `answer_recall`/`evidence_recall` (unchanged, old runs stay comparable) and the normalized `answer_recall_norm`/`evidence_recall_norm` over light Russian stems (`stem_ru`), so «32 часа» and «32 часов» no longer turn a correct answer into a miss; the judge version is `passage-v2-forms`. Added `cohen_kappa` (agreement, expected agreement, κ; degenerate pe=1 → None with a reason), `verdict_agreement` (by question id, deterministic sample, disagreements listed) and `rescore_saved` (recomputes saved passage rows with a shift report; missing `context` is named, not hidden). Check — `tests/test_bench_harness.py` (81 properties).

### Fixed

- **PHP structure survives tree_sitter_language_pack 2.x.** The PHP extractor
  imported `get_parser` without a fallback, so an interpreter with 2.1.1
  (which exposes only `get_language`) failed every PHP file: on corpus
  iya-platform 1 240 of 2 090 files (59.3 %) were reported unparsed, while
  generic languages parsed through their own fallback. `php_ast.build_parser()`
  now tries `get_parser` first and falls back to `Parser(get_language(...))`;
  the same helper is used by the generic extractor, the `preflight` timing
  sample and the pipeline grammar probe. Check — `tests/test_lang_routing.py`
  (58 properties, 2 for the fallback).

- **`query excludes --action add --target <dir> --force` is honored by the
  CLI.** In the query parser `--force` is stored in `force_check` (shared with
  `freshness`), while the excludes dispatch read only `args.force`; the flag
  was silently dropped and adding a directory with code files always refused.
  Check — `tests/test_exclude_settings.py` (59 properties).

## [0.25.0] — 2026-12-16

### Added

- **Answer rubric: judge the answer, not only the retrieval.** Operation
  `answer_rubric` (tool `ragraf_answer_rubric`, capability `answer-generation`,
  enterprise, 9/10): a separate layer over saved generations (`answers`, a
  YAML/JSON file — reproducible without a model) or a live run (`live=true`
  calls `answer` per scenario). The rubric in `bench/answer_rubric.yaml` gives
  each scenario an expected behaviour (`answer` / `refuse` / `clarify`),
  required facts, allowed source prefixes and a minimum of citations. The judge
  is deterministic: behaviour, fact coverage by tokens (threshold 0.8),
  citation precision (`citations` against `invented`), allowed sources and the
  citation minimum. The summary reports the share that passed the rubric, fact
  coverage, citation precision and coverage, correct / false / missed refusals;
  scenarios without a model are counted as `unavailable` and stay out of the
  denominator, and a scenario with no answer is a `no_answer` failure, not a
  pass. Surface: 111 operations, 118 tools. Check — `tests/test_generate.py`
  (53 properties, 31 in the rubric section).

- **Recheck before write: live file against the active revision.** Operation
  `recheck` (tool `ragraf_recheck`, capability `recheck-source`, enterprise,
  8/10): the on-disk file's sha256 (no cache) is compared with `file.sha256`
  of the active revision; claims `path:line|needle` are checked against live
  text. On a stale file a claim is not confirmed even when the needle still
  matches (`stale_source`); `verified` is true only when every path is fresh
  and every claim is ok; a path escaping the root via `..` is never read.
  Check — `tests/test_recheck.py` (20 properties).

- **Bench bootstrap: paired CI over questions, set hash, dev/holdout split.**
  `bench_run`/`ragraf_bench_run` accept `baseline` (JSON of a previous run),
  `split` (dev by default; holdout is not used for tuning) and `seed`. The
  answer always carries `set.sha256`, `set.holdout_sha256`, `set.splits`,
  `config.rev`, `config.split`, `config.seed` and raw `rows`; with `baseline`
  it adds `bootstrap`: paired percentile bootstrap of the current-minus-
  baseline score difference (hit=1, partial=0.5, miss=0), 95 % CI,
  `significant`, `n_pairs` — the unit is a QUESTION, repeats are averaged
  first (120 scenarios × 3 repeats → n=120), `unknown` is excluded, the seed
  is fixed and `same_set` compares the set hash. Check —
  `tests/test_bench_harness.py` (50 properties).

- **Temporal model for facts: validity intervals, `fact_asof`, `fact_timeline`.**
  `fact` and `fact_history` get three additive columns — `valid_from`, `valid_to`
  (NULL means still valid) and `recorded_at` — and `fact_history` also keeps the
  `reason` of the closure. The interval is half-open `[valid_from, valid_to)`:
  `store` opens it, `replace` closes the previous version and opens a new one,
  `forget` closes it with the reason. The migration fills old rows from
  `created_at` and closes forgotten ones at `updated_at`. New operations:
  `fact_asof` returns the versions whose interval covered the moment (including
  ones replaced or forgotten later — `superseded_later` / `deleted_later`), and
  `fact_timeline` lists intervals and closure reasons. A moment is an epoch
  number or `YYYY-MM-DD` (UTC midnight). Same model as the document layer
  (`doc_asof`). Surface: 111 operations, 118 tools. Check —
  `tests/test_fact_temporal.py` (31 properties).

## [0.24.0] — 2026-12-13

### Added

- **Fact provenance: stated, derived, from a document, system.** `fact` and
  `fact_history` have four additive columns — `source_kind`, `source_ref`,
  `stated_at`, `author`; the migration is catch-up, old rows get `legacy` and
  are not blocked. `fact_store` accepts provenance, `fact_recall` returns it,
  and the history of replacement and forgetting stores the provenance of the
  version.
- Rules: `stated`/`document` without `source_ref` — refusal `provenance_required`
  with the list of missing fields; `derived` no higher than 0.7
  (`confidence_too_high`); confidence ≥ 0.8 with a declared kind requires
  `stated`/`document`; `system` only in namespace `system*`/`service*`;
  "inferred" is normalized to `derived` — the dictionary is the same as in the
  document layer. Check — 21 properties.
- **Fact memory writes carry the expected version: check and write in one
  step.** `fact_replace` and `fact_forget` accept `expected_version` and are
  applied atomically (`UPDATE ... WHERE version = ?`): if the fact changed
  after the read, a `version_conflict` refusal arrives with the current version,
  and the value and history do not change — instead of silently overwriting
  someone else's edit. A race for the key in `fact_store` now returns the same
  machine-readable `fact_exists` (flag `race`), not a raw `IntegrityError`: the
  partial unique index decides, not a check in code. The refusal says whether
  it is retryable (`retryable`), so the "re-read — retried" loop is limited to
  one step. Without `expected_version` the behavior is as before. Check —
  `tests/test_fact_cas.py` (23 properties).
- **Corpus exclusions became a managed command instead of manual config
  edits.** The reason was measured on 13.12.2026: two drafts in `.tmp/` of
  RAGRAF's own corpus made it into the revision — the doctrine gave three
  "files without a place" errors and a revision/scan mismatch. Now `**/.tmp/**`
  is in the static list of the corpus, and an arbitrary service directory is
  removed by a command: `query excludes --action add|remove|show|impact` (MCP
  `ragraf_excludes` with the same actions), in the panel — the "Exclusions" tab
  with a "Check effect" button. A simple directory name is accepted, including
  hidden ones (`.tmp`): the validator has been taught about the leading dot
  and still rejects templates, slashes, `..` and `.ragraf`, as well as names
  ending in a dot (Windows discards such a dot, and the exclusion would stop
  matching the scan). Writing goes through ONE function `excludes.apply` —
  both for CLI/MCP and for the panel: otherwise the panel would allow what the
  CLI refuses. The refusal on loss of code files and `force` are preserved;
  `remove` of a missing name is a fact of the answer, not an error. Document:
  `docs/03_implementation/EXCLUDES.md`; agent rule — `AGENTS.md` §4.6. The
  number of operations and tools did not change: the actions of an existing
  operation were extended.

- **Code no longer loses to documents: the role adjustment has been brought
  home.** Measurement on 12.12.2026: on the RAGRAF baseline table (ten
  questions about code), the results consisted of the project context document,
  `community/CHANGELOG.md`, `PROMPT-*.md` and `docs/skills/**`: auto 5/10,
  code 7/10 against the baseline 7/8. The cause was analyzed by role: agent
  rules (`agent_rules`) were not penalized at all (1.0), while plan, report and
  changelog were penalized 0.6–0.65 — that was not enough, because a
  description of the work is longer than code and wins by volume. Now
  `agent_rules` — 0.7, plan/report/notes/readme — 0.5, changelog — 0.55,
  reference — 0.75, and build data (`.yaml/.toml/.json/.ini`) — also 0.7
  (previously `bench/eval.yaml` and `tools/release/manifest.toml` came first
  on code questions). After the fix: **RAGRAF auto 7/10, code 9/10** (was
  5/7), **C# 10/10**, `@1` 5 → 7, `@3` 7 → 9, average rank 2.2 → 1.6, Q05 —
  from 3rd place to first. Triggered roles are still visible in
  `doc_role_prior`, the document does not disappear from the results. The rule
  `AGENTS.md` §4.35 is aligned with the new values.

- **Indexing queue and a machine-wide JVM gate, dispatcher thread pool (stage
  4 of the multi-corpus mode).** New module `src/ragraf/indexqueue.py`: no more
  than `RAGRAF_INDEX_SLOTS` (2 by default) concurrent runs PER MACHINE; slots
  are file locks in `catalog/locks/index-slot-<N>.lock`, the owner's pid in
  the adjacent `<slot>.pid` (on Windows a locked byte cannot be read, and the
  owner would not be named exactly when needed). `Indexer.run` is now wrapped
  in a slot — all paths (ensure, watcher, panel, CLI) obey one limit; a refusal
  names the occupied slots. The JVM lock moved from the corpus directory to the
  MACHINE-WIDE `catalog/locks/jvm-limit.lock` (`joern_server._machine_gate_path`):
  previously two different corpora did not see it and started two JVMs side by
  side, and a hundred corpora — a hundred JVMs. `ensure --all --stale-only`
  walks the registry and rebuilds only those corpora whose freshness could not
  be proven by the input fingerprint. The MCP dispatcher reads stdin in a
  single loop and serves requests with a thread pool (`RAGRAF_MCP_WORKERS`,
  4 by default) with an output lock; the facade now ALWAYS comes from the pool
  — otherwise sqlite would refuse on a foreign thread. Measurement: while the
  fan-out over 57 corpora took 4,636 ms, a parallel `symbol` answered 192
  times, median **11.9 ms**, worst **109.6 ms** (task threshold 300 ms). Checks
  — `tests/test_index_queue.py` (20 properties) and
  `tests/test_mcp_concurrent.py` (15 properties).

- **Corpus map `corpora_map` (stage 3 of the multi-corpus mode).** New module
  `src/ragraf/corporamap.py` and operation `corpora_map` (MCP
  `ragraf_corpora_map`, CLI `query corpora_map`): name, root, revision, mode,
  files, nodes, edges, indexing time, whether indexing is running. Cost is part
  of the contract: only the registry and `stat`, not a single facade opened, no
  corpus SQLite, no tree walk: **median 2.95 ms for 100 corpora** (task target
  50 ms), live registry (72 corpora) — 3.4 ms. Freshness is honestly named: by
  default `stale: null` with a reason, because fingerprint comparison is a tree
  walk and a different mode (`check_stale=true`); status snapshots are read
  only with `detail`. A corrupted snapshot does not break the map: the row has
  `error` with a reason, the rest stay in place. Named sets are visible in
  `available_contexts`, the filter is `context`. Check —
  `tests/test_corpora_map.py`, 24 properties.

- **Federated search across several corpora (stage 2 of the multi-corpus
  mode).** New module `src/ragraf/fanout.py` and operation `search_corpora`
  (MCP `ragraf_search_corpora`, CLI `query search_corpora`): one query — up to
  100 corpora, a response for each with ITS `index_rev`, merging by RANKS (RRF,
  k=60), because scores of different corpora are incomparable, and a time
  budget for the whole walk. A corpus that did not answer is named in
  `not_consulted` with a reason (`no_index`, `unknown_corpus`, `no_config`,
  `budget_exhausted`, `error`), and a refusal of the evidence threshold is an
  honest "not found", not a corpus failure. Reading does NOT rebuild someone
  else's: `stale` is named, the index is untouched. Threads — eight
  long-lived ones with corpus-to-thread PINNING (crc32): without it a corpus
  landed in a new thread every time and paid for opening again — measurement
  on 54 corpora: 4,283 ms median BEFORE pinning and **1,398 ms after**
  (task threshold 2,500 ms); 108 requests across corpora — **2.87 s**
  (threshold 5 s), RSS 866 MB, errors 0. Check — `tests/test_fanout.py`,
  32 properties (canaries: a corpus without an index, a corpus with a checksum
  mismatch, a corpus failing with an exception, budget, unknown name,
  repeat determinism).

- **Corpus as an argument of a read operation and a facade pool (stage 1 of
  the multi-corpus mode).** Task of 11.12.2026, §3–§4. Module
  `src/ragraf/pool.py`: a facade belongs to the **thread** that opened it
  (`threading.local` + LRU/TTL/cap), because passing a facade to another thread
  gives 53 errors out of 54 (`src/ragraf/store.py:52`, `check_same_thread`
  must not be disabled). In MCP any of the 45 read operations accepts
  `corpus`, `corpora` or `context`: the choice lives exactly for the duration
  of the handler and does not change the session one; the response names the
  requested corpus and ITS `index_rev` (invariants 1–2 of the task). Write
  operations (`ensure`, `compact`, `secret_*`, `invariant_*`) do NOT accept
  a corpus choice: one agent must not change someone else's index by naming it
  in an argument. Refusals name the reason: unknown corpus — with the registry
  list, a set of several corpora and `corpora` of two names — stating that
  federated search is a separate operation `search_corpora`. Checks —
  `tests/test_facade_pool.py` (26 properties) and
  `tests/test_corpus_param.py` (31 properties: two temporary corpora, two
  threads and the command line).

- **One embedding model per process and a cheap `index_status` (stage 0 of the
  multi-corpus mode).** Measurement on 11.12.2026: the first search over a
  corpus cost 0.85–1.5 s and +550 MB, because `Facade.__init__` creates an
  `Embedder`, and that raised its own `TextEmbedding` for every instance: ten
  corpora — 2.2 GB, eight threads — 6.9 GB. Now the model is one per process
  (`_MODELS` in `src/ragraf/embeddings.py`, key — model name and cache
  directory), ONE thread builds the load, the others wait on an event instead
  of creating a copy; a load error and a wrong dimension do not go into the
  cache. Second blocker: the `index_status` snapshot fingerprint included
  `control.sqlite`, where telemetry writes on every call, and the snapshot was
  never recognized as valid once (second call — 3,660 ms). The fingerprint is
  narrowed to `graph` + `lexvec` with their `-wal`, and the volatile part of
  `control` (size, quality journal, drift summary) is computed live: median of
  the second call **1.65 ms** (sandbox corpus) and **1.8 ms** (production;
  spread 1.7–3.2 ms) instead of 3,660 ms. Measured on 10 corpora sequentially:
  **3.11 s**, RSS 642 MB, 0 errors, models in cache — 1; on 40 corpora —
  7.17 s and RSS 654 MB (plateau). Checks — `tests/test_embedder_shared.py`
  (19 properties) and `tests/test_status_snapshot_cheap.py` (20 properties);
  the property "control is not in the fingerprint, but the size is fresh" was
  moved to `tests/test_storage_policy.py`.

- **CPG stage telemetry: journal, process snapshots and a hang indicator.**
  Measurement on 11.12.2026: "silence for 13 minutes with a live process" was
  taken for a hang, although a full run of this corpus takes 935 s and about
  14 minutes of them are the CPG stage (`stage_timing`, rev-1830). The cause
  of the invisibility is measurable: the Joern console at level `WARN`
  (default `conf/log4j2.xml`) prints NOTHING, the output was taken by
  `communicate()` only after exit, and the server mode sent stdout/stderr to
  `DEVNULL`. Module `src/ragraf/cpg_telemetry.py`: journal
  `.ragraf/cpg/logs/cpg-<ревизия>-<режим>-<метка>.log` with line-by-line
  reading of output, a process tree snapshot every 5 s (CPU, working set,
  threads, handles, JVM count) in `cpg-heartbeat.json` and a live line in the
  progress, a hang indicator `[stall]` with numbers and a JVM thread dump
  (`jcmd`), journal thinning. The Joern level is raised to `INFO` only for
  this process (`SL_LOGGING_LEVEL`), so the journal shows real steps:
  `Start of pass`, `Pass … completed in N ms`, `closing graph`. The revision
  liveness indicator is updated by the snapshot, not only after the stage: a
  run longer than the abandonment threshold no longer looks abandoned. By
  default a hang is only named; `RAGRAF_CPG_STALL_ACTION=kill` turns the
  indicator into a tree failure. Check — `tests/test_cpg_telemetry.py`,
  65 properties. Analysis — `docs/03_implementation/CPG-TELEMETRY.md`.

- **Backups of the secrets storage.** Owner 11.12.2026: the storage is the
  only copy of access values, and if lost there was nothing to restore from.
  Module `src/ragraf/backups.py`: a copy is one archive (the storage database,
  its master key and a manifest with sha256), a database snapshot through the
  SQLite backup API (copying the file with a live WAL loses records). Structure
  `тип/год[/месяц]`: `daily`, `weekly`, `monthly` — with a month, `yearly` —
  without. A copy is written only when the period has changed AND the content
  differs from the previous copy of the same type (the archive is
  deterministic, comparison by sha256). Restore verifies hashes, keeps the
  previous state alongside and does not overwrite the key without `--force`.
  Settings — a new "Backups" tab: path (empty — `%HOME%/Backups.RAGRAF`) and
  four toggles (all enabled by default). Runs: panel thread (at start and every
  30 minutes), the "Make a backup now" button and `ragraf backup run` for the
  scheduler. Check — `tests/test_backups.py`, 28 properties.

### Fixed

- **`-p` with a corpus DIRECTORY no longer looks like a permissions problem.**
  Measurement on 13.12.2026 from the MultiTool client report: `-p <corpus dir>`
  gave "could not parse YAML … Permission denied". The cause is not ACL: on
  Windows opening a directory as a file itself gives `PermissionError [Errno 13]`
  (verified directly), that is, the message described the argument type but was
  read as access rights — the agent bypassed `ensure` and built the index
  manually via `index`. Now the CLI resolves a directory to a config: via the
  registry (root match) or via `config/<имя>.yaml` next to the tree, with an
  explicit hint on stderr; if there is no config — the refusal names both ways
  (a YAML file or `ensure <каталог>`). `config.load(<каталог>)` answers
  "a directory, not a configuration file" and no longer mentions YAML or
  permissions. Check — `tests/test_project_arg.py`, 11 properties (in the
  `core` group). Agent instructions were updated by the same change:
  `integrations/AGENTS.md` (rule 9 and a row in the refusal table),
  `integrations/CLI-FIRST.md` (EN and RU blocks),
  `integrations/HARNESS-INTEGRATION.md` (semantics of `--project`).

- **The "Agent knowledge" tab no longer returns to "Overview".** Measurement
  on 11.12.2026: the panel redraws the markup on every state poll, `render()`
  recreated the `<iframe>`, the page inside loaded from scratch and lost the
  selected tab (for example Research). Now the frame is created once and moved
  into the new markup (moving a node does not reload the document), the
  knowledge page reports the selected tab to the parent by a message, and
  `?tab=` restores the choice after the panel itself reloads.

## [0.23.0] — 2026-12-11

### Added

- **Question routing: mode, keys and operation plan.** Operation
  `route_question` (tool `ragraf_route_question`, feature `query-router`,
  enterprise, importance 9/10): rules without a model — `naive` (a literal in
  quotes), `local` (a code identifier, "where / in which file", "who calls"),
  `global` (design, "subsystem", "across"), `hybrid` (the rest). The response
  has: mode, mode for `search`, keys of two levels, a plan of real facade
  operations (each one verified) and reasons — which word decided the mode.
  The route does not execute operations: it names the plan.

### Measured

- RAGRAF (10 questions): auto — found 7, @3 0, @5 3, average rank 7.43;
  route — 7, @3 4, @5 7, rank 3.14. Better on 7 questions, worse — on none.
- CONBAT (10 questions): auto — 10/10, @1 5, @3 7, @5 10, rank 2.20; route —
  the same hits, @3 10, rank 1.60. Better on 3, worse — on none.

## [0.22.1] — 2026-12-11

### Fixed

- **Starting with the "wrong" interpreter no longer gives an obscure error.**
  The panel, started by an interpreter without PyYAML
  (`C:\Program Files\Python314\python.exe`), showed "check failed: ConfigError"
  for 62 developments out of 70: `config.load` failed on every corpus, and only
  the exception class name went into the response, so the cause had to be
  looked for manually. Now the entry points (CLI, MCP server, panel) check
  PyYAML on the first line — the only dependency without which no corpus
  config can be read — and if it is missing they restart with a working
  interpreter: the `.interpreter` marker (written by RAGRAF itself after a
  successful start), then the working copy's `.venv`, then `~/.ragraf/venv`,
  or an explicit `RAGRAF_PYTHON`. If there is nowhere to restart, the reason,
  the interpreter name, what is missing and the exact install command are
  printed — exit code 3; help and `--version` are not blocked. The panel and
  registry `check_error` now carries the type AND text of the reason. Check —
  `tests/test_bootstrap.py`, 27 properties, canaries: `--version` without
  dependencies, `RAGRAF_NO_BOOTSTRAP=1`, absence of candidates, a marker
  pointing nowhere.
- **Installing from source is described where it is looked for.** New section
  "Running from source: the interpreter must have dependencies" in
  `docs/02_architecture/INSTALL.md`; a rule and a row in the refusal table in
  `integrations/HARNESS-INTEGRATION.md` and `integrations/AGENTS.md`; section
  "Interpreter and dependencies" in the README of each harness (13 directories);
  a paragraph in the README in seven languages.

## [0.22.0] — 2026-12-11

### Added

- **Context answer with citation verification.** Operation `answer` (tool
  `ragraf_answer`, feature `answer-generation`, enterprise, importance 9/10):
  question → search → passages with `путь:строка` addresses → the model answers
  only from them → each of its references is checked against the results. An
  answer without references is rejected, and a reference to an address outside
  the results is rejected too, with the list of invented ones. An explicit
  "this is not in the passages" is a legitimate answer without a reference.
  Without a model — a reason code, not an empty answer and not an exception.
  Check — 22 properties.

### Measured

- Live answers (rev-1830, DeepSeek): "where is the function stable_id defined"
  → `src/ragraf/util.py:199` — correct; "how is the corpus checksum computed"
  → `src/ragraf/watch.py:318` (within the passage range); a question outside
  the corpus ("borscht recipe") got an honest refusal with references to
  places where the phrase occurs as a test query. Citation verification
  confirms the address IN THE PASSAGE, not the exact statement line — this is
  named in the answer's limits.

## [0.21.1] — 2026-12-10

### Fixed

- **Inter-file calls in Python and other languages are no longer invisible.**
  The resolver only parsed string stubs `@ext:method:%` (the PHP path), and a
  call that produces an `external` NODE was not resolved at all: 80,794 edges
  into stubs, proven inter-file ones — 6 per 1,100 files. A second pass
  resolves a stub by UNIQUE name (the symbol is declared in exactly one file);
  an ambiguous name stays unresolved, because choosing would be a guess. The
  edge — `calls_heuristic` with `evidence_kind=name_inference` and confidence
  0.6; the original edge into the stub is kept as evidence "target not found".
  Check — 15 properties, canaries: an ambiguous name and an `overrides` edge.

### Measured

- **17,682** inter-file links resolved (was 6 proven, 0 derived); `callers` for
  `src/ragraf/util.py:stable_id` returns 42 links instead of an empty list,
  `proven` is still false. Community hierarchy: `mode=graph` enabled, levels
  127 → 122 → 121 (largest 364 / 236 / 81 files, cohesion 0.64–0.74), all
  clusters marked `basis=derived`.
- The baseline table did not change: C# 10 questions — 10/10, recall@1 5,
  @3 7, @5 10, average rank 2.10; the five A/B queries are the same; RAGRAF —
  6/10, @5 4, average rank 5.83.

## [0.21.0] — 2026-12-09

### Added

- **`ragraf_grep` tool in MCP.** An exhaustive text scan of the index
  (`op_grep`) was available only from the CLI: it was not in the tool list.
  Now it is declared in all three places (list, description, handler) —
  a surface of 103 operations / 110 tools. The trigger was measured: an
  overview of a set ("where does X occur") could not be built in MCP.
- **`--brief` flag in the CLI.** The compact response view (without the
  ledger, keeping facts and the `brief_omitted` field) was an argument of
  every MCP tool and was missing from the command line. One rule lives in
  `src/ragraf/brief.py`; both channels call the same one.
- **Check on other corpora.** `tools/bench_corpus_questions.py` runs a set of
  questions from JSON against any corpus: recall@1/3/5/10, mean rank,
  non-code share. Measurements and analysis — §17 of the report.

### Changed

- **Test code is code, but not implementation** (`pathclass.is_test`,
  factor 0.55). On RAGRAF's own corpus, first place for the question "where
  is the corpus checksum computed" was held by `tests/test_evidence_floor.py`.
  On the C# corpus the rule not only does not hurt but also improves
  ordering: recall@1 4 → 5, @3 6 → 7, mean rank 2.50 → 2.10.
- **A symbol name is independent evidence.** The evidence threshold (0.20.1)
  was discarding hits from the name channel: `ComLimitPolicy.cs` does not
  contain the words of the question "measurement limits". With the fix, ten
  C# questions again give 10/10 (without it — 7/10).

### Measured

- **Porting the rules:** C# corpus 10/10 (recall@5 10, mean rank 2.10);
  RAGRAF (Python) 7/10 with `mode=auto` and 8/10 with `mode=code` (recall@5
  8, rank 2.88); MD.Scribe (PHP) 2/10 and 3/10. The causes are named: a
  Russian question against English identifiers, README stronger than code,
  the `share` threshold depends on the corpus language (RAGRAF: @5 1 → 4
  with the threshold; MD.Scribe: 4 → 2 with the threshold).

### Fixed

- **Rule label in the delivery manifest.** The `**/.ragraf/**` rule was moved
  above `**/*.tmp`: temporary files of the fixture index were counted by
  the "`*.tmp`" rule, and its "guard" label disagreed with fact.
- **One-off tools counter** in the manifest (355 → 356) — otherwise two
  checker checks failed on their own declaration.

## [0.20.1] — 2026-12-09

### Added

- **Evidence threshold per passage.** Ranking answers "what comes earlier in
  the list" but not "is there an answer in the corpus": first place went to
  any query. Now a passage remains only with evidence — an identifier from
  the question, a file name from the question, or a share of significant
  words in the text not below the threshold. Empty after the threshold is
  `found=false` with a reason, not a top-5 of garbage; the `evidence` block
  names how many were cut and what proves each remaining one.

### Measured

- **Cosine does not separate relevant from empty on this model**: an empty
  query gave 0.627, a real one — 0.658. So proximity is left disabled
  (`search_evidence_floor = 0`) and works only as explicit additional
  evidence. The word share separates cleanly: empty 0.00–0.33, real
  0.50–1.00 — hence the default `search_evidence_share = 0.5`. Check on the
  live corpus: real questions 6 of 6 kept their output, empty ones 4 of 4
  got a refusal.

## [0.20.0] — 2026-12-09

### Fixed

- **Canon was chosen by short path — and the copy from the root became the
  canon.** On the measurement corpus, next to the project tree lay a
  byte-identical copy `Sources/Transposition.cs`; its path is shorter, and
  the rule declared it the canon and the working file a copy. Hence `symbol`
  put the copy above the canon, and the name channel could not take the
  file: the word occurred in four names. The rule (`canon.canon_order`) is
  now: `canon:` pattern from config → not a run artifact → more files under
  the parent (113 in `Source.15/`, 11 in `Sources/`) → shorter path →
  lexicographically. A tie is still not resolved by directory traversal
  order.
- **Exact dictionary identifiers did not reach search.** The entry
  "firmware → `firmware`, `fw`, ids: [`VER_label`]" existed, but the
  identifier fell into the common word list and was filtered by the
  dictionary of name WORDS: `ver_label` splits into `ver` and `label`, and
  the name was discarded. The query "firmware version" went to
  documentation — exactly the failure of the A/B measurement of 30.11.2026.
  Now `ids` are separated from words and checked as an **exact symbol name**
  in the name channel, with the canon above the copy.
- **File kind moved into a single module** (`src/ragraf/pathclass.py`): both
  canon selection and search weight use it. The `decompiled` directory was
  added to the artifacts; code inside an artifact is still not penalized in
  search — the answer to "how does 1.62 differ from 1.93" lies exactly
  there.

### Added

- **Second measurement set** — `tools/bench_ab_queries.py`: five queries on
  which the index failed on 30.11.2026, and the properties by which those
  failures were described (canon in output, copy share, `VER_label`,
  invented links).

### Changed

- **Result on ten questions:** `search` 9/10 → **10/10**, recall@1 4 → 5,
  @3 5 → 6, @5 9 → **10**, @10 9 → **10**, mean rank 2.67 → **2.50**; not a
  single question got worse.
- **On five A/B queries:** `search "версия прошивки"` gives `VER_label` at
  rank 1 instead of documentation; the other four properties are confirmed
  (canon first, invented links 0).

## [0.19.0] — 2026-12-09

### Added

- **Name channel in search.** RRF fusion ran between lexicon, vector and
  terms, and symbol names did not take part in it — that is why two of ten
  questions missed only in `search`, although `symbol` returned the same
  file first. Now query words and their translation are matched against
  names in the graph (`_name_channel`), nodes become ordinary hits
  (`hits_for_nodes`) and enter the same fusion as a fourth list. Evidence is
  strong only when the word is in the file name and such a file is unique:
  `limit` → `ComLimitPolicy.cs`, `licence` → `LicencePolicy.cs`. In the
  response, the `name_channel` section names the words, nodes and refusal
  reasons (`report` is among ten names — not evidence).
- **File kind weight.** A run log, a dump and a note in the artifact
  directory no longer displace code: `lexvec.path_class_penalty` gives a
  factor (log 0.35; Markdown/JSON/TXT/XML in the run directory 0.45;
  JSON/TXT outside a run 0.7) and names the reason in `why`. Code inside
  `_work` is not penalized: the unpacked sources of old versions lie there,
  and the answer to "how does 1.62 differ from 1.93" is exactly there.
- **Recall@k and neighbourhood in the benchmark.** `tools/bench_csharp_queries.py`
  computes `recall_at` (1/3/5/10), mean rank and two non-code counters: in
  top-10 and above the right answer. A single "top-10 hits" figure hid both
  the misses and the rank regression.
- **Rebuild on code edits, not on all files.** The full rebuild threshold is
  counted by edits that can change the graph (`pending_changes`,
  `count_code_changes`); editing documents no longer triggers CPG. If the
  drift journal is empty or unreadable, the number is considered unknown and
  the previous rule applies — full rebuild.
- **Update without a false alarm.** MCP client artifacts (`.gigatool/**`,
  `.opencode/**`, `opencode.json(c)`) are excluded from the corpus, MEDIA
  API tokens (`.media-api/**`) — from the index as a secret.

### Changed

- **Vector query translation by dictionary.** Text with glossary words goes
  to the model: on ten CONBAT questions this is 7/10 → 8/10 hits. Learned
  pairs do not go into the text — they pull extra terms (mean rank 4.1
  against 3.2). The response carries the `vector_query_expanded` flag.
- **Stage result on ten CONBAT questions:** recall@1 2 → 4, recall@3 4 → 5,
  recall@5 6 → 9, recall@10 8 → 9, mean rank 3.62 → 2.67; non-code slots
  above the right answer 14 → 10.
- **The set runner parses the third result form** ("N checks passed, M
  failed"). Before that, the C# semantics set with all properties passed
  fell into "failure: named no checks".

### Fixed

- An insertion in `facade.py` and `watch.py` shifted document addresses: 34
  `файл:строка` links in eight documents were updated by a code-derived cue,
  not by eye; shortened links of the form `:3231` were checked manually (the
  repair rule confuses them, this is recorded in the traps).
- `tests/test_inheritance.py` expected a database name without the service
  prefix: the target of an `extends` edge in C# carries `cs:t:` (semantic
  layer 0.17.0), and the property failed on correct code.

## [0.18.0] — 2026-12-09

### Added

- **Terms: glossary and learned pairs.** A Russian phrasing can now find an
  English identifier through three layers: the common core of technical
  lexicon, language sections (C#, PHP, JS/TS, CSS, HTML, Perl, Python, SQL)
  and pairs learned from doc comments of the corpus itself (`termlearn.py`,
  table `term_map`). Expansion is filtered by the corpus identifier
  dictionary: a word absent from the code is not added.
- **Reindexing progress.** `status`, `locks` and `index_status` show the
  stage, files "done/total", percent and remaining estimate: `идёт: ast
  1677/1698 файлов 98.8% осталось ~1 с`. A run closes progress on refusal
  too — with a reason.

### Changed

- **Term channel weight chosen by measurement, not by eye.** With vectors it
  equals zero (the vector already carries the translation, the dictionary
  next to it only blurs an exact match: mean rank 3.4 against 4.9 at weight
  0.8); without vectors — 0.8 (mean rank 5.3 → 3.3). The decision is applied
  automatically and named in the response.

### Documentation

- `docs/03_implementation/TERMS-AND-GLOSSARY.md` — three dictionary layers,
  stemming, precision limiter, how to extend.
- `docs/03_implementation/INDEX-PROGRESS.md` — progress contract.
- The report gained sections on terms and progress and a **negative result**:
  structural connectivity of output (edges between hits) reranked nothing on
  this corpus (7/10 before and after) — the signal was not implemented.

## [0.17.0] — 2026-12-09

### Added

- **C# semantic layer** (`extract/csharp_sem.py`): a table of types and
  members, resolution of the call RECEIVER by type (`this.M()`,
  `local.M()`, `field.M()`, `Type.M()`, `new T().M()`), inheritance and
  interface implementation, overrides, object creation, field access with
  access kind (`read`/`write`), control-flow summary (`cf` — counters, not a
  flowchart) and doc description of the entity. Measured on the CONBAT
  corpus: proven `calls` 7 832 → 50 485, heuristic `calls_heuristic`
  51 621 → 7 057.
- **Cross-file binding by full name** (`indexer._resolve_csharp_members`):
  the target is looked up by `Пространство.Тип.Член`; priority — declaration
  in the same file, then a single candidate, then a single NON-copy. With
  equally valid candidates the target is not chosen at all — a stub instead
  of an invented link.
- **`entity_card` operation** (community, `graph` capability): in one call —
  what the entity is, who is above it (owner, bases, overrides), who is
  below it (members, inheritors), who uses it (calls, object creation, field
  reads and writes) — with `provenance` and `confidence` on each link.
  Surface: 103 operations, 109 MCP tools.
- **Chunk semantic key** (`semkey.py`): the vector encodes kind, name, name
  WORDS, file name words and description, not the function body; lexical
  search still reads the full text.
- **Doc comment in the chunk**: the description above the declaration enters
  the chunk header, `props["doc"]` and `text_chunk` of kind `docblock`.

### Fixed

- **JVM process leak in Joern.** Measurement 09.12.2026: 38 live `java.exe`,
  33 GB of memory reservations, commit exhaustion on the machine and
  destruction of the WMI repository. The cause — a child process on Windows
  has no parent lifecycle, and cleanup depended on WMI, which breaks by
  exactly the same exhaustion. Now: a Windows job with `KILL_ON_JOB_CLOSE`
  (`KILL_ON_JOB_CLOSE` kills the JVM on any termination of the parent), the
  tree is read by Toolhelp32 and killed by `TerminateProcess` (without
  `taskkill`, which answers "Out of memory" on this machine),
  `TerminateJobObject` finishes off a broken tree, every run has its own
  `java.io.tmpdir` (JNA and zstd no longer share a directory), `prune` does
  not touch busy libraries, no more than one JVM at a time (`JvmGate`), the
  default heap size is a quarter of the machine's memory (2–8 GB), and
  indexing writes to the report `живых JVM после прогона: N`. Analysis —
  `docs/03_implementation/JVM-LIFECYCLE.md`, check —
  `tests/test_jvm_lifecycle.py` (27 properties, including the live server):
  after a run `java.exe` — 0.

### Changed

- **Search channel fusion**: vector weight 0.6 → 1.0 (the key became
  semantic, and there is no longer a reason to muffle the channel) and a
  document ROLE correction: plan, report, changelog and notes rank below
  code, a document from the output does not disappear. Measured on ten
  CONBAT reference questions: `search` 4 → 7 hits of 10, with the card —
  10 of 10.
- `LangProfile.semantic_types`: for a language with a semantic layer the
  common path no longer builds calls and inheritance — otherwise one edge
  would enter the graph twice.

### Documentation

- `docs/03_implementation/ADDING-LANGUAGES.md` — how to add a language so
  that it yields exact facts, not "the file is visible, there is no
  structure".
- `docs/03_implementation/CSHARP-SEMANTICS.md` — the layer contract.
- `docs/03_implementation/REPORT-CSHARP-SEARCH-UPGRADE.md` — a report with
  three measurement variants (without RAGRAF, current version, new one).

## [0.16.0] — 2026-12-09

### Added

- **Skills over MCP (SEP-2640).** The server declares the
  `io.modelcontextprotocol/skills` extension and serves `skills/list`,
  `skills/get`, `skill://` resources and `resources/directory/read`. Each
  record carries verbatim frontmatter and ALL files of the skill with
  `sha256` and size; limits of 512 files / 16 MiB are checked before reading.
  Reading a file does not pass itself off as skill activation. Capability
  `skills-mcp` (community): `skill_sources`, `skill_entry`.
- **Skill exchange between harnesses** (`skill-exchange`, pro): a bundle with
  skills, agent profile, instructions and a hash manifest; import into the
  target client as a plan (it picks the agent form from the build's
  `config-schema.json` — V1 `agent` or V2 `agents`), with backup,
  idempotency and rollback by `operation_id`; integrity check
  (`skill_verify`), including the content fingerprint.
- **HTTP skill catalog** next to the bundle: opencode form (`index.json`,
  `version` as a content label) and `agent-skills` 0.2.0 discovery
  (`/.well-known/agent-skills/index.json`). A client with `skills.urls`
  updates skills without re-importing.
- **Ed25519 bundle signature** (`skill-attestation`, enterprise): the
  signature lies in the manifest and is checked by `skill_verify`; without a
  key — refusal, not "looks like signed".
- Five check sets in the `core` group: `test_skill_pack`, `test_skill_mcp`,
  `test_skill_exchange`, `test_skill_http`, `test_skill_sign` (172
  properties, all hermetic).

### Changed

- Surface: 102 facade operations, 108 MCP tools, 28 capabilities (18 in
  Pro). Convention checker — 56 checks.
- `integrations/index.json` gained a `skills` block on each product: skill
  roots, configuration form, whether a restart is needed. This is the only
  place where sources are declared — a second list is not created in code.

### Fixed (found during implementation)

- `--project` on `query` matched by `dest` with the global `--project
  <config>` and nulled the corpus selection: renamed to `--project-dir`.
- A relative bundle path got into `skills.paths`; `~` in the configuration
  path was glued to the corpus root; the `skip` policy was applied to the
  configuration merge (skills registered, key not written).


## [0.15.1] — 2026-12-08

### Fixed

- **A closed module no longer rides into the Community build.** Without an
  exclusion in the common manifest, `src/ragraf/communities.py` and its
  check got into the published tree, although declared closed in
  Enterprise — that is, the edition boundary existed only on paper. The
  delivery verifier caught it on its own build. Along the way, the
  `community-hierarchy` capability is named in the edition chain inventory
  and in the license — without that, checks refused: the capability exists,
  but it is not in the documents.
- **Surface numbers in documents brought in line with the code**: 96 facade
  operations and 102 MCP tools — in the article, integration guides, the
  passport and alt texts of social previews of six READMEs. The old 95 and
  101 remained from the previous release.
- **The operations contract confirmed in full**: the new `communities` and
  `ragraf_communities` were accepted by a human (`contract_pin_approve`),
  otherwise the release stopped at contract divergence.

## [0.15.0] — 2026-12-07

### Added

- **Community hierarchy: corpus subsystems and a per-community report.**
  Operation `communities` (tool `ragraf_communities`, capability
  `community-hierarchy`, enterprise edition, importance 10/10). Two modes:
  `paths` — group = directory, level = number of trimmed path segments
  (works on any corpus); `graph` — clusters by file links by deterministic
  label propagation (not random Leiden) with refusal when proven cross-file
  edges are below the threshold. A community has: files, internal and
  external edges with a `proven`/`derived` split, coupling, central file,
  findings and a deterministic summary; `llm=true` adds a model report, and
  an unfit answer is rejected with a reason. Check — 24 properties.
- **Evaluation run of the question set against the index.** Operation
  `bench_run` (tool `ragraf_bench_run`, capability `bench-harness`,
  enterprise, importance 10/10): a closed set schema, four judges without a
  model (symbol definition, call path, capability arrangement, context
  sufficiency), `unknown` is not included in the denominator, a drifted
  reference is visible as `truth=drift`. GraphRAG-Bench adapter —
  `tools/bench/run_ragraf.py` (prepare/run/report steps).

### Measured

- **Cross-file calls in the index are almost unresolved**: 6 proven edges of
  kind `calls` per 1062 files. The cause is in the code: the resolver parses
  only string stubs `@ext:method:%`, and languages where a call yields an
  `external` node are not parsed at all (83 305 such edges, 68 189 names
  ambiguous). Therefore call clustering on this corpus refuses with a
  reason, and the hierarchy is built by layout; repairing the resolver is
  separate work.

## [0.14.2] — 2026-12-01

### Fixed

- **Status no longer declares the vector unavailable with live vectors.**
  `op_index_status` read key `vectors`, which `lexvec.counts()` never
  returns (there it is `vec_chunk`). The answer said "vector: UNAVAILABLE"
  with 22 406 live vectors in its own corpus and 31 154 in CONBAT `rev-0013`,
  while the quality check on the same state printed `ok` with the same
  number — the report disagreed with itself. Check —
  `tests/test_vector_layer.py` (14 properties, three canaries).
- **Vector search does not return empty if the nearest neighbours are
  foreign.** `search_vector` took `limit*3` neighbours from `vec0`, where
  vectors of ALL revisions lie: measurement 30.11.2026 on CONBAT `rev-0014`
  — of 15 neighbours 0 belonged to the revision, of 100 — 14. Now the sample
  expands in steps up to `VECTOR_NEIGHBOUR_CAP = 4096`; the output is checked
  by a canary of 60 dead vectors at exactly the query point.

### Added

- **Bundle of improvements from the A/B measurement (W1–W9).** Reading no
  longer rebuilds the index (`index.read_reindex: false`, staleness arrives
  as the `stale` field with a reason; `tests/test_read_no_reindex.py` — 14
  properties); `_ab` and copies of working directories are declared as
  exclusions, and `ensure` names the share of copy paths (21 properties);
  module `canon.py` distinguishes copy and canon and returns this in the hit
  (`copy_of`, `copy_kind`, `rank_penalty`) — 17; `synonyms.yaml` adds words
  to the query and prints the matched concepts — 10; `callers`/`callees`
  carry `proven`/`cpg`/`proven_reason`, without CPG `proven` is always false
  — 20; `query grep --grep <regex>` gives an exhaustive scan, not a top — 11;
  `RAGRAF_MEASURE=<jsonl>` records the measurement of each operation — 18.
  Section summary — internal project passport, §19; run 01.12.2026: 111
  properties, 0 failures.
- **Answer cost measurement — three numbers instead of a phrase.**
  `tools/measure_token_economy.py` counts tokens (`tiktoken`, `o200k_base`)
  of the output of four channels (`rg`, vector chunk, hybrid `search`,
  `symbol`) on a fixed question set (`tools/data/token_economy_conbat.json`)
  and next to it prints the hit of the expected path. Conditions, numbers
  and boundaries — `docs/03_implementation/TOKEN-ECONOMY.md`. Measurement on
  CONBAT `rev-0014`: `rg` 18 995 tokens per question (7 of 7), vector chunk
  275 (0 of 7), hybrid `search` 878 (4 of 7), `symbol` 1 458 (7 of 7); with
  the "code only" filter — 118 (2 of 7), 237 (1 of 7). The tool refuses if a
  channel returned empty output: zero cost without an answer is a failed
  measurement, not a saving.

## [0.14.1] — 2026-11-30

### Added

- **License-level rule: the importance of a change is decided by the edition.** Owner's
  instruction of 30.11.2026: new changes are made only for Pro and Enterprise; in Pro
  those with importance up to 7/10 inclusive work, in Enterprise — all. The threshold is
  declared as DATA (`importance_policy.pro_max` in `src/ragraf/edition_baseline.json`),
  not as a condition in code; a feature may carry an `importance` field (1..10).
  `baseline_problems` refuses to load if a feature more important than the threshold is
  declared in `pro`, and the refusal on Pro names importance as the reason
  (`importance_note`). Check — `tests/test_editions.py`: 132 properties, three bait cases
  (9/10 in pro, 11, importance without a declared threshold).
- **Ideas queue autopilot and git-bot check.** `tools/release/check_ci_health.py`
  reads the REPOSITORY STATE, not a log: CI runs for the commit, Dependabot, CodeQL,
  secret scanning; codes 0/1/2, "a run is still in progress" is not treated as success,
  something unavailable on the plan is marked `[N/A]` and is not passed off as verified.
  The daily-cycle procedure — `docs/03_implementation/IDEAS-AUTOPILOT.md`.

### Changed

- In the private repository Dependabot alerts and automated security fixes were enabled
  (30.11.2026); 0 open alerts. CodeQL and secret scanning are unavailable on the private
  plan — this is stated, not passed off as "clean".

## [0.14.0] — 2026-11-29

### Added

- **Feature `invariant-pin` (Pro): invariants as first-class facts.** A constraint is
  now recorded with a key, a statement, a machine probe and a provenance address
  `path:line` that must exist in the corpus. The set is append-only — updating and deleting a row fail
  on a database trigger, and a second pin on the same key is rejected.
  Release is in two parts: `invariant_release` (the constraint has been removed from the system;
  reason and place are named), then `invariant_unpin`; the second without the first is rejected, as is
  the second with a LIVE constraint (`constraint_present`), and with an unproven absence
  (`unverifiable_constraint`). `retire` is a separate fact "this was not an invariant":
  the record stays in the journal. The `invariant_verify` check reads the ENTIRE set against the current
  state (symbol, link to a direction check, checksum, declared script, honest `manual`);
  it has no list of changed files; verdicts `hold` / `partial` / `broken` / `empty`; two runs on
  unchanged state produce the same `digest`. The `invariant_mutation` mutation declares the scope as patterns, takes a copy in `.ragraf/mutations/`
  and on violation restores the WHOLE scope instead of fixing the place; files outside the scope are named
  (`outside_scope`), the status becomes `partial_rollback`. Six facade operations, six
  MCP tools, check `tests/test_invariants.py` (61 properties); document —
  `docs/03_implementation/INVARIANTS.md`.

### Fixed

- **The facade read the previous storage file after reindexing.** Reindexing replaces
  `graph.sqlite`, and a connection opened before it kept reading the old file: the probe
  saw `rev-0001` while `rev-0004` was active, declared the live link broken, and a healthy
  mutation was rolled back. Now storage is reopened after rebuilding.
- **`rev_info` did not verify the revision passport on the first read after cache reset.** The
  cold-cache branch returned the `rev.json` pointer without checking it against the sealed revision, and the
  next call — also the previous `_rev_guard`; this is the same class as the measurement of 31.10.2026
  (a pointer to a revision deleted by rotation), but a different branch. The check is applied there too.
- **Stub nodes satisfied the "symbol exists" invariant.** The index creates a node without
  a file and line for a target that is not in the corpus; after the symbol was deleted the stub
  remained, and the check said `hold`. Nodes without `path` are dropped: a fact without
  `path:line` is not a fact here.

## [0.13.20] — 2026-11-24

### Fixed

- **A publication without an archive no longer goes out.** Measured on 0.13.19: `--publish` without
  `--archive` made commit `83b6e75`, set and pushed tag `v0.13.19`, and only after that
  it turned out there was nothing to upload — the release upload was skipped silently. Now the archive
  is checked as the FIRST publishing step: no archive or no file at the specified path — environment
  refusal (code 2), and neither the commit nor the tag is touched; `--check` mode does not require an archive because it changes nothing. Check — `tests/test_publish_archive.py`
  (8 properties) in the core suite.
- **The "What's New" block on /editions stopped being hand-written.** It named 0.13.11 while the header
  said v0.13.19, and no gate saw it: the version stood as a literal in the code (`0.3.1` — the default
  value) and in seven translations. Now the version, tag, release URL and item count are taken
  from the snapshot `content/release-notes.php`, which `tools/sync-release-notes.py` builds from
  the top section of `community/CHANGELOG.md` and `__version__`; the page substitutes the version
  via `%s`, so it can no longer be typed in a translation. A mismatch is caught by
  `tools/check-release-notes.php` (three negative runs: version substitution, a missing item,
  a version literal in a translation).
- **The 0.13.19 delivery report was reconciled with the live tree by numbers and bytes.** The numbers matched:
  the README triple (1 022 files / 7 596 nodes / 107 099 edges), the surface (87 operations,
  94 tools, 26 subcommands, 29 + 41 languages, 87 formats, 22 features) and the verdict
  in `RELEASE-REPORT.md`. Byte-wise: of 963 files in the archive, 940 matched the live tree, 5
  differed and each has a reason (a raised version in three places, the runner's suite list
  and the archive guard in publishing — changes of this release), 18 exist only in the archive: this is
  the delivery wrapper that the build puts in the root from `community/`. Differences without a reason —
  zero.

## [0.13.19] — 2026-11-24

### Added

- **`tools/fix_line_refs.py` — repairing `file:line` addresses by rule.** Measured in block 25:
  core edits shifted 28 addresses, and automatic recalculation "by a similar paragraph" ruined
  documents (104 "fixes", restored by hand): a paragraph has several links to one file, and the marker of one statement was applied to its neighbours. The tool's rule: one pair —
  one link; when distances to DIFFERENT addresses are equal — refusal; a range is checked by containment
  (it covers the marker — nothing to fix, it does not cover — refusal); the token from the report
  must occur unambiguously within ±60 lines. There is `--dry-run` (default),
  `--apply` and idempotency: a second run on an unchanged tree changes not a single byte.
- **53rd checker check** `Test-RefsAreFixedByRule` plus `tools/check_fix_refs_rule.py`:
  eight bait cases — choosing the nearest link, refusal at equal distances of different addresses,
  two entries for one address (not a refusal), a range with the marker inside and outside, the token twice.

### Fixed

- **Repeating a publication after a failure at the release upload was impossible.** Measured on this
  release: `publish_release.py --publish` reached the commit and tag (`83b6e75`, `v0.13.19`) and
  failed at the upload; the repeat refused twice with "the table head diverged from the build", although the state
  is described as resumable. The reason: `tools/release/check_sources_lag.py --mode build` required
  the table to name the CURRENT clone head, while the head had already moved to the release commit.
  Now a one-commit divergence is accepted only when the build matches the working tree of the head
  byte for byte (nothing to commit — it is the same build); a foreign commit, a one-byte difference,
  a missing head file and a distance of two commits remain a refusal.
  Check — `tests/test_publish_resume.py` (8 properties) in the core suite.

### Measured

- **Address pairs: 332 declared, "declared but not checked" — zero.** Of these, 329 links equal
  the marker line, for 2 the marker lies within the specified range; 97 links are declared with a reason and
  1 is illustrative — these are not pairs.
- **A stale item about coverage gaps was removed** ("there is no runner"): the runner
  `tools/check_all.py` appeared in block 20, and the `selftest` address (`cli.py:906`) did not exist —
  the function is declared at 2282.

## [0.13.18] — 2026-11-23

### Fixed

- **The `index.budget_seconds` run limit is now applied.** The setting was declared and
  read, but the `index`/`reindex` paths did not pass it to the indexer: with `None` there is no limit
  at all. Measurement on a copy of the corpus (3 129 files, 60 s limit): the run took **435 s**.
- **Budget checkpoints now stand in the loops where time is spent.** The group counter grew only for
  allowed groups, while the bulk of the time went into the `@ext:<fqn>` link-binding loop, where
  each edge does an `fqn LIKE '%<target>'` lookup. Stages before refusal: `scan` 3.6 s, `ast`
  27.8 s, `load` 9.6 s, the rest ~390 s — there. After the fix the run stops in **63.7 s** with
  a 60 s limit.
- **Switching database structure collection on is visible in the configuration fingerprint.** Measurement: `config_hash`
  was the same for `db.enabled: false` and `true` (34329a07e1dda0dd), so enabling collection did not
  make the revision incomparable, and the live layer would never have been built.
- **Index on `node(rev_id, name)`.** Name resolution looked for candidates by scanning all nodes of the
  revision (`EXPLAIN`: `SEARCH node USING INDEX idx_node_kind`); now —
  `idx_node_name (rev_id=? AND name=?)`.
- **The test suite has no right to hide its failure.** `tests/test_client_report.py` ended with
  `finally { …; raise SystemExit }`, and exiting from `finally` suppresses the exception: the
  suite printed "failed 0" and exited with code 0 without reaching the end. A new 52nd checker check
  (`tools/check_test_finally.py`) finds this class by AST parsing, with bait cases.

### Added

- **`partial` names files and time**: "the run was interrupted after N s, files M got into the unsealed
  revision" — the file count is taken from the graph, because the revision record is not
  filled until sealing.
- **Live database layer for the project's own corpus**: 382 tables, 2 970 columns, 1 007 indexes,
  211 relations; `tests/test_text_from_index.py` — 150 properties on the real schema.
- `tests/test_budget_ceiling.py`: the limit is queried inside `@ext` links and the refusal
  really interrupts the pass.
- `docs/02_architecture/INSTALL.md` §8.5.1: budget measurements and the cost of batch insertion
  (65 600 edges — +0.03 s with batches of 5 000).

## [0.13.17] — 2026-11-23

### Fixed

- **Cleanup now also removes records of interrupted revisions.** Measurement on the live corpus: `compact --apply`
  deleted 7 130 982 rows and freed 7.86 GB, but 86 records in the `rev` table (state
  `building`) remained — and the plan again and again promised to delete "data of 86 interrupted runs"
  that was no longer there. Now records of unsealed revisions are deleted in a separate step with the
  same guard: the active (sealed) revision cannot get into the list.

### Measured on the live corpus

| Storage | Before | After | Freed |
|---|---|---|---|
| `graph` | 3 567.7 MB | 149.2 MB | 3 418.4 MB |
| `lexvec` | 1 329.5 MB | 542.3 MB | 787.2 MB |
| CPG artifacts | 3 786.7 MB | 105.2 MB | 3 681.4 MB |

7.9 GB in total. The active revision lost not a single row during cleanup: the numbers before and after matched
(1 017 files, 7 553 nodes, 106 552 edges). The cause of the garbage is revisions left in state
`building` after interrupted runs: nothing deleted their data, see trap 64.

## [0.13.16] — 2026-11-23

### Fixed

- **`partial` named the wrong stage.** On a corpus of 4 693 files with a 60 s budget the run
  took 319.6 s and reported "budget exhausted at the schema stage", although schema had not even started:
  the budget check stood only at stage boundaries, while heavy passes (name resolution,
  inheritance, JS/TS imports) ran between them without a single check. Now the check stands
  inside the imports pass (every 100 files) and after every heavy pass, so the report names the actual stage
  and the number of processed edges (`resolve_names`, 67 743).
- **A budget exception in the resolution pass no longer surfaces as a traceback.** The handler
  was only at the `ast` stage; now the same path yields `partial` with a reason and an unsealed
  revision.

### Added

- **The response after `partial` names the amount of data from the interrupted run**: the index directory,
  how much working index is in it and how much the interrupted run left. Measurement: an interruption
  left 204.9 MB without a revision, and the response was silent about it.
- **Garbage from an interrupted run is now cleaned up.** Measurement: rows of an interrupted revision
  survive a successful run (3 604 rows, index 1.5 → 3.1 MB), because there was nothing to delete them:
  rotation looks only at `state='ready'`, and `compact` counted as orphans only revisions without a record in `rev`. `storage.plan` now names the last
  **sealed** revision as active and counts unsealed ones as subject to deletion; check —
  `tests/test_partial_cleanup.py`.
- `INSTALL.md`, section 8.5: three measurements of indexing cost (500 and 2 000 `.py`;
  345 and 4 693 mixed files) and the conclusion that yields the limit of 2 000.

### Named, but not done

- The budget remains **stage-based**, not a hard limit: the name resolution pass itself is
  one SQL select and a bulk insert, during which time is not checked (measurement:
  319.6 s with a 60 s budget). A hard limit requires batch processing; this is recorded
  in the document as debt, not presented as done.

## [0.13.15] — 2026-11-23

### Changed

- **The build stamp moved INSIDE the tree** — `BUILD-STAMP.json`, which also goes into the archive.
  Previously `<catalog>.stamp.json` lay alongside and was not included in the archive, so it was substituted together
  with the tree. Publishing now verifies: the stamp describes exactly this tree (hash of each
  file), the table head in the stamp equals the head in this tree's `RELEASE-SOURCES.md`,
  the version in the stamp equals the published one, and the archive contains the same stamp.
- **A network failure during publishing no longer leaves the release half-done.** `git push`
  of the tag and the release upload are retried (5/15/45 s, three attempts); a refusal that
  a retry does not cure (`denied`, `protected branch`, `non-fast-forward`) is named immediately.
  `RAGRAF_PUBLISH_FAULT=1` fails the first attempt — that is how resumability is tested.
- **License expiry warns in advance.** The expiry was checked before (`state="expired"`,
  paid features are disabled), but one learned about it on the day of expiration. Now 30 days
  (`EXPIRY_WARN_DAYS`) before, the license is valid and the response carries "expires in N days".
- **The publishing gate was extended from three corruptions to five**: a file changed with the old stamp; a file
  changed and the stamp recomputed; only the stamp substituted; someone else's table head written
  into the stamp; a file deleted from the archive.

### Verified

- `tests/test_offline_attest.py`: 97 checks (was 92) — added "with an expired license
  a paid operation refuses", "the base one works", "a month before expiry there is a warning,
  200 days before there is none".
- Publishing gate: five corruptions out of five.

## [0.13.14] — 2026-11-23

### Added

- **Publishing in one pass** — `publish_release.py --release`: source table recalculation,
  build, archive, tag and release with no manual actions between steps. The tree receives a
  build stamp (`<catalog>.stamp.json`), and publishing refuses if the tree changed
  after verification; the archive is verified against `checksums.sha256` inside the tree, and
  `<archive>.sha256` is computed from the finished archive. A repeated run after a failure at any
  step reaches "exactly one": the release is re-uploaded, an empty commit is not a refusal.
- **A three-corruption gate** — `tools/release/gate_publish.py`: tree substitution after verification,
  a file removed from the archive, a substituted table head. Each must get a refusal;
  there is a control step, otherwise the gate would be measuring the wrong guard.
- **51st checker check** — `Test-ReleaseAndStateProperties`: atomic JSON writing,
  publishing only a verified tree, refusal on a foreign index in the project
  (`tools/check_release_and_state.py`).
- **The Python floor is declared once** — `$script:MinPython = [version]'3.13'` and
  `MIN_PYTHON="3.13"` instead of a regex and a `case` pattern; agreement among `pyproject.toml`,
  the two installers and the document is checked by `tools/check_python_floor.py`.

### Changed

- **The first-run limit is now measured: 2 000 files instead of 20 000.** Measurement
  23.11.2026: 500 files — 48 s, 2 000 — 501 s, i.e. the dependence ≈ n^1.7, and
  20 000 files is about ten hours. The limit = a ten-minute budget; the refusal names
  both the file count and the reason.
- `INSTALL.md`: section "Why exactly the Python 3.13 floor is needed and what to do on
  Debian 12" — two barriers (the installer and `pip` by `requires-python`) and both paths.

### Verified

- Installer self-test 10 of 10; conventions checker — 51 checks, 0 errors,
  0 warnings; publishing gate — three corruptions out of three.

## [0.13.13] — 2026-11-23

### Added

- **Publishing a release in one pass** — `tools/release/publish_release.py`.
  Recalculating the sources table became a publishing step, not a human action:
  `--stage` puts the publication clone's head into the table, recalculates the reconciliation column,
  builds the tree and requires `verify_release` and "the table names the current head";
  `--publish` commits, sets the tag, uploads the release and requires that after the tag
  `check_sources_lag --mode published` says "exactly one". The reason: in 0.13.5
  the table was recalculated in a separate commit and lagged two behind the tag, and the rule
  "this must not be done" lay in a document and did not trigger. The tool does not delete
  from the publication: this is the owner's decision, not a step.

### Changed

- **First run: three safeguards on a live project.** A foreign `.ragraf` in the project's directory
  refuses at the very first check, before indexing, and names the host installation;
  a project over the 20 000 file limit is not indexed by the wizard (an honest refusal pointing to `ensure`),
  rather than waiting silently; a project under git without a `.ragraf/` rule
  gets a warning that the index will appear in `git status`.
- Data checks in the first run go BEFORE the environment check: a foreign index and directory size
  are facts about files, they must not depend on whether dependencies installed.

### Verified

- Installer self-test: 10 corruptions out of 10 (added "a foreign installation's index in the
  project" and "`.gitignore` without the rule").

## [0.13.12] — 2026-11-23

### Fixed

- **The downtime window during an update was not "milliseconds" but the entire build.** The environment
  (`.venv`) was moved out of the live directory at the BEGINNING of building the new tree, so installation
  did not work during the whole copying time: measurement on Debian — 88 refusals out of 95 requests in 9 s.
  Now `.venv` stays in place until the swap and moves from `.bak` by a third rename; paths inside it do not change,
  so re-binding `pip install -e` is no longer needed and does not fall into the window. After the fix: Debian — 5 refusals in a 58 ms band
  (window ≈ 60 ms) out of 22 requests, update 4 108 ms; Windows — 55 requests in 7.3 s,
  not a single refusal.
- **Someone else's state is no longer overwritten.** The installer writes a marker
  `<catalog>/.ragraf/install.json` (`install_path`, `version`, `written_at`). Launching in
  a directory where the marker names another path refuses with code 2, naming the foreign installation.

### Added

- The eighth corruption of the self-test `tools/installer/selftest.ps1`: someone else's state is not
  overwritten (8 of 8).
- In `docs/02_architecture/INSTALL.md` — section "What the installer does not do" and window measurements
  on both platforms.

### Verified

- Self-test corruptions 8 of 8; first run on a live project (a corpus already existed: `actual`,
  `capability=full`, 9 `file:line` addresses, 9 s) and on a project without a corpus (`reindexed`,
  14 s, `capability=degraded` with a reason).

## [0.13.11] — 2026-11-23

Updating is no longer a downtime window; diagnostics became a test.

### Fixed

- **Downtime window during upgrade — 2,678 ms → milliseconds.** The previous
  scheme moved the directory into `.bak` before unpacking; measurement: 5 of 5
  parallel calls to `status` failed. Now the new directory is assembled next to
  it, state moves into it, and the swap is two renames.
- **`config/` of corpora was lost during upgrade:** the registry referred to a
  config that no longer existed (`конфигурация не найдена`). Now configs are
  carried over: new ones win by name, the rest are copied.
- **An editable install showed the old version after the move** (the path to
  `src/` was remembered in the environment): the installer failed its own check.
  Now `pip install -e . --no-deps` runs after the move — without the network.
- **Diagnostics on the Microsoft Store stub** printed a paragraph of text
  instead of a version; now it prints "DOES NOT START" and 70 characters.

### Added

- **Check No. 7 in `tools/installer/selftest.ps1`:** the installation has its
  `.venv` deleted, and diagnostics must name the failure rather than say
  "all is well" (7 of 7).
- **`docs/02_architecture/INSTALL.md`:** the upgrade section was rewritten with
  the new measurements, and "Diagnostics" and "Offline" sections were added
  with measured exit codes.

## [0.13.10] — 2026-11-23

First run without false errors, diagnostics in a single block, honest behaviour
without the network.

### Added

- **`-Diagnose` / `--diagnose`**: OS and shell version, all interpreters found
  with a verdict on `venv`, installation state, free space — one block to paste
  into a support request. Changes nothing on disk and does not read
  secret-bearing paths.
- **`-FirstRun <directory>` / `--first-run <directory>`**: first-run wizard —
  `ensure`, `status` with an honest `capability`, the first `search` result.
  Measurement: three `file:line` references.
- **`tests/test_uninitialized_state.py`** (8 checks, in the `core` group): the
  first run creates state and works, an inaccessible directory refuses with code
  3 and a reason, and the exception text does not leak outward.

### Fixed

- **`check`/`reindex` on a corpus without `.ragraf` put `OperationalError`**
  into the report instead of a reason. Measurement 23.11.2026: the timer on the
  host logged "control.sqlite does not exist". Now the state directory is
  created (a first run is not an error), and refusal remains only where writing
  is impossible.
- **Installing from a live tree copied its state:** `.ragraf`, `.staging`,
  `.work`, `.venv`, `node_modules` ended up in the installed directory, which was
  then declared a "foreign corpus".
- **`$venvCarried` was not declared** before the "already installed" branch: a
  repeated run failed with a StrictMode error.

## [0.13.9] — 2026-11-23

Upgrade with live state, a freshness timer instead of an invented daemon.

### Added

- **Upgrade preserves state.** `-Upgrade` and `--upgrade` move `catalog/`,
  `.ragraf`, licence files and the virtual environment from the backup into the
  new installation: the registry and licence are not lost, and the index is not
  rebuilt from scratch. Measurement: Windows 77 s without pip, Debian — 2 s.
- **The service is a freshness check timer.** `--service` installs
  `ragraf-refresh.service` (`Type=oneshot`, `ragraf -p <config> check`) and
  `ragraf-refresh.timer` (`OnUnitActiveSec`, 15 min by default). Flags
  `--config`, `--service-user`, `--refresh-minutes`. There is no `watch`
  subcommand in the CLI — a unit using it failed.
- **Check No. 6 in `tools/installer/selftest.ps1`:** upgrade on a copy of the
  tree with a simulated live registry — state and licence must stay in place.
- **Symlink property:** after installation the link must point to an existing
  file; on removal, a broken link is deleted with a named reason.
- **`docs/02_architecture/INSTALL.md`:** sections "Upgrade", "Service",
  "Offline" with measured return codes.

### Fixed

- **`203/EXEC` on the service.** `User=nobody` could not execute the venv under
  `/opt`, and the unit pointed to a non-existent config. Now a dedicated user,
  `chown`/`chmod`, a mandatory `--config`, and a refusal instead of writing a
  non-working unit.
- **An interpreter from a home directory is not fit for a service:** the venv
  shebang points into `/home/<someone>`. This is now a refusal with code 3 and
  a hint about `--service-user`.
- **Shipment placeholders broke the move:** empty `catalog/` and `.venv` gave
  "already exists" on Windows, while on Linux `mv` put the state inside the
  directory (`catalog/catalog`).

## [0.13.8] — 2026-11-23

Installer: one command on Windows 10/11 and on Linux, with self-testing against
four deliberate corruptions.

### Added

- **`scripts/ragraf-setup.ps1` + `ragraf-setup.cmd`** — installation on Windows:
  directory selection and validation, `bak-<label>` on version replacement,
  user PATH, three checks (`--version`, `ensure` on a sample project, `check`),
  installation fingerprint. The `.cmd` wrapper is the only file in CRLF.
- **`scripts/ragraf-install.sh`** — installation on Linux: `--system` mode
  (`/opt/ragraf`) and no-sudo mode (`~/.local/share/ragraf`),
  `venv` + `pip install -e ".[secrets]"`, a symlink in PATH, `--service`
  (systemd unit), `--uninstall`/`--purge`.
- **`tools/installer/selftest.ps1`** — self-test: four corruptions (no package,
  version mismatch, no Python 3.13+ with venv, directory inside the project)
  plus a control case.
- **`docs/02_architecture/INSTALL.md`** — requirements, return codes, a table
  of runs on both platforms, and what has not been tested.

### Fixed

- **Removal no longer requires an interpreter.** `--uninstall` refused with
  "Python 3.13 required" on Debian 12, even though removal does not need
  Python: the order of steps was wrong on both platforms.
- **The interpreter is chosen by fitness.** App-bundled Python 3.13 passes the
  version check and has no `venv` — installation failed after unpacking. Now
  candidates are iterated over, and rejected ones are named.
- **Sources-table lag: absence of a clone is not a refusal.** The gate no
  longer fails the build where no publication clone is configured; the verdict
  calls it a warning instead of staying silent.

## [0.13.7] — 2026-11-23

Answer cost and latency measured and named as numbers; the installer plan
written down.

### Added

- **`docs/03_implementation/COST-AND-LATENCY.md`** — measurement 23.11.2026 on
  a corpus of 1,005 files: answers of 1–9 thousand characters and 1–24
  `path:line` references; reads replaced 98.0% (341,446 characters instead of
  16,788,675); full rebuild 514.8 s (≈ 0.5 s per file), the cheap `ensure` path
  0.48 s, `check` 1.66 s; freshness on a corpus of 5,500 files without an index
  — 265 s. What is not proven is named too: `repo_map` 16.4 s (measured, not
  explained), the estimate for the AutoClaw corpus.
- **`docs/00_plan/INSTALLER-PLAN.md`** — installer plan for Windows 10/11 and
  Debian 12: steps, mandatory runs on this machine and on `192.168.31.31`, four
  deliberate corruptions the installer must catch.

### Fixed

- The sources table was recalculated against the head of 0.13.6 (`36fe542`) and
  goes into this release commit — `check_sources_lag.py --mode published`
  confirms the difference is exactly one commit.

## [0.13.6] — 2026-11-23

Two lags that lived on an honest word became checks.

### Added

- **Sources-table lag is counted.** `tools/release/check_sources_lag.py` reads
  the head from `docs/03_implementation/RELEASE-SOURCES.md` of the assembled
  tree and counts commits up to the head of the publication clone. The `build`
  mode requires the table to name the CURRENT head (the release commit will
  become the next one), the `published` mode requires exactly one commit up to
  the tag. The call is built into `gate_release`: without a fresh table the gate
  does not pass.

### Fixed

- **In 0.13.5 the table inside the archive lagged the tag by two commits.** The
  cause: the recalculation was committed separately (`6102b4f`), and it landed
  between the named head and the release. The rule "do not commit separately"
  sat in a document and did not work; now it is a gate refusal with the number
  of commits and their list.

## [0.13.5] — 2026-11-22

A check that stays silent is no longer considered passed — and the count of the
rules themselves became a check.

### Changed

- **A silent suite is no longer considered passed.** `tools/check_all.py` reads
  the total from the line "passed N … failed M"; a suite that exited with code
  0 and named no checks is now marked "SILENT" and fails the run. The summary
  format was brought into line in nine suites (including
  `test_contract_pin.py` — 242 checks), and the summary now shows 656 checks
  that were not visible before.
- **The trap count became a check property.** `tools/check_trap_catalog.py`
  compares the number in the header of the internal traps document, the length
  of its table of contents and the pointer in the project rules; the checker
  calls it as check 50. The defect this grew from: the header said 57, the table
  of contents went up to 60, and the pointer repeated 57.

## [0.13.4] — 2026-11-22

Two test suites were invisible in the runner summary — and one of them counted
its total incorrectly.

### Fixed

- **The total of two suites was not parsed by the runner.**
  `tests/test_preflight.py` printed "checks N, succeeded N−F, failures F",
  `tests/test_provenance.py` — "N passed, M failed". `tools/check_all.py` reads
  "passed N … failed M", so both suites landed in the summary as "0 passed, 0
  failed": one hundred checks (34 + 66) looked passed without ever having been
  counted. The summary format was aligned with the runner; the parsing was
  tested with the same pattern the summary uses.
- **Total arithmetic in `test_preflight.py`.** The `PASS` counter counts
  successes, but the total called it the number of checks and printed
  "succeeded" as `PASS − FAIL`: with two failures the report understated both
  the total and the number of successes. Now "checks" is `PASS + FAIL`.
- **The sources-table check depended on publication state.**
  `tests/test_documented_numbers.py` required the flag in the table to be "no",
  that is, the live tree to differ from the published `main`. Right after a
  release the two coincide, and the check failed on a correct generator ("yes"
  instead of "no" with an unchanged `README.ru.md`). Now the discrepancy is
  created deliberately in a sandbox, and both properties are checked: the flag
  "no" and the untouched "sha256 in public main" column.

## [0.13.3] — 2026-11-22

Two defects that looked like a coincidence when run as a group.

### Fixed

- **The write probe in the state directory had a SHARED name.** `util.dir_blocker`
  wrote `.ragraf-write-probe` and deleted it; two simultaneous `index` runs on
  one corpus interfered: one deleted the probe before the second, and the second
  got `FileNotFoundError` — a working directory was declared unavailable. Hence
  2 failures in `tests/test_parallel_index.py` when run as a group and "green"
  when run alone. Now each process has its own probe name (pid + random tail).
  The test suite gained section 3 (8 simultaneous checks of one directory); a
  negative run confirms that with a shared name the check fails.
- **Version agreement became a shipment check property.** The version is
  repeated in `CITATION.cff`, the top section of `CHANGELOG.md` and — measured
  at 0.13.2 — in two plugin manifests (`plugin/.claude-plugin/plugin.json`,
  `.claude-plugin/marketplace.json`). The first three were compared by the
  check, the manifests only by the integration test, and only with a lucky run
  order. Now a mismatch in any of the five places is a refusal of
  `tools/check_release_manifest.py` naming the places.

### Changed

- In the project passport §13 — the release order (five version places) and a
  description of licence state with a caveat about `RAGRAF_CATALOG_DIR`.

## [0.13.2] — 2026-11-22

Continuing the purchase path: tested on a clean installation from the 0.13.1
archive, and two steps turned out wrong in the documents.

### Fixed — two defects found by running the purchase path

- **Issuance substituted the ordered edition.** The `--edition` flag in
  `tools/offline_license.py` defaulted to `enterprise`, and the issuance branch
  passed it as an override — the request was not read at all. The buyer got
  something other than what they paid for, while the seller gave away a tier —
  with no error at all in the output. Now an empty value means "as in the
  request".
- **A licence needs three files, not one.** Without a trusted `edition.pub` the
  same licence reads as `untrusted` ("authorship not confirmed, paid edition
  does not apply"). This is named in the README (six languages), in
  `docs/03_implementation/LICENSING-AND-BILLING.md`, and in the layer document.

### Documented — install binding is checked at acceptance, not at reading

Measured: a licence issued for a sandbox reads as valid on a live installation
— the fingerprint is compared by the `accept` step, while
`edition.read_license` verifies only the signature and authorship. So the
binding is an accounting record, not copy protection; this is now stated in the
layer document and on the site (`/docs/buying/`), and the boundary is pinned by
checks in `tests/test_offline_attest.py` (92 properties, was 88).

### Changed

- The sources table names the head, its date and its subject as a single fact
  (before: a new hash next to the previous head's caption).
- In the traps document (not part of the shipment) — a rule about shifting
  `file:line` addresses when editing a large file, and about the race
  "editing during a checker run".

## [0.13.1] — 2026-11-22

The purchase release: a licence can now be obtained with the same product that
buys it.

### Fixed — the purchase was impossible through code

- **The installation fingerprint was computed only in a closed module.**
  `license_offline.py` is not shipped in the Community build, and
  `ragraf edition license-offline` refused on edition grounds — so a buyer
  could not even perform the first step (naming their installation) to obtain
  a paid edition. Now the fingerprint is computed by the base layer:
  `ragraf edition --fingerprint` works on any edition. Signing stayed in the
  closed module: the paid part is the signature, not the installation name.
- **The gate decided by operation name, not by mode.** `request` and `accept`
  are the buyer's side, `issue` and `transfer` are the rights holder's. The list
  of buyer modes is declared in data (`buyer_modes` in `edition_baseline.json`);
  a positional call without a mode gets a strict refusal.
- **Issuance accepts a FOREIGN fingerprint only with verification:** `--install`
  on the rights holder's tool, a set of fields and a matching `digest`; a
  substituted or incomplete one is rejected with a reason.

### Changed

- `tools/offline_license.py` is no longer part of the Community build: it is
  the rights holder's entry point and requires the closed module.
- In the README (all six languages) the purchase path is described by code: the
  key confirms payment, the installation names itself with a fingerprint, and
  the licence file is signed by the rights holder. Checks in
  `tests/test_offline_attest.py` — 88.

## [0.13.0] — 2026-11-23

A report of an external review at a customer's project (Windows machine not
tested, Linux, Community, no semantic search model): 14 remarks — 4 major,
6 medium, 4 minor. The customer fixed two remarks themselves and did not send
them to the repository; here they are pinned by checks. Below — what was wrong,
what fixed it, and which check holds it. All measurements were reproduced on
our own sandbox corpus (TypeScript + Astro), not retold from the report.

### Fixed — TypeScript and Astro: wrong analysis answers

- **Arrow functions, constants and type aliases produced no symbols.** The
  TypeScript profile gained `function_values` (`arrow_function`,
  `function_expression`, `generator_function`) and `type_aliases`
  (`type_alias_declaration`): a `const` declaration becomes a function only
  when it has a function value, so `const port = 8080` is not counted as a
  function. Measurement on the sample corpus: 20 functions out of ~134 before,
  all of them now, including the type alias. Check —
  `tests/test_client_report.py`.
- **A call from another file was not linked to its definition.** A new module
  `src/ragraf/imports_js.py` reads import lines, and an indexer post-pass
  replaces the `@ext:<name>` stub with an edge to the real definition:
  `calls`/`derived`, `evidence_kind="import"`, confidence 0.9, plus an
  `imports` file→file edge. The evidence line is carried over from the stub, so
  the answer carries `path:line`, not `path:None`. `tsconfig.paths` aliases are
  named, but not done.
- **`dead_code` condemned live code.** `imports` edges are counted as incoming
  references, and files with unbound calls (`evidence_kind="external_call"`)
  no longer fall under the verdict: they go to `unproven` with call names and a
  reason, `limits`, and `extra["unproven_count"]`. "No link" and "link not
  built" are different facts.
- **`.astro` files were not indexed at all.** A new extractor
  `src/ragraf/extract/astro.py` parses frontmatter and `<script>` with the
  TypeScript profile, masking markup while preserving line breaks, so
  `path:line` points to the real line. The `astro` format was entered in the
  `formats.py` registry, the extension in `config.LANG_BY_EXT`, `.astro` was
  added to the parse language set and to the import resolver.

### Fixed — honesty of answers and state

- **The drift journal recorded any addition and removal as `modify`.** The kind
  is taken from the drift item itself (`d.kind`), not substituted from a
  dictionary.
- **`neighbors` failed when more than one corpus was registered.** A local
  `from . import store` inside the function made the name local for the whole
  function and broke `store.connect` above (`UnboundLocalError`).
- **The database schema query failed with databases disabled.** `db.enabled:
  false` in the corpus config is now asked FIRST, both during collection and
  during reading: six operations (`db_schema`, `db_table`, `db_relations`,
  `db_sample`, `db_drift`, `db_cross`) refuse with a reason, and the indexing
  report names it as text.
- **Status said "vectors available" when there were no vectors.** `index_status`
  separates `vector_library` (the library is present), `vectors_indexed` (how
  many vectors are in the revision) and `vector_available` (library AND
  vectors), plus `vector_note` with a reason.
- **The drift warning was not cleared after the file was restored.** The journal
  is append-only, so a restore is written as a new `restored` entry, while
  `stale_paths` and `drift_summary` read the LAST entry for the path. History is
  preserved: the change entry and the restore entry both remain.
- **The index is always written inside the project.** The location did not
  change: the corpus hash and the `**/.ragraf/**` self-exclusion are counted
  from the project root. Behaviour with an unavailable directory changed:
  instead of `OperationalError: ...control.sqlite does not exist` — code 3 and
  the text "index not created: directory is not writable… index a copy of the
  project". The `util.dir_blocker` check is called both in the CLI and in the
  indexer (`ensure` paths, watcher, panel).
- **A corrupted registry was silently zeroed.** A new `CatalogError`: when
  `entries` is not a dictionary, the registry is not overwritten, a
  `catalog.json.broken-<ts>` copy remains next to it, and `catalog` responds
  with code 2 and a reason.

### Changed — format registry

- **Two formats without a parser were not visible in the panel.** Images
  (`.bmp`, `.gif`, `.jpeg`, `.jpg`, `.png`, `.tif`, `.tiff`, `.webp`) and
  archives (`.zip`) were listed in the language map, but in no format: the check
  "every extension is assigned to a format" failed. The number of formats in
  the registry became **87**.

### Tests

- `tests/test_client_report.py` — 30 properties covering ten remarks on the
  sandbox TypeScript + Astro corpus.
- `tests/test_drift_restore.py` — 8 properties: change, file restore, warning
  clearing, journal preservation.
- Both checks were added to the `core` group of the `tools/check_all.py`
  runner.

## [0.12.0] — 2026-11-22

### Added — fact memory (`memory-facts`, pro tier)

- **Five facade operations**: `fact_store`, `fact_recall`, `fact_replace`,
  `fact_forget`, `fact_history`. A fact is addressed by the triple `namespace`,
  `subject`, `predicate`, so re-recording the same statement does not create
  duplicate rows but adds a version.
- **Lifetime hides rather than deletes**: an expired fact is invisible to
  search but stays in history; there is no `DELETE FROM fact` command anywhere
  in the code. Time arrives as a store parameter rather than being read from
  the clock — otherwise the answer would stop being reproducible.
- **Key uniqueness is a partial index** `(namespace, subject, predicate)
  WHERE is_deleted = 0`: a second live record of the same statement is
  rejected with the current version in the response, rather than silently
  overwritten.
- **The reason for forgetting goes to the notes log**
  (`NotesStore.add(task="fact_forget")`); there is no separate field or
  separate journal: the reason lives where the other run notes live.
- **`src/ragraf/secretscan.py` — one implementation of secret scanning** for
  the whole distribution: it returns the name of the matched pattern and the
  location, but not the value. The module stays in Community because this is
  baseline security.
- Verification — `tests/test_facts.py` (37 properties).

### Added — skill catalog (`skills-catalog`, pro tier)

- **Three operations**: `skill_catalog` (the price of each skill in bytes —
  before reading the body), `skill_load` (paged body: `offset`/`limit`,
  `sha256`, `next_offset=0` at the end), `skill_reference` (a reference file by
  name).
- **The catalog root is `<корпус>/docs/skills`**; escaping the directory is
  blocked by two refusals with a reason: `bad_name` (name does not match the
  pattern) and `path_jail` (path containing directories), so `../SKILL.md` is
  never read under any settings.
- **A 65,536-byte budget in the response**: the agent sees how much has
  already been read and does not learn the size only after it has read.
- On the command line the page is set with `--chars` and `--offset`, not
  `--limit`: `--limit` defaults to 50, and a page of 50 characters would be a
  silent truncation. In the facade the parameter is called `limit` (0 — the
  whole body), and these are deliberately different names with different
  defaults: in the CLI the default means "how much to return", in the facade
  it means "how much is requested in total".
- Verification — `tests/test_skills_catalog.py` (32 properties).

### Fixed — edition boundary: `contract_diff.py`

- The module that compares two signatures (the `contract-pin` capability,
  enterprise edition) lived in the common tree and **shipped into the public
  build**. Now it is declared in `pro_only`, excluded from Community together
  with its test, and `pin.py` stayed in Community: the `observed_hash` column
  in the call log is baseline telemetry, not the paid part.
- The defect is closed by a check, not by a promise:
  `tools/check_pro_features.py --feature contract-pin` and the 49th checker
  check, `Test-ContractPinWiring`.

### Changed — checker

- 48 → **49 checks**: three of them are one mechanism (`Get-ProFeatureWiring`)
  for three paid capabilities. The check is formulated as a property
  (declaration in the baseline, code in the facade, MCP tool, CLI path, file
  in `pro_only` and absence from Community), not as a spelling.

## [0.11.0] — 2026-11-10

### Added — release report inside the distribution (X21)

- **`RELEASE-REPORT.md` is a distribution artifact**: built from the same
  `ops_pins.json` that sits next to it, so it cannot contradict it; version,
  pin states, behaviour, verdict and (with `--previous`) a "what changed"
  section.
- **`gate_release.check_report_artifact`**: the report must match the set byte
  for byte; tampering with the version or the verdict is a block. A report
  present in the build without a declaration in `artifacts` is also a block.
- **`checksums.sha256` covers the artifacts**: the report and `ops_pins.json`
  are part of the sums.
- `build_release.py --previous` — the previous release for the "what changed"
  section; the release state is computed in one place
  (`tools/release/release_report.py`).
- `tests/test_release_gate.py` — 40 → **51 checks**.

### Added — what changed since the release, in machine-readable form (X20)

- **The `changes` block in JSON**: `ops_changed`, `tools_changed`,
  `samples_changed` (names + locations, no values), `history_since` (number of
  changes and authors). The keys are always present — with empty values, not
  missing keys.
- **The summary is at most 15 lines long**, lists are shortened with
  "and N more"; the full list stays in JSON.
- **The release report is built from the same `state`** as the gate verdict:
  `release.py --report <файл>` writes markdown via `gate.summary_markdown`, so
  a divergence in wording is impossible.
- `tests/test_release_gate.py` — 24 → **40 checks**.

### Added — machine-readable release outcome (X19)

- **`--json-out <файл>` and `--json`**: the gate outcome in machine-readable
  form — `schema`, `version`, `states` (ops / tools / behaviour), `verdict`
  (`allowed` / `allowed_with_warnings` / `stopped`), `verdict_text`,
  `exit_code`, `blocks`, `warnings`, `actions`. Deterministic: no time and no
  machine paths.
- **One source for three representations**: `verdict_of` computes the verdict
  once, and `render_summary`, `summary_markdown` and `summary_json` only show
  it.
- **The exit code comes from the verdict**: 0 — allowed, 1 — stopped, 2 —
  invocation error; a mismatch between verdict and code is caught by the suite.
- New suite `tests/test_release_gate.py` (24 checks, core group) — without
  running the full gate: verdict ↔ code, schema, determinism, agreement of
  markdown and JSON, file and stdout at once.

### Added — release outcome in one line (X18)

- **The gate prints the outcome ALWAYS** and ends with one verdict:
  `разрешена` / `разрешена с предупреждениями: …` / `остановлена: <причина>`
  plus an action line. Previously the decision was assembled by the reader
  from five lines.
- **Three states side by side**: operation descriptions, tool descriptions,
  behaviour.
- **"Behaviour not verified" is a separate verdict**: if all probes are
  degraded or there are none, publication is allowed, but with this caveat
  rather than a green "all good" (`gate.behaviour_state`).
- **`--report <файл>`** writes the same outcome in markdown — without build
  time or machine paths, so two runs produce identical bytes.
- **The release report (`release.py`) knows the probes**:
  matched/changed/not captured, and with `--previous` a comparison with the
  previous release.
- `tests/test_contract_pin.py` — 225 → **242 checks**.

### Added — clean refusal hash, probe selection and change kinds (X17)

- **The refusal hash no longer depends on the machine**: `pin.clean_text`
  replaces the absolute path with its last segment and masks the revision
  number (`rev-*`) and a long hash (`<хеш>`). Two corpora in different
  directories with the same code give the same hash (measured).
- **Probe selection**: `contract_pin_sample` gained `only_changed` and
  `except` (`--only-changed`, `--except`), so accepting one fix does not sign
  off the whole set; an empty selection is a refusal with a reason.
- **Change kinds in the gate report**: "by kind: list length 1, value 1" — by
  the path text, without a single value from the response.
- **Acceptances are visible in the history**:
  `contract_pin_history --contract-kind sample` returns rows of kind `sample`
  (the list of kinds is `pin.HISTORY_KINDS`).
- `tests/test_contract_pin.py` — 208 → **224 checks**.

### Added — probes without an index, paths in the manifest, acceptance from the build (X16)

- **A degraded probe** (`sampled_degraded`): when the condition is not met,
  the call is still made, and the **refusal response** is hashed. "No index"
  is no longer a blank spot: you can see exactly what the operation answers.
  `not_sampled` remains only where the call is impossible (no caller, the call
  raised an exception).
- **Paths in the manifest**: `samples.probes.<операция>.paths` — a short list
  of divergence locations without values; deterministic, two build runs
  produce identical bytes (measured).
- **The gate names the location**: `поведение с выпуска 0.10.0: изменилось у 1
  (catalog: corpora (длина 1 → 2))` — without printing values.
- **`build_release.py --accept-samples --approved-by "<кто>"`**: accept the
  captured probes as the release behaviour; without a name — code 2 and a
  reason. The `sample` history row stores the author, the note and the
  previous hash.
- `tests/test_contract_pin.py` — 192 → **208 checks**.

### Added — probes in the release, conditions and behaviour acceptance (X15)

- **Probes go into `ops_pins.json`** (`samples.probes`, schema 3) — hashes
  and outcome only, no values and no time; the gate with `--previous` prints
  "behaviour since release X: changed at N (names)".
- **The probe list declares the method, arguments and condition**: `catalog`,
  `freshness`, `index_status`, `route` (the only one with arguments), `usage`.
  The method name is taken from the declaration — for `usage` it is
  `usage_summary`, and the former `op_usage` yielded `not_sampled` silently.
- **`needs`** (`config` / `index` / `journal`): not ready — `not_sampled` with
  the named condition, not an empty match.
- **The difference is named by paths** (`corpora[1]`, `totals.changed`,
  `b (появилось)`), not by the word "changed".
- **`mode=accept`** — accept the new behaviour: requires `--approved-by` and
  writes a `pin_history` row of kind `sample` with the previous hash, so
  "changed" cannot be silenced quietly.
- `tests/test_contract_pin.py` — 173 → **192 checks**.

### Added — behaviour probe (X14)

- **The `contract_pin_sample` operation** (CLI `query contract_pin_sample`,
  tool `ragraf_contract_pin_sample`): calls the operation on a fixed set of
  arguments and hashes the response without volatile fields (revision,
  freshness, durations, session numbers). `mode=take` records the probe,
  `mode=compare` checks against the recorded one and names the divergences.
- **The named blind spot is closed**: an edit that does not change the shape
  (name, parameters, response keys) no longer passes silently — the probe
  sees it, while the pin still remains `agreed` (these are different
  questions, and they are named separately).
- **`not_sampled` instead of an empty match**: a call that cannot be made (no
  index) is named with a reason; "not tried" does not count as "matched".
- **The gate prints the probe state**: a behaviour divergence is a warning,
  not a refusal; the gate does not run the probes itself.
- Table `pin_sample` in `control.sqlite`; surface — **79 operations**,
  **86 tools** (fingerprint `5193a7925966`).
- `tests/test_contract_pin.py` — 154 → **173 checks**.

### Added — change history as an operation (X13)

- **The `contract_pin_history` operation** (CLI `query contract_pin_history`,
  tool `ragraf_contract_pin_history`): each description change on its own row
  — name, contract kind, author, timestamp, age, `previous_hash`; filters by
  kind (`op`/`tool`/`all`) and by name, a limit; the latest change has an
  address in the journal (`pin_history#id`). An empty history is named as a
  separate state.
- **History retention** — the last 20 changes per object and all changes from
  the last 180 days; pruning runs on confirmation and names how many rows it
  removed; rows referenced by the event log are not deleted.
- **The "who changed" summary** — a change counter by author and object with
  an explicit note that this is not a quality score.
- **The release gate prints the changes since the previous release** and
  their authors.
- Surface: **78 operations**, **85 tools** (fingerprint `3ea30d784b87`).
- `tests/test_contract_pin.py` — 132 → **154 checks**.

### Added — release in one command and allowed breaking changes (X12)

- **`tools/release/release.py`** — the whole release in order: build → gate →
  pin confirmation → report. A build or gate refusal stops the following
  steps, pins are not touched.
- **Without `--approved-by` there is no release**: the approver's name is not
  taken from the environment or from git; there is no substitution.
- **The pin `note` = version + reason**, so `pin_history` shows which release
  accepted which set.
- **`--allow-breaking` + `--break-reason`** in the gate: a by-name permission
  for a breaking change; without a reason — refusal (code 2), a foreign name
  does not let a breaking change through.
- **The release report** prints the version, both contract states, the pin
  age, the date of the last set change, a summary against the previous
  release and what was allowed.
- `tests/test_contract_pin.py` — 118 → **132 checks**.

### Added — pin history and version compatibility (X11)

- **`pin_history`** — the history of set changes (`op`, `kind`, `hash`,
  `approved_at`, `approved_by`, `note`, `previous_hash`); a row is written
  only when the hash changes, repeated confirmation does not grow the journal.
- **`contract_pin_status`** returns `history`, `changed_at` and
  `changed_age_seconds`: "accepted long ago, changed yesterday" is separated
  from "accepted yesterday, unchanged since".
- **The release gate gained `--previous`** (`gate_release.check_contract_diff`):
  a summary against the previous release and a version decision — breaking is
  allowed only on a major version change, otherwise publication stops with
  the object names and the reason; without `--previous` — a warning, not a
  refusal.
- `tests/test_contract_pin.py` — 106 → **118 checks**.

### Added — MCP tool contract and change summary (X10)

- **The second contract:** the pin now also covers MCP tools — name, the
  entire input schema (nested objects, `enum`, bounds) and safety marks
  (`pin.tool_description`); the schema is parsed from `TOOLS`/`_TOOL_META` by
  AST parsing (`surface.tools_from_file`), not by a regex.
- **The same tables:** `op_pin.kind` and `pin_event.contract` are added by a
  catch-up migration; old journals are read as "everything is operations".
- **Observation on call:** every call of a known tool writes its hash
  (`mcp_server._observe_pin`); an unknown name and an argument error produce a
  `pin_break` of kind `tool`.
- **The `contract_diff` operation** (`src/ragraf/contract_diff.py`) — two
  `ops_pins.json` files → added, disappeared and changed, split into three
  buckets: `breaking` / `additive` / `changed`; plus `ragraf_contract_diff`
  and `--before/--after` in the CLI.
- **`contract_pin_approve`** gained the `kind` parameter (`op`/`tool`/`all`),
  `contract_pin_status` — the state of both sets and the combined
  `pin_state_all`.
- **`ops_pins.json`** became format 2: sections `tools`, `details`,
  `tool_details`, `pin_state_ops`/`pin_state_tools`, `tools_total`.
- **The release gate** checks both contracts: `diverged` on a tool stops
  publication just like on an operation, and on incompleteness the report
  says which side is unconfirmed.
- `tests/test_contract_pin.py` — 87 → **106 checks**.

### Added — per-release pin (X9)

- **Set state** in `contract_pin_status`: `none` / `agreed` / `diverged` /
  `partial` (`pin.state_payload`, `src/ragraf/pin.py:391`); divergence
  overrides incompleteness. The operation response carries `pin_state` and
  `pin_age_seconds`.
- **The release gate** (`tools/release/gate_release.py:311`): `diverged` and
  `partial` stop publication, the refusal names the operations, the pin age
  and a single confirmation command; `none` — a warning and pass.
- **`ops_pins.json` in the distribution** (`tools/release/build_release.py:191`):
  operation → description hash of the packaged code plus the confirmed set.
  Declared as a manifest artifact; after the build it is checked against the
  build CODE (`tools/release/gate_release.py:355`).
- **The `pin_unaccepted` refusal kind** in the closed list
  `util.next_action`: one confirmation command for both an operation refusal
  and the release gate.
- `tests/test_contract_pin.py` — 62 → **87 checks** (states, gate, artifact,
  age inflection, injection onto the state).

### Fixed — operation contract (Enterprise)

- **The description is taken from the running code, not from the corpus**
  (`src/ragraf/pin.py:92`, `src/ragraf/surface.py:134`). Before the fix the
  hash was read only from `<корпус>/src/ragraf/facade.py`: any foreign corpus
  has no such file, so observation wrote an empty string and divergence never
  occurred. Measurement: `RevoAp` and `AMD` — refusal before the fix, 76
  operations and an identical `search` hash after.
- **`pin_break` — only the first unsuccessful call after a divergence**
  (`src/ragraf/pin.py:310`): repeating the same call does not add a record,
  while another operation or another divergence produces its own. The link
  goes first to the divergence of the same operation
  (`src/ragraf/pin.py:285`), and only if there is none of its own — to the
  latest one, with a note in `detail`.

### Added — write point in MCP

- **An unknown tool and an argument error** via MCP reach the contract journal
  (`src/ragraf/mcp_server.py:2427`, `src/ragraf/mcp_server.py:3313`): the
  scenario "the plugin updated, while the client works by the old contract"
  arrives exactly this way, not through the command line. Classification:
  `TypeError` and `KeyError` — `bad_arguments`, other failures do not count
  as a reason.
- `tests/test_contract_pin.py` — 30 → **62 checks** (foreign corpus, the
  "first" rule, the MCP call point, injection onto the description source).

## [0.10.0] — 2026-11-10

Stages X7 and X8: the three remaining items of the nine plan blocks are
closed, the plan is closed (eight blocks closed, one partial — the pin on the
live corpus remains a human confirmation). Surface numbers:
**76 operations**, **83 MCP tools**, **20 capabilities** (Pro 14).

### Added — the `provenance` capability (Pro)

- **The `stale_cascade` operation** (`src/ragraf/provenance.py`): a cascade
  along fact → fact edges from changed inputs, a "what to recompute" report
  with address, distance and reason (`cause_fact_id`, `input_fact_id`),
  `outside_cap` beyond the depth limit. `apply` places marks in `fact_stale`,
  `clear-marks` clears them after recomputation. During indexing the marks are
  placed automatically: an input change is proven by the `sha256` of the
  document version in the previous revision. Verification —
  `tests/test_provenance.py` (66 properties).

### Added — the `quality-loop` capability (Pro)

- **The `quality_trace` operation** (`src/ragraf/quality_traces.py`): a
  confirmed failure is saved in full — the case declaration, the session
  steps, the gate decisions, the index revision, the content fingerprint. A
  repeat names the verdict `still_failing` / `fixed` / `other_rev` /
  `not_reproducible`; "fixed" is claimed only on the same revision. A passing
  case is not written and a repeated failure does not create duplicate
  records. Verification — `tests/test_quality_traces.py` (42 properties).

### Changed — operation contract (Enterprise)

- `pin_break` is written not only for an unknown name, but also for an
  argument error (`bad_arguments`): the single point is command-line parsing.
  The reason is taken from a closed list; outside the list — a refusal.

## [0.9.0] — 2026-11-09

Six stages of the improvement plan: fact provenance, a single surface count,
design anchors, behaviour cases, corpus inspection before indexing, and
operation signature pinning. Surface numbers: **74 operations**,
**81 MCP tools**, **20 capabilities** (Pro 14).

### Added — the `provenance` capability (Pro)

- **The `doc_asof` and `dependents` operations** (`src/ragraf/provenance.py`):
  a fact now has a validity time (`с 12.03.2026`, `до 2026-06-01`,
  `бессрочно`) and a derivation chain — which document the fact came from and
  what it itself affects. An unparsed interval gives a named reason, not
  "approximately".
- The provenance layer lives in the existing corpus store; there is no second
  fact store. Verification — `tests/test_provenance.py` (42 properties).

### Added — design anchors in `contract-drift` (Enterprise)

- **`src/ragraf/anchors.py`**: contracts and the module map are read from
  markers in comments (`START_MODULE_CONTRACT`, `START_CONTRACT`,
  `MODULE_MAP`), the code stays sterile.
- The drift kinds went from 6 to 11: added `anchor_conflict`,
  `markup_malformed`, `map_mismatch`, `declared_edge_missing`,
  `computed_edge_unexpected`. The manifest takes precedence over the anchor; a
  conflict is a finding with two addresses, not a silent choice.
- The `contract_drift` operation gained a `source` field (`manifest` /
  `anchors` / `both`). Verification — `tests/test_contracts_anchors.py`
  (35 properties).

### Added — behaviour cases and paired runs `quality_pair` (Pro)

- **`src/ragraf/quality_cases.py`**: fixed "question → expected finding"
  cases, set evaluation and comparison of two runs; a `cases` block is added
  to the quality report.
- **The `quality_pair` operation** and the `ragraf_quality_pair` tool:
  comparison on the same cases. This is not `quality_diff`, which still
  refuses to give a verdict between revisions — the difference is named in
  the response itself.
- Gate decisions are read, not duplicated. Verification —
  `tests/test_quality_cases.py` (49 properties).

### Added — the `preflight` capability (Pro)

- **The `preflight` operation**: before the index is built, answers what it
  will cost and what will not be covered — generated files, dynamic places,
  migrations; a time estimate with a named error margin. It creates nothing.
- **A single refusal text**: a closed list of nine kinds, each with
  `problem` / `why` / `action` / `action_note` / `possible`. A kind outside
  the list raises an exception: a typo must not produce empty advice.
- Verification — `tests/test_preflight.py` (34 properties).

### Added — the `contract-pin` capability (Enterprise)

- **The `contract_pin_status` and `contract_pin_approve` operations**: the
  canonical hash of an operation description (name, parameters with defaults,
  response keys) is taken from `surface` — there is no second description; the
  pin is placed by a human, there is no auto-confirmation.
- Observation on every call: the `observed_hash` column in the call log (a
  catch-up migration; old records have NULL — "not observed").
- Events: `pin_mismatch` (the description diverged from the pin; both hashes
  and the age) and `pin_break` (a call of a name that is no longer in the
  description — only after a divergence and with a link to it). Verification —
  `tests/test_contract_pin.py` (30 properties).

### Changed — surface numbers are counted in one place

- **`src/ragraf/surface.py` and `tools/surface_gen.py`**: the number of
  operations, tools, subcommands, languages, formats and capabilities is taken
  from the code (AST parsing, not a regex), documents contain
  `<!-- surface:slot -->` markers, Russian numeral forms are chosen by code.
- The surface fingerprint (`digest`) is computed without a revision:
  otherwise the gate would turn red on unchanged code.
- Numbers in documentation that diverge from the code fail
  `tests/test_documented_numbers.py` (76 properties).

### Changed — documentation navigation

- New distribution documents: `docs/03_implementation/DOC-PROVENANCE.md`,
  `CONTRACT-ANCHORS.md`, `QUALITY-CASES.md`, `PREFLIGHT.md`,
  `CONTRACT-PIN.md`, `SURFACE-NUMBERS.md`, and the summary
  `STAGES-X1-X6.md`.
- The table of contents in `docs/index.md` gained the entries "design
  anchors", "behaviour cases", "corpus preparation", "signature pinning",
  "stage summary".

## [0.8.0] — 2026-11-07

### Added — the `contract-drift` capability (Enterprise)

- **Operation `contract_drift`** (`src/ragraf/contracts.py`,
  `Facade.op_contract_drift`): compares an external declarative manifest (modules,
  dependencies, contracts, FQN binding) with the computed graph and returns
  discrepancies with a `file:line` address: `unbound_fqn`, `stale_crosslink`,
  `contract_violation`, `module_without_code`, `code_without_module`,
  `missing_verification`. The code stays clean: the intent lives in the manifest,
  not in marker comments.
- **MCP tool `ragraf_contract_drift`** and the CLI command
  `query contract_drift --manifest`.
- The capability is declared in `edition_baseline.json` (enterprise, shipped) and
  `enterprise/inventory.toml`; the closed module is excluded from the Community build.
- **Benefit measurement** `tools/measure_contract_drift.py`: 40 bindings resolved,
  precision/recall 1.0 on the planted corruptions, 77.8 ms per run.

### Changed — CI is fit for the built tree and private editions

- `ci.yml`: build checks (`build_release --dry-run`, composition, launch, planting)
  run only on the development tree — the built tree does not contain
  `community/`, and the former steps failed with "no source community/…". The
  layout type is determined by a separate step and named in the log.
- `codeql.yml`, `pages.yml`: on a private repository without GitHub Advanced
  Security and with Pages not enabled, the job is skipped explicitly (`if`) instead
  of failing with "Code scanning is not enabled" / "Get Pages site failed".

### Fixed — numbers in documents

- `EDITIONS-PRO.md`: the properties of `test_editions` 114→118, `test_quality_loop` 153→158.
- `EDITIONS.md`: "seven paid capabilities" → "eleven", listing all of them
  (including `exclude-management`, `doc-ocr`, `doc-graph`, `contract-drift`).

## [0.7.0] — 2026-11-06

### Added — locks as an observable resource

- **Command `locks`** (`src/ragraf/cli.py`): the state of all lock files — corpus
  indexing and registry writes. Each lock receives a verdict: `alive` (held by a
  live process), `silent` (the process is alive, but the liveness marker has not
  been updated for longer than the threshold), `dead` (no process), `unknown` (the
  file is unreadable). `--clear` removes only dead and unreadable locks, `--force`
  requires `--reason`: releasing the lock of a running run is an intrusion, not cleanup.
- **`Catalog.lock_report()` and `Catalog.clear_abandoned_locks()`** — the same
  verdict machine-readably, for the panel, checks and scheduling.
- **Periodic check** `tools/check_locks.py` (code 0 — clean, 1 — there is
  `silent`, 2 — the check failed) with its own `--log`; installed in Windows Task
  Scheduler (`Register-ScheduledTask`, once an hour).

### Added — state visibility in the response

- **`freshness_limitation`** (`src/ragraf/watch.py`): if the index belongs to
  another state directory (`RAGRAF_CATALOG_DIR`), freshness is not checked — and
  this is named in a separate field rather than as `stale`. `stale: false` remains
  honest here: "not checked" and "outdated" are different statements.
- **`code_stale`** (`src/ragraf/mcp_server.py`): the build fingerprint is computed
  over all modules of the package, the live process compares it with the disk
  (every 30 s) and on mismatch responds `code_stale: true` with both fingerprints
  and the hint "restart the server". Previously the fingerprint was computed over
  a single file, and the live server did not notice edits in
  `watch.py`, `catalog.py`, `ensure.py`.
- **`registry_note`** in the response envelope: the outcome of recording the run
  in the registry is visible to the agent, not only in the log.

### Fixed — revision loss and lock loss

- **Lock acquisition was two steps** (`exists` → `write_json`): two processes
  simultaneously saw "no file" and both considered the lock taken. Now creation is
  atomic (`O_CREAT|O_EXCL`) with an owner tag; only one's own lock can be released
  or refreshed.
- **Lock age was taken for owner death**: a lock older than 15 minutes was
  acquired regardless of process liveness, that is, a live full run (700 s on this
  corpus, 8.3 h for the stuck HARNESS corpus) was taken away by a second process.
  Now age decides nothing: the liveness marker is refreshed by the run itself at
  every indexer stage and every 32 files (`Indexer.beat`).
- **Revision without a registry entry**: a run with a dedicated state directory
  built a real revision in the live index, but put the entry into a copy of the
  registry that died together with the sandbox. Now the corpus remembers its state
  directory (`registry_owner_dir` in the corpus journal), the watcher does not
  rebuild another corpus, and the entry is confirmed by reading the registry file:
  a `rev_id` mismatch is a refusal, not a success.
- **A check was changing what it checks**: check tools raised a facade with the
  watcher and rebuilt the live corpus on every doctrine run (+1 revision and ~30 s).
  Now they are readers (`Facade(cfg, watch=False)`).

### Changed — numbers and documents

- CLI subcommands — **25** (`locks` added), facade operations — 67,
  MCP tools — 74, checker checks — 46.
- Traps 54–57 in the project traps document: a revision without an entry, locks,
  a checking writer, old code in a live process.

### Tests

- `tests/test_locks.py` — 13 properties, including a race of two processes for one lock.
- `tests/test_code_drift.py` — 5 properties: the fingerprint covers the package,
  a mismatch is named by both fingerprints.
- `tests/test_registry_owner.py` — 14 properties: another state directory gives no
  revision, the entry is confirmed by reading, the refusal is visible in the response.

## [0.6.0] — 2026-11-05

### Added — document graph, themes and two-level search

- **Document graph** (`src/ragraf/docgraph.py`, `docgraph_extract.py`,
  `docgraph_ops.py`): a layer of facts about documents — entities, mentions,
  relations. A fact is addressed by `path:line`, like everything else in the response.
- **Themes** (`src/ragraf/themes.py`): deterministic clusters of entities and
  quote-based summaries — the same corpus cannot give two different answers.
- **Two-level search** (`src/ragraf/duallevel.py`): "theme" and "specifics" in one
  query; lexical search catches a term and does not see a concept, the levels
  distinguish them.
- **Single LLM client** (`src/ragraf/llm.py`): provider, key, refusal, cache and
  call counter in one place — two copies would diverge in temperature, timeout
  and key handling.
- New tools: `doc_search`, `doc_search_levels`, `doc_get`, `doc_status`, `doc_ocr`,
  `doc_validate`, `themes`, `entity_neighbors`, `doc_relations`, `global_overview`.
  Total MCP tools — **74**.

### Added — agent integrations and plugins

- `integrations/` directory — twelve clients with MCP templates and declared
  levels: OpenClaw, Hermes Agent, Claude Code, OpenAI Codex CLI, OpenCode, Cline,
  Pi, DeepSeek Harness, AutoClaw, Cursor, Manus, LangChain. Summary check —
  `tools/check_integrations.py`.
- Claude Code plugin: `.claude-plugin/`, `plugin/`, `tools/package_plugin.py`,
  `tools/make_plugin_icon.py`, `tools/install_claude_code.py`.
- DeepSeek Harness plugin: `tools/install_dsh_plugin.py`,
  `build_dsh_market_index.py`, `make_dsh_sandbox.ps1` and `src/ragraf/harness.py`.
  The reason for the separate module was measured: in HARNESS 44.7.0 the hooks
  bridge (`@deepseek-ai/dsh-hooks-claude-code`) is no longer part of the build, so
  the installer deploys the bridge and protocol rather than the client.
- Measurements and hygiene: `tools/measure_usefulness.py`, `measure_answer_cost.py`,
  `check_secret_leaks.py`, `text_hygiene.py`.

### Changed

- The base indexer exclude list — 33 rules: `.work`, `.claude`, `.venvs`,
  `*.egg-info`, `*.bak-*` added.
- `config/*.yaml` is excluded from the RAGRAF corpus: these are settings, not code
  (the same argument as for `catalog/**`). Measurement: 979 → **927** files, not a
  single file outside `config/` left the index. Reason: `ensure` writes the config
  of a NEW corpus precisely here, so registering any project shifted the hash of
  its own corpus.
- Edition capability statuses (`shipped` / `declared`) in
  `src/ragraf/edition_baseline.json` and their agreement with the code.

### Fixed

- **The corpus configuration is re-read by file fingerprint.** The MCP server kept
  `ProjectConfig` in memory from the first call, so editing excludes had no effect
  until a restart: reindexing from the server built a revision with the old list
  — 979 files instead of 927.
- **A missing index answers with a reason instead of a crash.** `Facade` checks the
  store files before opening them (`IndexNotBuilt`), the CLI returns code 3 and
  the text "index not created: no file …", MCP returns the reason instead of an
  exception class name (`OperationalError` told neither the agent nor the human anything).
- **`tests/test_mcp.py` terminates the server on timeout together with its descendants.**
  Previously `communicate(timeout=…)` left the child process alive: it held
  `catalog/catalog.lock`, and the next operation waited on the lock for up to 120 s.

### Numbers

Active revision `rev-1403`: **927 files, 6,655 nodes, 91,912 edges**;
registry — **49 corpora, 38 indexed**. The numbers in README remain a dated
snapshot of 03.11.2026 and are updated by a separate publication pass: they
change with any edit to the corpus, and substituting today's value into a
historical table would present a measurement as a constant.

## [0.5.6] — 2026-10-31

### Fixed — honesty of the evidence kind and of the checks themselves (stage 11)

Addendum of the same day: the work went on after the close of stage 10, so the
changes below belong to stage 11, not to 0.5.6-original.

### Fixed — honesty of the response as a whole, not of calls only (stage 10)

- **Edges leading nowhere (249 → 0).** Measurement 30.10.2026 on rev-0925: out of
  **78,996** edges, **249** led to a node that does not exist in the revision — all
  to addresses `@ext:` (230), `@file:` (12), `@table:` (4), `@php:` (3), and not a
  single such node existed in any revision of the store. Such an edge cannot be
  opened by address, and a response that showed it passes off an inference as a
  relation: the relation has neither a definition nor a location. Now, after edge
  construction, a stub node is created (`kind = 'external'`, no file and no line),
  so every edge address is an existing node. The reason for the missing target is
  named by measurement (`tools/measure_dangling_edges.py`): 235 edges — the stub
  was not created, 10 — the target exists but the name is ambiguous, 2 — invented
  edges, 2 — the target was in the corpus and the resolver did not bind it.
- **Invented edges to tables.** Two of the four `queries` edges were invented: the
  translation literal "…No installation, no delivery update and no data
  migration" contains the word `update`, and table parsing read the next word as
  a table name — that is how the tables `and` (en_US) and `der` (de_DE) appeared
  in the graph, though neither exists in any database. Now tables are read only
  from a literal that STARTS with an SQL operation
  (`extract/php_ast.looks_like_sql_statement`); leading spaces, parentheses and
  SQL comments are allowed.
- **The `index_status` snapshot returned an outdated store size.** The fingerprint
  by which a snapshot is deemed valid contained only `graph` and `lexvec`: the
  third store `control.sqlite` (stage 9) was not in it, and SQLite writes first
  go into `-wal`, changing neither the mtime nor the size of the main file. The
  consequence (measurement 31.10.2026): the response named `control`
  **6,541,312** bytes with the actual **6,586,368** — a 45,056-byte discrepancy,
  caught by `tools/check_storage_disclosure.py`. Now the fingerprint includes all
  three stores and both files of each (`*.sqlite` and `*.sqlite-wal`), comparing
  time AND size; a snapshot that lags in size is not returned. The property is
  pinned in `tests/test_storage_policy.py` (33 checks).
- **Tests were leaving garbage in the live tree.** `tests/test_ensure.py` created
  a probe corpus in the user profile, but the product puts the configuration into
  the `config/` of the RAGRAF project — and the file stayed in the tree;
  `test_cli_agent_env.py` removed the main journal copy file, but not `-wal` and
  `-shm`. Measurement 31.10.2026: **31** probe configurations in `config/` (name
  `_ragraf_ensure_probe_<pid>`) and **3** journal copy files in the service
  directory `.staging` (663 KB) had accumulated over runs; the directories are
  indexed, so the corpus file count drifted 961 → 967, and the publication gate
  refused with "README numbers do not match the active revision". Both suites now
  clean up after themselves; the residue was removed from an explicit list
  (34 files).
- **The live-state watcher blamed the suite for someone else's work.** Two runs in
  a row named different culprits, while individually neither touched the live
  registry: long-lived processes (the MCP server with the watcher) work on the
  same registry, and their reindexing legitimately changes `updated_at`, `rev_id`
  and `indexed_at`. The watcher compared bytes; now it compares the registry
  composition (development names), reports a timestamp shift on a separate line,
  and the appearance of a test development remains a finding. The same fix in
  `tests/test_ensure.py`: it failed on the bytes of the live `catalog.json` in
  roughly one run out of three to six.
- **The test suite was changing live state and was silent about its own numbers.**
  Two honesty defects of the checks themselves, found by the first `check_all`
  run: `tests/test_mcp_http.py` deleted its tokens but not the journal lines that
  the server appended to `catalog/access_tokens.json`, so the runner exited with
  code 1 and the message "LIVE STATE CHANGED by suites"; now the test removes
  the file before work and returns it byte-for-byte, and the fact of return is
  checked by a property. `tests/test_mcp.py` printed `[OK ]`/`[FAIL]` without a
  summary, and the runner wrote "0 passed, 0 failed" with twenty checks actually
  run — a counter and a `TOTAL` line were added. In `test_graph_honesty.py`
  properties were added: "the live-state watcher sees no changes where there are
  none" and "it notices an edit to the suite" (47 properties). Group `core`
  total: 58 suites, 1,684 checks, 0 failures, two runs in a row.
- **The inference counter contradicted the note.** `evidence.edge_evidence` named
  `signature_match` and `name_inference` as inference, while `DERIVED_KINDS`
  counted only `name_inference` — the share of inferences was understated by more
  than half (7% instead of 16%). `signature_match` was added to the inference
  list: binding by name and declaration location remains an inference. The summary
  prints three quantities separately — confirmed by CPG, inferred, external calls.
- **"77% inferences" described external calls, not guesses about the project.** All
  **55,632** edges of kind `name_inference` led to `external` nodes
  (`python:print`, `python:get`, `javascript:push`) — that is, to symbols that are
  not in the corpus; bindings by name alone to project definitions were **zero**.
  A kind `external_call` ("target outside the corpus") was added: it is computed
  at write time from the revision node table and at read time for old revisions,
  is not counted as "inferred", and is named on a separate line in
  `callers`/`callees`. After the split (rev-0988): `external_call` 55,823,
  `signature_match` 11,617, `cpg_call` 5,068, `name_inference` **0**.
- **Dead branch of binding by class name.** In `indexer._resolve_external_names`
  `cls_part` was computed, but the lookup ran only when `cls_part is None` — that
  is, for names WITHOUT `::` it never ran. `use App\Pipeline\Engine`
  (2 `imports` edges) was not bound, although the class with that fully qualified
  name is exactly one in the revision. The branch is implemented, binding is
  required only with EXACTLY ONE declaration.

### Added — the confidence threshold as a decision, not as a secret

- **Parameter `min_confidence`** on the operations `callers`, `callees`, `impact`,
  `slice`, `references` and key `--min-confidence` in the CLI, `min_confidence` in
  MCP. The default value (0.5) did not change: it can be changed only by measurement.
- **The response names the cutoff rule ALWAYS**, not only on an empty result:
  "confidence threshold 0.5 (default): 774 links cut off; stated links are not cut
  off at any threshold". `confidence_floor` and `confidence_floor_source`
  (`default` | `min_confidence`) — in the result.
- **Evidence-kind summary in `references`:** each link has `evidence_kind`,
  `evidence_label`, `evidence_how`; the summary is in the `evidence` field.

### Added — evidence kind beyond `callers`

- `db_relations`, `dead_code`, `entrypoints`, `doc_search`, `doc_get` now say
  directly that the question "what confirms the call" does **not apply** to them
  (field `evidence.applies_to_calls = false`) and name their nature of evidence:
  a declared foreign key versus inference by column name, two independent checks
  of a verdict, an edge versus a literal mention, document text.
- Integrity metrics in revision coverage: `refs_dangling_edges` (zero is written
  explicitly: "checked, no defect" is not the same as "no check was done") and
  `refs_stub_nodes`. The `refs` stage is visible in `stage_timing`.

### Added — CPG by full name: a measurable number instead of zero

- `by_fullname_norm` — binding by the full name reduced to our form
  `path:method`. Measurement on rev-0931: **5,053** edges bound this way,
  `by_fullname` (the literal Joern name) — still 0, and the reason is named by a
  number: **44,819** records out of 45,491 come with the stub
  `<unknownFullName>`, that is, the CPG simply has no full name for Python. The
  only measured alternative is to add the class to our `fqn` (currently the method
  is written as `path:method`), and that is a separate extractor change, not a setting.
- The report line on binding methods is assembled by one function
  (`indexer._cpg_how_note`) instead of three copies on three call-retrieval paths:
  the copies would have diverged silently.

### Tests

- **`tests/test_graph_honesty.py` — 47 properties** in group `core`: no edge leads
  to a missing node; the stub does not look like a declaration (no file); text
  containing the word `update` produces no table; planting an "edge to nowhere"
  is visible to the audit and is closed by re-materialization (idempotently);
  every operation with links names the evidence kind or says that the question
  does not apply to it (including `policy_trace`, where branches are text and
  callers are edges); the threshold from the call lands in the response and is
  rejected outside the range 0..1.

### Fixed — a test run no longer makes the corpus stale

- **Suite run logs were sitting inside the corpus.** `tests/test_mcp_http.py`
  writes its run log to `tests/test_mcp_http_out.txt`, and the corpus indexes
  `**/*.txt`. Measurement 31.10.2026: a suite run rewrote the file (2,193 -> 1,160
  bytes, a different sha256), the corpus hash changed, and the next operation paid
  a reindex of **47.3 s** — even though the file contents (a server launch log)
  are not needed for the code. Fix: `**/*_out.txt` in the corpus excludes,
  next to `.staging` and `catalog`, with the reason and measurement in the config itself.
- **Measurement before and after a corpus rebuild:** exactly **2** files drop out
  (`tests/test_access_live_out.txt`, `tests/test_mcp_http_out.txt`), **0** code
  files among them, no other changes. Corpus composition **936 -> 934** files;
  nodes and edges did not change (5,895 / 80,363), because both files are text
  and produced no nodes.
- **Acceptance:** a run of `tests/test_mcp_http.py` (20 checks, 0 failures)
  rewrote the log, and `ragraf check` after it answered "reindexing not required"
  — before the fix this spot had a reindex of 47.3 s.
- **The property is pinned by a check:** `tests/test_exclude_configs.py`, section 5
  (24 checks instead of 21) — the rule is in the config; there is not a single
  `*_out.txt` path in the corpus scan; and there is a negative control "the scan
  is not empty", otherwise the check would pass on emptiness. Planting (a corrupted
  rule) yields exactly 2 failures.
- The files were already excluded from git (`.gitignore`, line `tests/*_out.txt`)
  and from the release (manifest with a reason: the log contains an issued panel
  token). Now they do not get into the index either — for the same reason: this
  is a run result, not a source file.

### Fixed — the manifest check removes its sandbox before exit

- **Floating checker failure: `ragraf-manifest-check-<random>` in `%TEMP%`.**
  The checker compares the list of `%TEMP%` directories before and after running
  `tools/check_release_manifest.py`; cleanup hung only on `atexit`, and one run
  out of several left the directory inside the measurement window (Windows keeps
  deleted files open for a moment after the child process exits). Consequence: a
  full checker run ended `44 of 45` and "FAIL", although the tree and the release
  were intact.
- **Fix:** cleanup runs explicitly before `return report()` with five retries and
  a growing pause; `atexit` remains the fallback path. If the directory is still
  not removed, it prints `NOTE: check sandbox not removed: <path>` — the residue
  is visible instead of being discovered by the checker after the fact.
- **Measurement:** running the check by hand — 436 `ragraf-manifest-check-*`
  directories in `%TEMP%` before and 436 after (cleanup took place), exit 0,
  422 objects examined.
- **Checked by a separate checker check:** `-Only ReleaseManifest` — PASS, and a
  full run after the fix gives `45 checks, 0 errors`.

### Fixed — fixture cleanup survives file locking

- **`tests/test_drift_e2e.py` failed on cleanup, not on the check.** Full core run
  31.10.2026: `shutil.rmtree(PROJ)` →
  `PermissionError: [WinError 5]` on
  `tests/fixtures/proj/.ragraf/cpg/tmp/jna-…/jna….dll` — the file was held by a
  Joern process started by a NEIGHBORING suite, and it let go a moment later. The
  run result was **57 of 58** with 0 failed checks: the suite whose job is to
  check drift never reached its checks.
- **Fix:** cleanup goes through `_rmtree_locked` — six attempts with a growing
  pause; on the last one the failure is raised, so that a real lock is visible.
- **Measurement after the fix:** the suite passes twice in a row (103.9 s), a full
  core run — **58 suites, 1,684 checks, 0 failures** (1,712.3 s), live state not
  changed, `ragraf check` after the run — "reindexing not required".
- **Noted separately (not fixed):** `test_drift_e2e.py` prints "all checks passed"
  without a summary, so the runner writes `0 passed, 0 failed` — the same class
  that was closed for `test_mcp.py` (stage 11): a suite that hides its numbers
  looks like a suite without checks.

### Fixed — the response no longer follows a revision removed by rotation

- **`rev.json` named a rotated revision, and the facade believed it.** Measurement
  31.10.2026: the pointer `.ragraf/index/rev.json` contained `rev-1083`, which in
  `control.rev_history` has `state=rotated`, and its data was removed by rotation;
  the active one was `rev-1087`. Consequence: `index_status` answered "revision
  without data: 0 files, 0 nodes, 0 chunks", the checker examined **zero** edges
  and declared the emptiness a finding (`edge kinds and heuristic share are
  disclosed`, `edition layer refuses gated operations`), and the freshness watcher
  compared the corpus hash with the hash from the outdated passport and triggered
  reindexing on every access.
- **Fix:** the passport is checked against the SEALED revision of the store
  (`store.active_revision`, the single selection since stage 11). A mismatch is
  not hidden: the response names `pointer_rev_id` and `pointer_note`. The rule is
  moved into `facade.rev_pointer_guard(data, active)` — checkable without building
  the facade.
- **Measurement after the fix:** `index_status` returns a revision with data
  (934 files / 5,907 nodes / 80,364 edges), `edge kinds` examines 80,364 edges
  instead of zero; `ragraf check` twice in a row answers "reindexing not required"
  — before the fix reindexing ran on every access.
- **Properties:** `tests/test_active_revision.py` +5 (a pointer to a rotated
  revision does not beat the sealed one; the mismatch is named; the reason is
  named; a matching passport is not rewritten; with no sealed revision — as is).
- **Boundary:** the reason why the pointer lagged behind (writing `rev.json`
  during rotation/late sealing) was not established — the consequence was fixed
  (trusting the pointer), and the source is recorded as an open finding.

### Changed — DB row samples are not collected in a fast reindex

- **A row sample is CONTENT, while the structure costs an order of magnitude less.**
  Measurement 31.10.2026 on the RAGRAF corpus: the `databases` stage **10.24–11.90 s**
  with samples versus **2.41 s** without them; in isolation `db_collect.collect` —
  8.43–8.65 s versus 0.70–0.78 s (the order of calls was varied so that a cold
  MySQL start would not pass for the cost of samples). At the same time `db_schema`,
  `db_table`, `db_cross` work from the structure and are collected in both cases.
- **New setting `db_samples_in_fast`** (a switch, default — `False`). A full
  rebuild always collects samples; a fast one only if enabled. The rule is moved
  into `indexer.want_db_samples(mode, values)` and is checked without a DBMS.
- **The response no longer passes off a missing sample as a sample.** `db_sample`
  answered `found=True` and advised reading the text at the address
  `db://<база>/<таблица>#sample`, although in the active revision (rev-1074) there
  were no such chunks at all — the last revision with samples was `rev-0996`.
  Now, when chunks are absent, the response says `found=False` and names the
  reason: "the sample was not collected in this revision (fast reindex,
  db_samples_in_fast=false), the structure is in db_table/db_schema" or "there is
  no sample for this table".
- **Properties:** `tests/test_db_marks.py` +7 (a full run always collects; a fast
  one by default does not; enabling works; the default and the setting type are
  declared). Planting "the default is flipped" gives exactly 1 failure, returning
  the file byte-for-byte — 55/0.
- **What the measurement did NOT show.** A comparison of the full run "with
  samples / without" over two runs per arm revealed no difference (medians 50.0 s
  and 51.1 s): the run spread (lexical 17.7–19.1 s, rotation 4.6–7.6 s) is larger
  than the effect at this number of repeats. The decision was made from the staged
  measurement, which is stable and given above.

### Fixed — the DB layer stage no longer declares itself free

- **`stage_timing` wrote the literal `0.0` for the `databases` stage.** The
  accounting sat in a different place in the code than the work itself: collection
  ran before the stage was written, and zero went into the report. The consequence
  was measured by profiling a fast reindex on 31.10.2026: the stage **9.827 s** of
  fact versus **0.000 s** in the response — a discrepancy larger than all the rest
  of the unexplained time (224 DBMS client launches: structure 8.4 s + row samples
  7.7 s under the profiler). The answer to "how much indexing costs" was incomplete
  exactly where the work is most expensive after lexical.
- **Fix:** the stage time is taken around `_collect_databases`, not as a literal.
  Measurement after the fix (the same corpus): `databases 9.827 s`, the sum of
  stages **43.3 s** with actual **49.9 s** in-run; the remainder ≈6.6 s is rotation
  (`_purge_rev_data` 4.3 s under the profiler), repeated corpus scans (3 calls to
  `corpus.scan`, 3.1 s) and revision sealing.

### Fixed — the corpus no longer "goes stale" from its own checks

- **The real cause of endless reindexing: a probe configuration in the live
  `config/`.** `ensure(create=True)` puts the configuration of a new corpus into
  the `config/` of the installed RAGRAF, while `config/**` is part of the RAGRAF
  corpus itself, and the file name contains a pid (`_ragraf_ensure_probe_<pid>.yaml`).
  Measurement 31.10.2026: **two checks in a row both triggered reindexing**
  (49.6 s and 42.8 s) — the corpus was considered changed right after a successful
  index, and every operation paid 43–63 s. In a day there were 92 revisions in the history.
- **A fix in the product, not in the test.** The path was moved into `paths` next
  to the state directory (stage 7): new variable `RAGRAF_CONFIG_DIR` and
  `paths.config_dir()`; `init_corpus.create_config` no longer assembles the path
  from `parents[2]` itself. Without the variable the behavior is as before —
  `config/` next to the installation.
- **A fix in the check.** `tests/test_ensure.py` redirects the configuration
  directory into its own state and checks two properties: the live `config/` did
  not receive the probe file; the configuration was created precisely in the
  dedicated directory (a negative control — otherwise the first property would
  pass without the redirect).
- **Measurement after the fix.** Two runs of `test_ensure.py` in a row: 22 checks,
  0 failures in each, and `ragraf check` after them answers "reindexing not
  required". The corpus scan before and after the run matched byte-for-byte:
  934 files, not a single added, vanished or changed path.
- The properties are pinned: `tests/test_state_isolation.py` (+3: the variable is
  accepted, its source is named, `init_corpus` takes the path from `paths`) and
  `tests/test_exclude_configs.py` (+1: there are no probe configurations in the
  corpus scan).
- Side observation: one run of `test_ensure.py` during this work crashed with
  `FileNotFoundError` on `alpha.py` (the probe directory vanished under the running
  test — the residue of a previous run was being removed at the same moment);
  repeated runs (five in a row) passed 22/0. The cause was not reproduced, the
  behavior is recorded as an observation, not written off.

### Fixed — hash recalculation covers the whole sources table

- **`tools/registry_line.py --write` recalculated six READMEs, while the watcher
  `tools/check_community_wrapper.py` requires a hash for EVERY wrapper file.**
  The consequence was measured on 31.10.2026: an edit to `community/CHANGELOG.md`
  left hash `0787468225d6…` in the sources table with the actual `48423ee65c07…`,
  and the release build was rejected by its own check — that is, there was no
  standard tool to bring the tree into agreement. Now `--write` recalculates all
  declared rows whose file exists (the sample row "file in tree" is skipped: there
  is nothing to hash). The "sha256 in public main" column is still not touched —
  it is a statement about an external repository.
- Measurement after the fix: `--verify --strict` — 8 documents, 0 errors,
  0 warnings; `check_community_wrapper.py` — 230 objects, 0 violations.

## [0.5.5] — 2026-10-30

### Added — call-graph evidence (stage 8)

- **`src/ragraf/evidence.py` — what exactly confirms an edge.** An edge already
  had `provenance` (stated/derived) and `confidence`, but no marker of the METHOD
  by which it was obtained. The same `stated` meant "CPG linked the call to the
  method by full name", "the target was found by name and owner file" and "a call
  to a language built-in". Measured 30.10.2026 on rev-0896: of **11 621** `calls`
  edges, **3 941** (a third) had CPG confirmation — the remaining **7 680** came
  back in the `callers` response as links even though CPG did not confirm them.
- **Column `edge.evidence_kind`** (`cpg_call` | `signature_match` |
  `name_inference` | `structural` | `unknown`), a catch-up migration and
  `SCHEMA_VERSION = 2`. The change is additive: edges built earlier have an empty
  value, and the kind is **reconstructed from the edge's own fields** — the
  response stops passing inference off as fact without reindexing.
- **A single entry point for writing edges, `store.insert_edges`:** edges are
  written from three places (tree parsing, name resolution, CPG merge), and the
  classification rule is now one for all. A row of 11 fields is padded with the
  kind, a row of 12 is written as is; a schema without the column (its own DDL in
  tests) still accepts the write.
- **Responses name the evidence kind for every edge:** `callers`, `callees`,
  `impact`, `slice` return `evidence_kind`, `evidence_label`, `evidence_how`
  (the binding method: `fullname`, `name_file`, `own_class`, `name_only`) and an
  `evidence` summary (how many confirmed, how many inferred, what share). The
  share of inferences is stated in `limits`, not only in the documentation.
- **Operation `edge_evidence`**, command **`ragraf edges --fqn … --evidence`** and
  MCP tool **`ragraf_edge_evidence`**: a symbol's edges in both directions with
  the evidence, the binding method and a `path:line` coordinate **verified
  against the revision's file** (`evidence_ok`).
- **Evidence without a coordinate is not evidence.** An edge marked CPG but
  without `path:line` gets `unknown` and does not count as confirmed: a link that
  cannot be opened and inspected is not verifiable.
- **`index_status` shows evidence kinds** (`edge_kinds.evidence`): distribution by
  kind, the number of confirmed call edges and the share of inferences.
- **`tools/measure_edge_evidence.py`** — a repeatable measurement: edges by kind,
  presence of coordinates, integrity of targets, evidence distribution and the
  number of recorded/reconstructed values. The report's numbers are taken by this
  command.
- **`tools/measure_impact_precision.py` extended to `callers`** and returns two
  slices: what the agent sees in the response (above the confidence threshold) and
  what sits in the graph. The difference is significant: by the response, 0 %
  inferred; by the graph, the majority.
- **`tests/test_edge_evidence.py`** — 38 checks in the `core` group (56 suites
  instead of 55): classifier rules; migration on a database without the column;
  writing 11 and 12 fields; responses name the kind; a planted "edge without
  evidence passed off as confirmed" is caught both in the response and in the
  summary.
- **`docs/03_implementation/EDGE-EVIDENCE.md`** — what counts as evidence,
  before/after measurements, what remains an inference and why.

### Fixed — inference no longer looks like fact

- `callers` printed `stated=5 derived=0` and an "=" mark on every link; now the
  "=" mark is placed only on `cpg_call`, and the kind is named for every edge.
- `impact` showed `derived: 55 034` without saying what exactly was inferred; now
  a breakdown by evidence kind and the share of inferences sit next to it.
- CPG merge and name resolution no longer write "nowhere" edges without a method
  marker: `resolved_by` is filled (`fqn-name`, `name_file`, `own_class`, …), and
  the edge kind is derived from it rather than guessed from confidence.

## [0.5.4] — 2026-10-30

### Added — `.ragraf` storage policy (stage 9)

- **`src/ragraf/storage.py` — policy as a module, not as magic.** Cleanup
  planning and execution, sizes of the three stores and the `cpg` directory,
  parsing of CPG artefacts by revision, `VACUUM` by a free-page threshold,
  protection of the active revision. The measurement that brought the module into
  being: `.ragraf` occupied **26 829 MB** against **8 808 MB** of index data.
- **`ragraf compact`** — `--plan` (default behaviour, changes nothing),
  `--apply --yes`, `--vacuum/--no-vacuum`, `--retain N`. `--apply` without `--yes`
  refuses and names the order: plan → backup → apply.
- **Facade operation `op_compact` and MCP tool `ragraf_compact`** — the same
  numbers for agents; plan by default, execution only on an explicit `apply`.
- **Five settings with bounds and a measured justification for each default:**
  `storage_keep_cpg_revs` (1), `storage_tmp_max_mb` (512),
  `storage_tmp_age_hours` (24), `storage_vacuum_free_percent` (20),
  `storage_auto_compact` (`False` — see below).
- **`index_status` names a volume it did not name before:** three stores
  (`graph`, `lexvec`, `control`), free pages, the `cpg` directory (CPG files,
  unpacked Joern directories, exports, temporary directories), the number of
  revisions and the remaining rotation tail. Before this, the response said
  "8.6 GB" where 26.8 GB lay on disk.
- **`tests/test_storage_policy.py`** — 30 checks in the `core` group (55 suites
  instead of 54): the plan writes nothing; only the tail is deleted; the active
  revision is intact by counts and by table rows; a repeat run is idempotent; a
  deleted revision is not found by search; plants of "deleted too much" and "the
  tail got into the storage list" are caught.

### Fixed — rotation did not delete what it was supposed to

- **The document layer and the live-database layer lived outside the policy.**
  The table list in `Revisions._purge_rev_data` was hand-written and never
  extended: the lexvec store accumulated **7 729 196 rows** of
  `document_chunk`/`document_node`/`document` from 265 revisions no longer in
  history, and the graph had **3 594 860 rows** of the live-database layer.
  Rotation "worked" and freed nothing: there was nothing from its list to delete.
  Now the table list is COMPUTED from the schema — by the presence of a `rev_id`
  column — so a new table falls under the policy the day it appears.
- **CPG artefacts outlived rotation.** 473 `.cpg.bin` files (5.65 GB) and 452
  unpacked Joern directories (11.5 GB) belonged to revisions whose data is no
  longer in the stores. An artefact is restored by reindexing, so there is
  nothing to keep it for in a rotated revision; the file, the directory and the
  `neo4jcsv` export are deleted — together with the revision.
- **`VACUUM` after deleting rows.** Deleting does not return space: only `VACUUM`
  shrinks the file. Measured on a live run: graph 965.2 → **174.9 MB**, lexvec
  7 843.3 → **872.5 MB**, **7 761.0 MB** freed in total in 140.7 s, the active
  revision intact item by item (946 files / 5 780 nodes / 77 710 edges).

### Changed — auto-cleanup is off by default

- **`storage_auto_compact` = `False`, and that is a conclusion from the incident
  of 30.10.2026.** Auto-cleanup was designed to be on and was called by the
  indexer after rotation. An edit to sources made the corpus stale, the next
  facade call triggered automatic reindexing → rotation → auto-cleanup: 473 CPG
  files (5.65 GB) and 452 Joern directories (11.5 GB) vanished without `--plan`,
  without a backup and without the owner's decision. Store rows were not deleted
  in the process, the active revision was intact, `check_corpus_revision.py`
  matched, and all deleted artefacts belonged to revisions outside history. The
  rule recorded in code: the storage policy is a PLAN and an explicit command;
  automatic action is the owner's conscious choice.

## [0.5.3] — 2026-10-30

### Fixed — the test run no longer changes live state

- **The state path is chosen, not hard-coded.** `catalog/` was assembled
  independently in seven modules, and all seven pointed to the installation
  directory: a test run wrote to the live `catalog/settings.json` and the live
  development registry — that is, it changed the state it was itself testing.
  Now the path comes from a single module `src/ragraf/paths.py`:
  `RAGRAF_CATALOG_DIR` redirects the whole state directory,
  `RAGRAF_SETTINGS_PATH` only the settings file; without the variables the
  behaviour is as before. Measured: `tests/test_state_isolation.py`, 22 checks,
  0 failures.
- **The flaky failure of `test_ensure` (3 of 17) reproduced and closed.** The
  cause was neither a race nor Joern: the test reused a shared directory
  `~/_ragraf_ensure_probe`, and leftovers from a previous run gave the answer
  `actual` instead of `created`, after which the `created` branch was not
  executed and 12 checks did not run. Reproduced with a red probe on 30.10.2026
  (`3 of 17`); after the fix the same probe gives `20 of 20`: the probe directory
  is unique per run (`_ragraf_ensure_probe_<pid>`), leftovers are cleaned up and
  named in the output, and the run's state lives in its own directory.
- **Every suite gets its own state directory.** The first core run showed eleven
  suites writing to the live `catalog/`: they launch the CLI, the MCP server and
  the admin panel, and those inherit the process environment. The runner now
  copies the registry into a separate directory per suite and passes it via
  `RAGRAF_CATALOG_DIR`; the directory is removed together with the suite. A
  separate finding: `tests/test_mcp_compat.py` passed the child MCP server a
  TRUNCATED environment (the `SDK_INHERITED_ENV` list) without the state
  variable — the server wrote to the live registry bypassing isolation.
- **The runner measures live state.** `tools/check_all.py` takes checksums of
  live `catalog/*` before and after EACH suite and names the suites that changed
  state; on a hit the run exits with a non-zero code. The check answers "who
  exactly corrupted the state", not only "the state changed".
- **The document-layer suite no longer edits the live `catalog/`.** The previous
  revision wrote live settings and the registry and restored the bytes via
  `atexit`; restoring is treating the symptom — if the process crashed, a trace
  remained. Now the run's state is in its own directory, and the live file is
  only compared (unchangedness is a check).

## [0.5.2] — 2026-10-30

### Fixed — the activation launcher did nothing on double-click

- **`Activate-RAGRAF.bat` with no arguments executed no command at all** and
  still printed `[OK] activation finished, edition is active`. The cause is the
  nested condition `if not "%~1"=="" if exist "%~1" ( … ) else ( … )`: `else`
  binds to the INNER `if`, so with no arguments no branch ran and the return code
  stayed zero. Measured 30.10.2026 on a copy of the distribution: the `bat`
  printed "[OK]", while `ragraf edition` answered `community`, 6 capabilities —
  exactly the silent refusal the kit was supposed to rule out.
- **Fix:** the name of the dropped file is assembled into the `DROP` variable, and
  branching goes by `if defined DROP`. Verified in four modes on a copy of the
  distribution: no arguments (activation), `--status`, license as an argument
  (drag-and-drop), `--request`. Labels and `goto` are deliberately not used: the
  project contract keeps all distribution files in LF, and in LF batch files it
  is exactly labels and `goto` that break.
- **The return code now comes from the activation script**, not from the last
  command that did nothing: `0` means the edition is active, otherwise the bat
  prints `[FAIL]`.

## [0.5.1] — 2026-10-30

### Added — distribution activation: kit and trusted key

- **The activation kit ships in the distribution:** `enterprise/activation/` —
  `activate_ragraf.py`, `Activate-RAGRAF.bat`, `Activate-RAGRAF.ps1`,
  `ACTIVATION.md`. Activation is not "paste a key": the product reads a SIGNED
  license file, verifies the Ed25519 signature and compares the signature's author
  with the trusted public key. Therefore the kit lays out three things (the
  license, the signature file and the key `catalog/edition.pub`) and verifies the
  result by calling `ragraf edition`, not by a promise. Measured 30.10.2026 on a
  copy of the distribution: activation from scratch gave `издание: enterprise`
  and 15 capabilities; strict `--bind` verification against the installation
  request — `accepted`.
- **The license public key is included in the distribution**
  (`catalog/edition.pub`). Earlier it was in no build at all, and a signed
  license read as `untrusted`: the paid edition silently stayed closed, with no
  error on screen. Measured: the same license with the key gives `enterprise`
  and 15 capabilities; without the key, `community` and 6 with return code 0.
  The key is public; the signing private key (`catalog/audit-signing.key`) never
  enters the distribution under any manifest extension.

### Changed

- Version 0.5.1 changes only the distribution contents and the activation method.
  Operation behaviour, the storage schema and revision numbering are unchanged —
  the update does not require reindexing.

## [0.5.0] — 2026-10-29

### Added — document layer: a document as an index node, not text alongside

- **Document parsing became a separate layer of the same index.** The format, not
  the extension, chooses the reader: the content determines the family (`OLE`,
  `zip`, `RTF`, `HTML`), and every substitution is named in provenance. Formats:
  Word (`.docx`, `.docm`, `.dotx`, `.doc` via its own OLE parser), Excel
  (`.xlsx`, `.xlsm`, `.xls` BIFF8), PowerPoint, PDF, OpenDocument, EPUB, RTF,
  mail `.eml`/`.msg`, HTML, archives, data (CSV/TSV/JSON/JSONL/XML/YAML/TOML).
- **A chunk address resolves back.** A section — `путь#заголовок/часть`, a cell
  block — `путь#лист:Лист1!A1:C20`, a mail quote — `путь#msg-id/часть`, a nested
  archive file — `архив!внутри.md`. `doc_get` accepts an address and returns
  text, so a link is verifiable rather than taken on faith.
- **A validator as a gate for sealing a revision.** Eight checks run between
  `finish_rev` and `seal_rev`; on violation the revision is not sealed, and the
  previous index stays usable. The checks were found by measurement, not invented:
  sheet names with a space, NUL in text (FTS treats the string as ended), parts
  over budget.
- **The chunk budget is mandatory at any parse status**: 1200 tokens, 950 for
  sheets and long procedural documents; the last guarantee is truncation by
  characters.
- **New operations:** `doc_search`, `doc_get`, `doc_status`, `doc_validate`
  (Community edition) and `doc_ocr` (Pro).
- **A fallback PDF parser.** AES-encrypted files (2 of 626 in the bulk
  measurement) are not opened by the main extractor; the fallback (PyMuPDF) opens
  them and reads 15 057 and 27 696 characters. Regular PDFs are read the same by
  both (3.5 % junk letters over 40 files), so no replacement was made — only a
  fallback path, and it is named by the `converter` field (`pypdf`, `pypdf+ocr`,
  `pymupdf`).
- **Scan recognition is a Pro capability, off by default.** The Russian language
  pack is installed into the user directory, configured by
  `documents_ocr_tessdata`; accuracy was measured against a real text layer:
  74.3 % correct words on average over five files, spread 21–95 %. Therefore by
  default `documents_ocr_enabled` = false, and the `missing_language` state names
  the pack.

### Fixed — nine defects found only on real files

- A sheet name with a space ("О выгрузке") was not parsed by the address grammar:
  the validator rolled back the whole revision (123 violations). The `sheet` form
  is extended to any characters except `:` and `!`.
- NUL in text made a chunk invisible to FTS: 932 914 characters looked like 7304
  (22 chunks). Text is cleaned when a node is created.
- Nodes in the `degraded` state were not cut at all (a chunk of 190 303 "tokens"):
  the budget now applies at any status, and the status is carried over to the
  parts.
- A repeated header was glued on after packing (1204 against a budget of 1200): a
  `reserve_tokens` reserve was added.
- The header itself exceeds the budget on a wide sheet (part 55 919): truncation
  to a quarter of the budget and the `header_truncated` flag.
- HTML under the `.doc` extension in cp1251 failed with `UnicodeDecodeError`
  (10 files): the chain `utf-8 → cp1251 → windows-1252` with the choice named.
- DOCX headings were looked up by style name only: `w:outlineLvl` was added
  (3 documents yielded 42 sections).
- Seven "documents" turned out to be Git LFS pointers: the `lfs` state with the
  reason "no content on disk" instead of empty text.
- Layer settings could not be saved through the store ("accepts only an integer"):
  string keys and agent-list validation were added.

### Fixed — what surfaced while closing the stage

- The test helper wrote settings at the top level of the file, whereas the store
  writes inside the `settings` section: the file got two shapes, and the test
  silently changed the tool's settings for subsequent runs. The helper now writes
  through the store; the property "the settings file has one shape" was added to
  the suite.
- The checker's documented-numbers check counted operations and tools and
  compared them with nothing: the documents array was declared and never used.
  The comparison is restored — all matches of the pattern are checked, including
  alt text and five translations; absence of the pattern in a document became a
  finding. The first run gave 31 mismatches in 10 files (54 and 59 operations, 61
  and 66 tools), all fixed.

### Changed — numbers taken from measurement

- Bulk measurement: 626 documents, 19 897 675 characters; chunks over budget
  3188 → 0, NUL 22 → 0, partial vectors 59.7 % → 0.9 %, hit on the section 8 of
  10.
- Another corpus (`z.batteryservice.ru`, 524 documents): `ok` 95.2 %, `degraded`
  4.2 %, `failed` 0.6 % — the difference from the bulk measurement is explained
  by the sample composition.

## [0.4.1] — 2026-10-28

### Added — the registry line and index sizes are written by a generator
- `tools/registry_line.py` — one verification of the line "as of the registry on
  <date>: N corpora, M indexed" with THREE outcomes: "matches" (silence), "stale"
  (warning with the date), "false" (error). The `--write` mode rewrites exactly
  three pieces — the date, the number of corpora, the number indexed — across all
  six documents (`README.md` and five translations), preserving each language's
  wording; a repeat run changes not a single byte. The same run updates the
  "sha256 in the tree" and "matches" columns of the sources table; the "sha256 in
  public main" column is never touched — it is a claim about the published copy,
  and the generator does not see it.
- `src/ragraf/registry_facts.py` — the single counting rule ("indexed" = non-empty
  `rev_id`). It is called by `Catalog.save` when writing the journal and by the
  verification tool, so a second version of the rule does not exist.
- `catalog/registry_history.jsonl` — an append-only journal of previous registry
  states: it grows only when the set of corpora changes, not with the update
  date. It lives outside the indexed corpus (`**/catalog/**` is excluded in the
  corpus config), otherwise its growth would shift the checksum and loop the
  watcher.

### Changed — the date and sizes are no longer a shifting literal
- The class of assertion changed: the registry date and index sizes are written
  by the generator; lag is a warning, at release it is a refusal (the release
  gate calls `tools/registry_line.py --strict`). Previously the line was verified
  by exact equality with the update date of `catalog/catalog.json`, and that date
  moves when ANY corpus is indexed: an honest document with yesterday's date
  failed the run just like invented numbers did. Measured before the fix:
  `checks: 40, errors: 2, warnings: 0`, and both errors were about the same date.
- The index sizes in the same six documents are taken from the active revision's
  record (`rev_history`), not from the document and not from memory: editing any
  line of README shifts the corpus, and rewriting numbers by hand is the same
  source of drift.
- The checker (the sixteenth registry entry, `Test-DocumentedNumbers`) and the
  quality-loop watcher (`tests/test_quality_loop.py`, section 12.7) no longer
  repeat the comparison each in its own way: both call the tool, and the checker
  splits its answer into findings and warnings and decides nothing on its own.
- The revision number (`rev-NNNN`) was replaced in README and five translations
  by the words "from the active revision record". Documents are part of the
  corpus: a literal spawns the next revision and shifts itself. Measured when
  work began: README named `rev-0424`, while the active one was `rev-0426`.
- The storage schema is unchanged (`SCHEMA_VERSION` the same), the number of
  facade operations and MCP tools is unchanged: the update replaces files, there
  is no migration.

### Fixed — the three-outcome test did not work at all
- `tests/test_documented_numbers.py` stopped at "nothing to substitute": the
  sample for index sizes was written in Russian, while `README.md` has been in
  English since 27.10.2026. The properties were never checked — with the gate
  green on the other checks. The sample was brought to README's form, the sandbox
  was supplemented with a translations-state declaration and the release
  manifest, and registry-line properties were added: lag is a warning,
  fabrication is an error, the six documents agree with each other, the generator
  is idempotent and writes only to its own six files. Run: 61 checks, 0 failures.

## [0.4.0] — 2026-10-26

### Added — secret broker: on-demand issuance and scheduled value rotation
- `secret-broker` became a **written** Pro-tier capability: `src/ragraf/broker.py`
  plus two operations (`broker_issue` — leasing a value with a term, a steward and
  a reason; `broker_rotate` — scheduled value rotation). Verification properties: 44
  (`tests/test_broker.py`).
- The secret vault schema **did not change**: leasing and rotation work on top of
  records that are already maintained, `SCHEMA_VERSION` stays the same. Upgrade is a
  file replacement, no migration.
- The Community build has no broker: `broker.py` is excluded by the manifest, importing
  `ragraf.broker` is impossible, and `broker_issue` and `broker_rotate` answer with a refusal
  with a named reason. The refusal arrives by two paths, and they must not be confused:
  `EditionRefusal` — when a `community` licence is in force (the right is checked
  before the presence of the file); `FeatureUnavailable` naming the absent module —
  when the licence tier is open but the code is not in the build. The boundary is held
  by the absence of the file, not by a rights check.

### Changed — the Pro tier lists three written capabilities
- `quality-loop`, `shared-index`, `secret-broker` — all three are written and verified.
  Not a single declared-but-unwritten capability remains in the build.
- `enterprise/README.md` brought in line with the facts: the broker is no longer
  "declared, not written", and the Pro tier is named as three capabilities, not two.

### Removed — `connectors` and `fleet` withdrawn from the scope of the tiers
- Decision of 26.10.2026: both items were moved to the `roadmap` section of the file
  `src/ragraf/edition_baseline.json` — with a reason and a date. They are not sold,
  not promised and do not appear in the tier response.
- The return conditions are stated explicitly: a connector needs a launch contract
  (address, rights, retries) and a live external system on which the behaviour can be
  proven; fleet management needs a settings delivery channel and a fleet of registered
  installations.
- What was withdrawn is not deleted: the list of operations that will be needed on
  return (`connector_list`, `connector_run`, `fleet_status`, `fleet_apply`) remained in
  `roadmap`, and the wording in `community/ROADMAP.md` (R-VIS-6, R-VIS-7).

## [0.3.1] — 2026-10-26

### Changed — one closed delivery instead of two
- Owner's decision: moving from Pro to Enterprise requires no installation. The
  delivery is one — Enterprise; Pro remains a **licence tier** inside it. Activating a
  licence opens the written capabilities without installing anything.
- One manifest: `tools/release/manifest-enterprise.toml` inherits Community
  (`inherit_chain = 1`), declares the closed modules and the `enterprise/` folder.
  `tools/release/manifest-pro.toml` and the `pro/` folder were withdrawn under §8.23 and
  lie in `archive/20261026-195355-i15-single-delivery` with the sha256 of every file.
- One rights inventory (`enterprise/inventory.toml`): nine capabilities, each with
  an `edition` field — the licence tier, not a separate package.
- `enterprise/PRO-TIER.md` — the Pro-tier document (formerly `pro/PRO-DELIVERY.md`).

### Fixed — numbers and addresses that diverged from the facts
- README named index sizes of the previous revision and registry numbers from 25.10.
  Now index numbers are checked against the active revision record, and the registry
  against `catalog/catalog.json` (corpus count, indexed count and update date).
- `EDITIONS-PRO.md` kept `shared-index` in `declared` status ("nothing in the build")
  while the baseline had `shipped`, and named 10 and 6 capabilities against the actual
  11 and 7; the checks section named 73 and 83 properties against 95 and 154.
- `AGENTS.md` took 64 711 B against a budget of 65 536 (margin 825 instead of ≥ 2 000):
  three places duplicating other files were compressed; the budget was not raised.
- Document address check: the link `AGENTS.md → pyproject.toml:64` is declared
  as a "statement → object" pair instead of an unverified one.

## [0.3.0] — 2026-10-25

### Changed — the edition boundary became a code boundary
- Closed modules of paid editions were excluded from the Community build by the
  manifest: `sso.py`, `siem.py`, `attest.py`, `license_offline.py`, `shared_index.py`
  and their tests. The boundary is held by the absence of the file, not by a rights check.
- The quality loop was moved to `src/ragraf/quality_loop.py` (Pro and Enterprise).
  Index measurement stayed in `quality.py`: it is read by the base operation
  `index_status` (`facade.py:2175-2198`), so it cannot be paid.
- Journal limit constants are read by the paid module through the module, not
  copied at import: otherwise a change of the limit would not affect the pruning
  default (the measured regression of the first split attempt).

### Added
- `EULA.md` — terms of use for paid editions (Pro, Enterprise).
- Tests of the edition layer are isolated from a licence issued on the developer's
  machine: previously an active Enterprise licence cancelled the refusal tests.

### Changed — publication history
- Repository history was squashed, previous tags and releases were withdrawn from
  publication. Rights granted earlier are not revoked; a copy of the history is kept
  in the rights holder's archive. Links to withdrawn tags were removed from this file.

## Pre-release stage notes — stages X1–X6 (2026-11-09)

### Added — pinning the operation signature (stage X6, 2026-11-09)
- **Capability `contract-pin`** (enterprise): the canonical hash of the operation
  description (name, parameters with defaults, response keys) is taken from
  `surface` — there is no second description of the surface. The pin is set by a human
  (`contract_pin_approve`), there is no automatic confirmation.
- **Observation on every call:** the `observed_hash` column in the call journal
  (catch-up migration; older records have NULL — "not observed").
- **Events in `control.sqlite`:** `pin_mismatch` (the description diverged from
  the pin; both hashes and the age of the pin) and `pin_break` (a call of a name that
  is no longer in the description — only after a mismatch and with a reference to it).
- **Operations** `contract_pin_status` and `contract_pin_approve`, tools
  `ragraf_contract_pin_status`, `ragraf_contract_pin_approve`; test
  `tests/test_contract_pin.py` (30 properties); document —
  `docs/03_implementation/CONTRACT-PIN.md`.

### Added — price and boundaries before start (stage X5, 2026-11-09)
- **Capability `preflight`** (pro) and operation `preflight`: inspection of
  the directory BEFORE indexing, which creates nothing (checked by a snapshot of
  the directory before and after). Response: distribution by extension and file count,
  share of generated code, discovered migrations, expected parse time
  (measured on a sample by the same parser, with error from the difference of the halves),
  dynamic blind spots by language with `file:line` addresses, readiness of vectors
  and Joern, effect of exclusions.
- **One refusal text.** One helper `util.next_action(operation,
  arg)` gives four mandatory parts: what is wrong, why, ONE command,
  whether it is possible at all. Wired into the refusals "no index", "capability
  not in the build", "edition closed", "licence invalid", "mode below
  full" and into the `IndexNotBuilt` exception. Refusal kinds are a closed list;
  a refusal does not turn into a traceback on an incomplete piece of advice.
- MCP tool `ragraf_preflight`; tests — `tests/test_preflight.py`
  (34 properties); document — `docs/03_implementation/PREFLIGHT.md`.

### Added — behaviour cases and a paired run (stage X4, 2026-11-09)
- **Case format** `quality-cases.yaml` (closed schema): `id`, `kind`
  (`index` | `trace` | `bench`), `expected`, `required_steps`, `forbidden`,
  `rev`, `note`. An extra key and a duplicate identifier are a refusal with a reason.
- **Case trace** is read from facts: steps from the call journal
  (`usage_call`), bypass from gate decisions (`GateState.decisions`, verdicts
  `deny`/`ask`). A correct answer obtained by a workaround does not pass the case.
- **`quality_pair`** (new operation, tool `ragraf_quality_pair`):
  comparison of two runs by cases, `better`/`worse`/`not_sure`;
  blocking rule — a case that failed while previously passing does not yield a
  "not worse" verdict. `quality_diff` is unchanged: it still does not issue a verdict
  between revisions.
- **Model-free benchmark:** tasks in `bench/tasks.yaml` become a machine
  check of paths when `machine: true`; a task without a path gets `unknown`
  with reason `not_machine_checkable`, not "ok".
- **The index fingerprint does not depend on cases** (C7): `digest` is computed without
  the `cases` block, so editing the cases file does not distort the comparison of runs.
- Tests: `tests/test_quality_cases.py` (49 properties); document —
  `docs/03_implementation/QUALITY-CASES.md`.

### Added — anchors of intent in code (stage X3, 2026-11-09)
- **Anchors as a checkable input.** `src/ragraf/anchors.py` parses
  `START_MODULE_CONTRACT` (`PURPOSE`, `SCOPE`, `DEPENDS`, `LINKS`, `ROLE`,
  `MAP_MODE`), `START_CONTRACT: name` (`INPUTS`, `OUTPUTS`, `SIDE_EFFECTS`),
  `MODULE_MAP` and the pairing of `START_BLOCK_*`. Key lists are closed, every
  finding has a `path:line` address.
- **Operation `contract_drift` gained `source`** (`manifest` by default,
  `anchors`, `both`). With `source=manifest` behaviour does not change by a single bit;
  the `declared` and `anchors` sections were added to the response.
- **Five new kinds of divergence** (`DRIFT_KINDS` 6 → 11):
  `declared_edge_missing`, `computed_edge_unexpected`, `anchor_conflict`,
  `markup_malformed`, `map_mismatch`. The list remains closed.
- **The manifest takes precedence over the anchor:** a divergence yields a finding
  with two addresses, the manifest applies. Sources are not rewritten — sha256 before
  and after the call match.
- Tests: `tests/test_contracts_anchors.py` (35 properties), the previous 44
  properties of `tests/test_contracts.py` remain green. Document:
  `docs/03_implementation/CONTRACT-ANCHORS.md`.

### Shared index for a team (stage И15, 2026-10-25)
- **New Pro capability `shared-index`** — `src/ragraf/shared_index.py`: one RAGRAF
  index now answers other machines. The owner opens the corpus for reading
  (`open`), admits clients (`token`, `grant`) and serves read-only operations over
  HTTP (`serve`); the client (`query`) gets the same envelope as a local facade call
  plus remote `freshness`. Measured live on loopback: `index_status`, `search`,
  `symbol`, `code`, `impact` and `freshness` return `index_rev`, `capability` and
  `freshness.reason`.
- **Read-only by construction.** The whitelist is eight read operations; `ensure`,
  `reindex`, `watch` and any write are refused with a reason and the list of what is
  allowed, and vault operations are refused as a separate class. Freshness is checked
  with `auto_reindex=False`, so a client request can never trigger reindexing on the
  owner's machine; `changed_since_index: null` plus a reason is used when it cannot
  be checked at all.
- **Access** uses the existing named tokens and scopes from `src/ragraf/access.py`
  (`read`); admission is a separate row in `pro_share_acl` — an empty list means
  nobody. Binding is loopback unless `--allow-network` is passed explicitly.
- **Delivery.** `shared-index` moved from `declared` to `shipped` in
  `edition_baseline.json`, with facade operations `shared_index_status`,
  `shared_index_publish`, `shared_index_query` (facade count 49 → 52). The module is
  a closed Pro file: the Community manifest excludes it and
  `manifest-pro.toml` declares it in `pro_only`, which `check_pro_delivery.py`
  verifies in both directions (present in Pro, absent in Community). Community build
  682 files, Pro 687 — both verified with nine rules, zero findings.

### Security and delivery (stage 5, 2026-10-24)
- **C-01 closed.** The admin panel now refuses a request whose `Host` is not a
  loopback name on the panel's own port, and whose `Origin` is not
  `http://<loopback>:<panel port>` — the check runs in `parse_request`, before any
  route is dispatched, so the static handler that overrides `do_GET` is covered
  too. Measured before the fix: a request with `Host: evil.example:<port>` received
  **200** on `/api/health`; now **403** with the reason in the body. Absent
  `Origin` stays allowed (curl, scripts, local tools); `Origin: null` is refused.
  Verified by behaviour, not by reading source: `tests/test_admin_origin.py`
  (38 properties) and checker rule `Test-AdminPanelOrigin` (26th check).
- **C-04 closed.** Joern's `.bat` is launched as `cmd.exe /d /s /v:off /c` with every
  argument quoted by `util.cmd_command`. Measured before the fix on a live wrapper:
  `a&b` **split the command** (`probe.bat a` plus an attempt to run `b`, exit 1),
  `a^b` arrived as `ab`, `%TEMP%\x` expanded to a real path. `%` and `\"` cannot be
  passed through `cmd.exe` at all, so such a path is refused with a named reason and
  the index degrades to no code-property graph instead of running a different
  command. Verified by `tests/test_cmd_quoting.py` (18 properties).
- **Audit chain and signed export.** Vault audit rows now carry `prev_hash` and
  `row_hash`, so editing or deleting a row breaks the chain;
  `ragraf.py secrets audit --verify` reports every break and counts pre-chain rows
  separately (they are never claimed intact); `secrets audit --export <file>` writes
  JSONL with a summary line and an Ed25519 signature (`src/ragraf/signing.py`, key
  `catalog/audit-signing.key`, separate from the secrets master key). Verified by
  `tests/test_vault_audit.py` (20 properties).
- **SBOM (CycloneDX 1.5)** — `tools/release/sbom.py`, built from installed
  distributions (fact) rather than from `pyproject.toml` (intent), transitive
  closure included, signable. Measured while building it: `PyNaCl` was used by the
  vault and **not declared** in `pyproject.toml`; the set is now declared
  (`secrets` extra) and appears in the SBOM. A stale `src/ragraf.egg-info` claiming
  version `0.1.0` / `MIT` is reported as `ragraf:metadata_conflict` instead of being
  taken for the truth.
- **Offline (air-gapped) set** — `tools/release/airgap.py` +
  `scripts/install-airgap.ps1` (`install.ps1 -Offline <set>` delegates to it):
  wheels, release tree, embedding-model cache, optional Joern; `airgap.json` +
  `checksums.sha256` + signature; installs with `pip --no-index --find-links`.
  Measured: a 692-file / 296 MB set installed into an empty prefix and completed the
  cycle *create corpus → index → search* with `capability=degraded` (no Joern in the
  set), the found hit naming `alpha.py:1-3`. The manifest separates "composition is
  complete" from "full capability" — a set without Joern used to claim
  `полный набор: да`, which promised a `full` capability it did not have.
- **Commercial wrapper drafts** — `docs/03_implementation/legal/{EULA,SLA,DPA}.md`.
  They are drafts with explicit owner-decision placeholders; every capability they
  mention is checked against the code, and they state what remains outside the
  threat model instead of implying coverage.

## [0.2.1] — 2026-10-24

### Fixed (documentation site and machine paths, 2026-10-24)
- The documentation site navigation now names the pages that are actually shipped.
  The previous `nav` still described the pre-0.2.0 layout: 20 entries, 17 of them
  pointing at files the release does not contain (`docs/index.md`, `docs/DEFECTS.md`,
  `docs/architecture/**`, `docs/implementation/**`, `docs/article/**`, `docs/ru/**`).
  `mkdocs build --strict` failed with 17 navigation warnings, so GitHub Pages was
  never published. The navigation is rebuilt from the measured `docs/` tree
  (59 targets, all present), and `docs/index.md` was added as the site's home page.
  The Russian `docs/ru/**` branch no longer exists — the Russian originals *are*
  `docs/02_architecture/**`, `docs/03_implementation/**` and `docs/05_article/**`
  since 0.2.0 — so the navigation names those files directly instead of dropping
  the section silently.
- Six documentation links pointed outside the documentation tree (the contribution
  agreement at the repository root and two source modules) and two anchors used
  GitHub-style slugs;
  all eight are now absolute repository links or the anchors MkDocs actually
  generates. With them the build is clean: `mkdocs build --strict` exits 0.
- Machine paths of the author's workstation are gone from the shipped tree. The
  measured state was 86 files — 25 with a path into a home directory, 70 with a path
  into the private working tree (9 files counted in both). Documentation now uses
  paths relative to the released tree, scripts derive their root from their own
  location, and one-off historical scripts keep an explicit `<полигон>` stand-in
  instead of someone else's absolute path.
- The release checker gained a ninth rule, `paths`, and the gate a fifth corruption:
  a home-directory path written into a shipped `.md` file has to fail the checker.
  The rule repeats the wording already used by the community-wrapper check
  (`tools/check_community_wrapper.py`): a violation is a path *into* a directory,
  that is, one with a segment after the name. Stand-ins such as
  `C:\Users\<пользователь>` are allowed by a closed list with a reason each.

## [0.2.0] — 2026-10-24

### Changed (version and delivery, 2026-10-24)
- The version is declared **once**, in `src/ragraf/__init__.py` (`__version__`):
  `pyproject.toml` reads it through `dynamic = ["version"]` and
  `[tool.setuptools.dynamic]`, so the package metadata can no longer drift from the
  code. `CITATION.cff` restates it because CFF requires the field, and the 25th
  doctrine check now asserts the two agree instead of trusting them.
- The shipped tree is rebuilt from the working tree by the pipeline and carries no
  machine-local configuration: the live corpus config was in the build and is out,
  `examples/ragraf.example.yaml` — the documented example — is in.
- `tests/test_db_index.py` no longer carries a live database password. The value comes
  from `RAGRAF_DB_PASSWORD` or from the machine's own access store, which is never
  shipped. Two negative-test placeholder values are declared as placeholders in the
  release checker rather than those files being dropped from the shipment.
- The docs site navigation still names the pre-0.2.0 page paths. The shipped tree uses
  the numbered chapters (`docs/02_architecture/…`), so `mkdocs build --strict` fails
  until the navigation is rewritten; this is stated here rather than fixed silently.

### Changed (licence metadata, 2026-10-24)
- Licence moved from PolyForm Noncommercial 1.0.0 to **Business Source License 1.1**
  (Community). `pyproject.toml` carries the SPDX expression `BUSL-1.1`, and the tree
  ships `LICENSE` (official SPDX text plus the BSL parameters), `NOTICE` (third-party
  components), `CLA.md` (relicensing rights) and `SUPPORT.md`.
- `CITATION.cff`, `mkdocs.yml`, `README.ru.md`, `CONTRIBUTING.md` now point at the
  licence file instead of restating its terms. Restating them is exactly how this tree
  ended up publishing PolyForm terms while `pyproject.toml` said MIT.
- History is **not rewritten**: MIT (until 2026-10-15) → PolyForm Noncommercial 1.0.0
  (2026-10-15) → BUSL-1.1 (2026-10-24). Rights granted under earlier licences are not
  revoked.
- The delivery tree is now built from the working tree by `tools/release/build_release.py`
  against `tools/release/manifest.toml`, checked by `verify_release.py` and gated by
  `gate_release.py`. The wrapper documents in this directory are inputs of that build,
  not a hand-kept copy.

### Added (anonymised polygon measurement, 2026-10-16)
- `README.md`, `README.ru.md` and the wiki's [Benchmarks and Limits](https://github.com/paulmann/RAGRAF/wiki/11-Benchmarks-and-Limits) now publish the **measured polygon**: **28 registered corpora, 25 indexed** (10 with the Joern CPG layer, 15 degraded) and an anonymised table of the 16 whose revision record was read — **7 527 files, 94 528 symbols, 791 871 edges, 86 790 chunks**. Project names, paths, domains and hashes are withheld: the rows are labelled `C-01`…`C-28` by size, `Kind` is derived from each corpus's file-extension profile, and the private label map is kept outside the repository (in the working tree's git-ignored `.staging/`).
- A **counting discrepancy** was recorded rather than smoothed over: for the *same* revision the corpus registry and the revision record disagree — one corpus reports 8 721 symbols / 41 201 edges against the revision's 4 498 / 56 106, another 13 800 / 45 361 against 3 620 / 46 296. Registered as **E-10** in [`docs/DEFECTS.md`](docs/DEFECTS.md); the published tables quote the **revision record**, because that is what the answer envelope reports, and corpus-level counts taken from the registry are provisional until the two aggregation paths are reconciled.
- The public site (`ragraf.ru`; its source is maintained outside this repository) had its **licence statements corrected** from MIT to PolyForm Noncommercial 1.0.0 in all four locales — page footer, hero eyebrow, FAQ answer and the meta description that carries into search results — and received an absolute `og:image` (1200×630) plus `twitter:card: summary_large_image`. Verified by rendering all four locales locally: `php -l` clean, the site's own i18n gate PASS (809/809 per locale).

### Changed (repository presentation, 2026-10-16)
- `.github/workflows/ci.yml`: the doctrine step no longer comments a fixed baseline («2 known pre-existing errors»); it states that the checker prints its own verdict and that the baseline differs between the published subset and the private working tree (`R-REL-1`). The same file was placed in the working tree together with the rest of `.github/`, `LICENSE`, `.gitattributes` and `.editorconfig`, so the publication source carries them instead of losing them on the next pass.
- Working tree (not published as such): `README.md` licence section corrected from MIT to PolyForm Noncommercial 1.0.0 with the same note as the published Russian README, and a "The project in numbers and the measured polygon" section added. The working tree's doctrine checker still reports **19 checks, 0 errors, 0 warnings**.

### Changed (statistics re-measured from the sources, 2026-10-16)
- **Every count in the documentation was re-measured, not copied from earlier prose.** Measured on the published tree: **38** facade operations, **40** MCP tools (6 of them the live-database layer), 3 MCP resources + 1 URI template and 2 prompts, **14** CLI subcommands and **39** `query` operations, **16** tree-parsed languages (13 generic profiles + dedicated PHP/CSS/HTML extractors), **11** text-attached languages — Rust had been missing from the list — 55 mapped extensions, 32 admin-panel API routes, 7 runtime dependencies; `src/` is 50 files / 37 592 lines, PowerShell 5 files / 3 423 lines, the shipped tree 136 files / 3.5 MB; the portable suites are 6 with **164 checks, 0 failures**, and the defect register holds **61 findings** (43 of them counted by severity in the audited revision).
- `README.md`, `README.ru.md`: new **By the numbers** / **Project in numbers** section naming, for every count, the file it was measured from; the text-attached language list corrected to eleven; the benchmark section now says what actually ships — the navigation run's raw artifacts are *not* in the public tree (`R-REL-1`), while `bench/results/M2_rev-0012.json` and `M2_rev-0025.json` **are** the shipped artifacts of the graph metric (mean recall 0.771 → 0.917, median 1.0, precision 0.072 → 0.020, naive baseline 0.0); the checker's behaviour on the published subset is stated plainly (14 checks: 11 pass, 3 report files that are deliberately absent).
- `src/ragraf/facade.py`, `src/ragraf/mcp_server.py`: stale docstrings corrected — the facade announced "17 operations" where the file defines **38** (roadmap `R-DOC-1`), and the server listed 5 protocol methods where **12** are handled, with the tool/resource/prompt surface now named.
- Sync of the remaining documents: `docs/architecture/SPECIFICATION.md` (22 → **38** facade operations, **39** CLI ops), `docs/architecture/ACCEPTANCE.md` and `docs/ru/02_architecture/ACCEPTANCE.md` (M4-T1: the 17-operation scope is labelled as release 1), `docs/ru/02_architecture/TZ.md` (sync note), `docs/ru/skills/ragraf-core/SKILL.md` ("39 tools and 37 operations" → **40 and 38** with the date), `docs/skills/ragraf-core/SKILL.md` and `reference/repair.md` (checker baseline), `docs/DEFECTS.md` (the register has grown to 60 findings; the 43-finding summary describes the audited revision), `ROADMAP.md` (`R-DOC-1` progress, `R-T1` 23 → **40**), and `tools/Invoke-ProjectDoctrine.ps1` (the rule's own description).
- The wiki was re-synced to the same numbers and gained the shipped-artifact benchmark plus the dogfooding measurement (RAGRAF indexing its own working tree).

### Added (repository presentation, 2026-10-16)
- `CITATION.cff` — machine-readable citation metadata (GitHub's «Cite this repository»), with the SPDX identifier `PolyForm-Noncommercial-1.0.0` verified against the SPDX licence list on 2026-10-16.
- `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1, enforcement contact shared with `SECURITY.md`).
- `.github/PULL_REQUEST_TEMPLATE.md` — the PR template that `CONTRIBUTING.md` and the previous changelog entry already promised while the tree did not carry it.
- `.github/ISSUE_TEMPLATE/config.yml` — the issue chooser: free-form reports are off, questions go to Discussions, benchmarks to the website, vulnerabilities to a private advisory.
- `.github/workflows/pages.yml` — builds `docs/` with MkDocs Material (pinned 1.6.1 / 9.7.7) and deploys it to GitHub Pages through the `github-pages` environment; `docs/index.md` is that site's landing page. Verified locally with the same command CI runs (`mkdocs build --strict`): 20 pages, no warnings, `sitemap.xml`, `404.html` and the search index present.
- `.github/workflows/codeql.yml` — CodeQL `security-and-quality` analysis of the Python sources, published to the code-scanning tab. Mechanical counterpart to the threat model already published in `SECURITY.md`.
- `.github/dependabot.yml`, `.github/release.yml` — pip and Actions updates as reviewable pull requests; release notes mapped onto the labels this repository uses.
- `.editorconfig`, `.gitattributes` — LF and UTF-8-without-BOM declared at repository level, and language statistics that describe the product (Python) rather than the prose around it.
- `assets/social-preview.png` (1280×640), `assets/og-image.png` (1200×630) — social preview and Open Graph artwork in the site's dark graphite/aurora palette.

### Changed (repository presentation, 2026-10-16)
- `README.md`, `README.ru.md`: the licence badge and the licence section said **MIT** while `LICENSE` and `pyproject.toml` had been PolyForm Noncommercial 1.0.0 since 2026-10-15 — corrected, with an explicit note that GitHub's licence badge reads «Other» because PolyForm is not in the catalogue GitHub detects. CI, release, docs-site and star badges added; navigation to the website, wiki and docs site; a «Use cases» table; the offline promise stated in the abstract.
- `README.ru.md` additionally: the abstract was still the English paragraph, and the documentation table pointed at `docs/02_architecture/…` and `AGENTS.md` — paths that do not exist in the published tree. Now it links `docs/ru/…` and `docs/DEFECTS.md`, and carries a table of contents like the English README.
- `pyproject.toml`: `Homepage` now points at the website; `Documentation`, `Wiki` and `Changelog` URLs added; keywords expanded from 6 to 18; classifiers include Python 3.14 and Windows.
- `CONTRIBUTING.md`: licence reference corrected to PolyForm; Discussions, the Code of Conduct and the security channel linked from the quick-links table.
- `mkdocs.yml`: `slugify_unicode` for the table of contents. With the default ASCII slugify every Cyrillic anchor is dropped and the Russian pages' own tables of contents break — measured: `mkdocs build --strict` aborted with 14 broken anchors in `ru/05_article`.

### Added (publication pass, 2026-10-16)
- Root `install.ps1` — deployment installer: fetches the package from `github.com/paulmann/RAGRAF` (or deploys from a local copy with `-SourceDir`), asks for the target directory (default `C:\RAGRAF`), delegates the virtual environment and dependencies to `scripts/install.ps1`, offers to locate AutoClaw and DeepSeek Harness and to configure the connection, and finishes with admin-panel instructions and an access warning. An existing installation is never overwritten silently, `-SkipDeps` runs a rehearsal, exit codes follow the documented 0/1/2/3 contract, and a transcript is written to `~/.ragraf/logs/`.
- `install.ps1` shows AutoClaw values obtained from the product itself (`client_setup.state()`) instead of hardcoding them, and says plainly why it does not write them: AutoClaw accepts MCP servers only through its own interface, and its store belongs to the product. The Harness profile block is written for real — with a backup and a parse check.
- `docs/ru/**` refreshed from the current Russian originals; `README.ru.md` follows the current code.

### Changed
- `src/ragraf/client_setup.py`, `src/ragraf/probes.py`: the hardcoded SagaAI project path is gone; the location comes from `RAGRAF_SAGA_ROOT`, and an unset value is reported as «not found» instead of being guessed.
- `pyproject.toml`: license expression `MIT` → `PolyForm-Noncommercial-1.0.0`, matching `LICENSE` since 2026-10-15.
- `.gitignore`: the whole `/catalog/` directory is ignored — it holds `db_access.json` with a database secret, which the previous per-file rules left uncovered.
- English documentation counts brought back in line with the code (38 facade operations, 40 MCP tools); the tool list and the capability table were regenerated from the sources.

### Added
- English documentation tree (`README.md`, `docs/architecture/`, `docs/implementation/`, `docs/article/`, `docs/skills/`) — full translation of the Russian originals with doc↔code sync notes; Russian originals preserved as `README.ru.md` and `docs/ru/`.
- `ROADMAP.md` with stable improvement IDs (R-*) derived from the 2026-10 production revision.
- `docs/DEFECTS.md` — the full defect register of the revision (43 findings, `file:line` evidence).
- `CONTRIBUTING.md`, `SECURITY.md` (with an honest threat model and known-open items), issue templates (defect report, doc divergence), PR template.
- GitHub Actions CI (`ci.yml`): hygiene (syntax, BOM/CRLF, doctrine), PowerShell parser + PSScriptAnalyzer, install + 6 portable suites + synthetic-corpus smoke on Windows/Ubuntu × Python 3.13/3.14, package build with PEP 639 verification.

### Changed (installer refactor — production pass)
- `scripts/install.ps1`: concurrent stdout/stderr drain (fixes pipe deadlock); per-step timeouts with `-TimeoutScale`; free-disk-space gate (`-MinFreeGb`); Microsoft Store Python stub detection; `selftest`/`index` parsed from `--json` instead of localized text; transcript log to `~/.ragraf/logs/`; `-SummaryJson` for CI; guarded `-Force` venv removal; «venv inside repo» warning for new venvs; usage-vs-environment exit codes fixed; cross-platform activation hints. **(Defects D-01…D-12.)**
- `scripts/install-joern.ps1`: opt-in `-Download` (official GitHub release + Adoptium API) with streaming download, size sanity and **SHA-256 verification before unpacking**; disk-space gate; `JAVA_HOME`/`PATH` restored in `finally`; platform-aware launcher discovery + `--help` smoke test with timeout; PHP-frontend confirmation via `--list-languages`; documented exit codes. **(D-13…D-15.)**
- `scripts/ragraf.ps1`: interpreter resolution (`-Python` → install venv → local `.venv` → PATH), Python ≥3.13 version gate, Store-stub skip, `[IO.Path]::PathSeparator`, `PYTHONIOENCODING` save/restore. **(D-16, F-03.)**
- `scripts/PSScriptAnalyzerSettings.psd1`: shipped analyzer baseline — 0 errors / 0 warnings with four justified rule exclusions.

## [0.1.0] — 2026-10-12

First public release («RAGRAF publication: installer, README, anonymized tree», `df7c1be`).

### Added
- Core: 22 facade operations, 23 MCP tools, three SQLite stores (graph / lexvec / control), immutable revisions with an append-only drift ledger, checksum guard with auto-reindex and locking (pid-liveness aware).
- Indexing pipeline: scan → tree-sitter AST (16 languages) → name resolution → schema from migrations → optional Joern CPG → FTS5 + 384-dim vectors (`fastembed`, no torch), embedding reuse by `chunk_sha256`.
- Optional CPG layer: Joern 4.0.99 + JDK 21 integration with 12 run-verified workarounds documented (`docs/03_implementation/CPG_INTEGRATION.md` §8); honest `capability=degraded` mode.
- Entry points: `ragraf` CLI (exit-code contract 0/1/2/3), `tools/ragraf-mcp.py` (MCP stdio server), `tools/ragraf-admin.py` (loopback admin panel), `scripts/ragraf.ps1`.
- Telemetry: `usage_call` journal with per-agent/per-task statistics and savings estimates (estimates labeled).
- Installer with step-by-step verification and summary table; 10 test suites on synthetic fixtures (6 portable, 164 checks).
- Measurement artifacts: M2 rev-0012 (20 commits) and rev-0025 (8 commits) in `bench/results/`.

### Fixed (found during installation checks, before publication)
- `tools/ragraf.py` crashed after `pip install` — the file name shadowed the package (`'ragraf' is not a package`); the wrapper now strips `tools/` from `sys.path`.
- `pyproject.toml`: removed the legacy license classifier — incompatible with `license = "MIT"` under PEP 639 and broke the whole build.
- Added `ijson` to dependencies (needed by the CPG export parser) and the optional `tls` extra for `truststore`.

### Found by
- Installation-verification runs of the maintainer environment (see the release commit message for the full protocol: clean-environment install, synthetic-project init→index→search→symbol→code, 6 portable suites, syntax of 49 files, BOM/CRLF clean).

[Unreleased]: comparison is by commits; tags of earlier releases have been withdrawn from publication
[0.12.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.12.0
[0.11.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.11.0
[0.10.0]: https://github.com/paulmann/RAGRAF/releases/tag/v0.10.0
[0.4.1]: https://github.com/paulmann/RAGRAF/compare/v0.4.0...main
[0.2.0]: release withdrawn from publication, history in archive
[0.1.0]: release withdrawn from publication, history in archive
