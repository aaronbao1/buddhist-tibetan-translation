# Agentic Buddhist Translation Workflow (Tibetan & Chinese)

**Production Specification for `CN-Frontier-Direct` & `CN-Budget-Direct`**  
*Prepared for Kurt Keutzer in the same standalone structure as `Tibetan-English Translation Instructions v4.2`. Also available as a pretty-printed Word document: [`Agentic-Translation-Workflow.docx`](Agentic-Translation-Workflow.docx).*

---

## How to Use This Document

| Part | What It Covers |
|---|---|
| **Part 1** | Standing architecture: the 5-step chunk pipeline, two model tiers, bidirectional source context, and zero-call deterministic guards |
| **Part 2** | Verbatim prompt templates (exact strings executed by `chinese_direct.py`) |
| **Part 3** | Side-by-side comparison with Kurt's Tibetan v4.2 workflow + proposed hybrid architecture |
| **Part 4** | Benchmarking & exact relationship to Gregory Forgues's BDRC judge + T01/T02 summary |
| **Part 5** | 6-file quick navigation map for the repository |

---

## Part 1. Standing Architecture & Workflow Rules

### 1.1 Two Production Tiers

| Tier | Models Used | Calls / Chunk | Latency / Chunk | Gemini API Cost | Best Use Case |
|---|---|---:|---:|---:|---|
| **`CN-Frontier-Direct`** *(Flagship)* | Claude Opus 5.5 + Gemini 4 Argon `@medium` + Gemini 3.8 Flash `@high` | 5.0–5.2 (3.0–3.2 Opus) | ~55–57 s | \$0.020–\$0.022 | Maximum accuracy across hard prose, debate, tantra, verse, and apparatus; ties v4.2 quality at 3.4× speed |
| **`CN-Budget-Direct`** *(0 Opus)* | Gemini 4 Argon `@medium` + Gemini 3.8 Flash `@high` (**0 Opus calls**) | 3.1–3.3 (0 Opus) | ~8–10 s | \$0.011–\$0.014 | High-volume general prose; beats single-call Opus by +69 to +109 Elo, though weaker on esoteric tantra/verse |

Every component below survived controlled ablations on sealed unseen texts. Candidate steps that proved neutral or negative — external dictionary lookups, DILA name lists, Dharmamitra MT as a 3rd witness, unconditional medieval commentaries, and English-translated surrounding context — were removed.

### 1.2 Context Assembly & Chunking (0 LLM Calls)
- **Shad-safe chunking:** Break only at *shad* (`།` / `༎`) boundaries (~150 syllables / ~5 sentences); never split title blocks (`རྒྱ་གར་སྐད་དུ། … བོད་སྐད་དུ། …`), mantras, or colophons.
- **Bidirectional source context:** Provide up to **10 preceding** (`<preceding_source>`) and **5 following** (`<following_source>`) sentences in the original Tibetan/Chinese — never English translations.
- **Metadata card (`<work_metadata>`):** Title, author/translator, collection/school, genre/stratum, and punctuation regime (`standard_shad` vs. `sparse_archaic` / `unpunctuated_verse` / `archaic_old_tibetan`).

### 1.3 The 5-Step Pipeline

```text
Classical Tibetan Chunk
  │
  ├─► Step 1 (0 calls, code): Bidirectional Source Context + <work_metadata> Card
  │     10 preceding + 5 following Tibetan sentences + punctuation-regime detection
  │
  ├─► Step 2 (+0.00–0.17 avg calls): Conditional Sparse/Archaic Syntax Pre-Parse (JSON)
  │     Fires ONLY when punctuation is sparse_archaic / unpunctuated_verse / archaic_old_tibetan
  │
  ├─► Step 3 (3 calls parallel; 2 in Budget): Cross-Family Independent Drafting
  │     Frontier: Claude Opus 5.5 + Gemini 4 Argon @medium + Gemini 3.8 Flash @high
  │     Budget:   Gemini 4 Argon @medium + Gemini 3.8 Flash @high (0 Opus)
  │
  ├─► Step 4 (1 call): Anonymized Guided De-Calqued Fusion (Opus / Argon)
  │     Shuffled <translation_1..N> fused against <source> under 5 philological & strict anti-bloat rules
  │
  └─► Step 5 (1 call + 0-call code guard): Conservative Source-Audit & Deterministic Guard
        5-rule zero-call linter → clause-by-clause audit → deterministic non-regression guard
        (Unconditional in Frontier; fires conditionally in Budget only on lint/collapse/chrF<45)
```

### 1.4 Zero-Call Deterministic Linter (5 Rules)
1. **`mixed_script`**: Flags mixed Pāli + Sanskrit forms in one chunk, mixed raw Wylie + IAST diacritics in running English, or stray untranslated Tibetan Unicode (`U+0F00–U+0FFF`).
2. **`unbalanced_quotes`**: Flags odd straight double quotes or mismatched/inverted curly quotes (`“` / `”`).
3. **`mantra_drop`**: Flags ellipses (`...` / `…`) inserted inside esoteric/mantra/dhāraṇī passages when absent from the source.
4. **`list_cardinality_mismatch`**: Checks Tibetan enumerated lists (`གསུམ`–`བཅུ` + group marker) against English count words.
5. **`calque_or_contract`**: Flags empty/refusal chatter, recurring literal calques (*"bodies of consciousness"*, *"gone to thusness"*, *"equal and immediate condition"*, *"awaken to or know"*), or extreme length outliers (`word_ratio < 0.75` or `> 1.35`).

### 1.5 Zero-Call Deterministic Safety Guards
- **Frontier (`deterministic_revise_guard`):** Accepts Step 5 only if output is valid prose (no AI chatter), word ratio vs. fused draft is within **`[0.88, 1.08]`**, and **zero new `[...]` brackets** are introduced. Otherwise falls back to Step 4.
- **Budget (`deterministic_argon_guard`):** Fires Step 5 only on non-translation, syllable-calibrated coverage collapse (`words/syllable < 0.30` prose or `< 0.22` esoteric; `chars/syllable < 1.50`; `sentence_ratio < 0.35`), anomalous word ratio outside `[0.80, 1.22]`, any lint flag, or low inter-draft `chrF++ < 45`. Accepts repair only within word ratio `[0.85, 1.12]` with non-regressing lint flags and automatic healthiest-draft fallback if fusion collapsed.

---

## Part 2. Verbatim Prompt Templates

Exact templates from [`pipeline/src/tibetan_workflow/translate/chinese_direct.py`](../pipeline/src/tibetan_workflow/translate/chinese_direct.py):

### 2.1 Step 3 — Cross-Family Independent Draft (`E23_BO_DRAFT`)
**System:**
> You are an expert translator of Classical Tibetan (Buddhist) texts into accurate, idiomatic scholarly English. Return only the English translation text.

**User:**
```text
The material in <context> is orientation only—do NOT translate <work_metadata>, <preceding_source>, or <following_source>. Use <preceding_source> and <following_source> to resolve coreference, ellipsis, speaker turns, and clause/quote boundaries. Translate ONLY <source> into accurate, idiomatic scholarly English matching the work's Buddhist tradition. Do not add commentary or mention being an AI. Return only the English translation text.

{context}

<source>
{src}
</source>
```

### 2.2 Step 2 — Conditional Sparse/Archaic Syntax Pre-Parse (`SYNTAX_PARSE_BO`)
**System:**
> You are a philologist of Classical and Old Tibetan Buddhist texts. Analyse only hard syntactic, shad-punctuation, case-particle, and compound-segmentation traps for a translator. Do not translate into prose. Return only valid JSON.

**User:**
```text
Analyse ONLY the hard syntactic/segmentation points of <source> (using <work_metadata>, <preceding_source>, and <following_source>). Do NOT translate into English prose.

Return JSON with exactly these keys:
- "repunctuated_src": source with clarified clause breaks if punctuation is sparse/archaic or verse breaks obscure syntax, else ""
- "hard_compounds": up to 6 entries [{{"bo": "...", "parse": "compound/particle split + exact technical grammatical role/sense (<= 18 words)"}}]
- "discourse_frame": 1-sentence speaker/objection-reply/quotation/commentary frame & active omitted subject ("" if obvious)
- "traps": up to 3 concrete ergative/negation-scope/quotation-boundary traps (list of short strings)

{context}

<source>
{src}
</source>
```

### 2.3 Step 4 — Anonymized Guided De-Calqued Fusion (`GUIDED_INTEGRATE_BO_V2`)
**System:**
> You are an expert translator of Classical Tibetan Buddhist texts into English.

**User:**
```text
Below are a Classical Tibetan source chunk, its metadata/context, and {n} anonymized English draft translations in no particular order.

Compare the drafts clause by clause against <source> (using <work_metadata>, <preceding_source>, and <following_source> for orientation only—never translate them). Treat every draft as equally fallible. Synthesize one tight, accurate, idiomatic scholarly English translation checking every clause for:
1. Technical & doctrinal precision: use standard scholarly Buddhist English appropriate to the tradition in <work_metadata> (e.g., distinguish བྱམས་པ loving-kindness vs སྙིང་རྗེ compassion, རྣམ་ཤེས consciousness vs ཡེ་ཤེས wisdom, ཆོས phenomenon/dharma, ཕུང་པོ aggregate, འདུ་བྱེད conditioning factor; if Punctuation is sparse_archaic or unpunctuated_verse, verify clause breaks directly from Tibetan grammar rather than trusting punctuation blindly).
2. Syntax, ergative & negation scope: verify ergative/case relations (གིས/ཀྱིས/གྱིས/ལ/ལས), negation/double-negation scope (མི/མ/མེད/མིན), causal/concessive connectives, omitted subjects, and quotation/objector turns (ཞེས/ཞེ་ན) directly from the Tibetan.
3. Concise, de-calqued scholarly English (STRICT anti-bloat): write fluent, idiomatic academic English—eliminate wooden Tibetan calques (e.g., render རྣམ་ཤེས་ཚོགས་དྲུག as "six classes of consciousness", not "six bodies of consciousness"; avoid mechanical participial chains). Keep output length tightly matched to the concise drafts (target word ratio <= 1.01). STRICTLY BAN: (a) bracketed [...] interpolations or glosses not present in <source>, (b) connective padding ("So", "These are:", "nothing but", "whatever ... there may be"), (c) redundant synonym doubling (render each Tibetan term concisely once), and (d) speculative Sanskrit reconstructions of uncertain names—translate or give Tibetan phonetically when uncertain.
4. Names, mantras & script uniformity: use ONE consistent Romanization system throughout the chunk (standard Sanskrit IAST with diacritics for secure Indic terms/names/mantras; phonetic Tibetan for Tibetan names—never mix Sanskrit and Pāli forms, or mix raw Wylie with IAST in running English). Never truncate mantras or dhāraṇīs with ellipses.
5. Boundaries, quotes, verse & completeness: preserve every clause and numeral without omission or duplication; keep speaker/honorific distinctions clear (e.g., བཀའ་སྩལ vs སྨྲས); preserve metrical verse line breaks; ensure all quotation marks are balanced within the chunk.

Resolve every disagreement directly from the Tibetan (synthesizing a fresh accurate reading if no draft gets it right).{specialist_note} Return only the English translation text.

{context}

<source>
{src}
</source>{specialist_blocks}

{drafts}
```

### 2.4 Step 5 — Conservative Source-Audit (`REVISE_BO_V2`)
**System:**
> You are an expert philologist and scholarly editor of Classical Tibetan (Buddhist) translations into English. Perform a conservative, clause-by-clause source-accuracy audit while preserving concise, natural scholarly English. Return only the English translation text.

**User:**
```text
Below are a Classical Tibetan source chunk, its orientation context, a draft English translation, and automated <lint_flags> (if any).

Check EVERY clause of <draft> directly against <source> (using <work_metadata>, <preceding_source>, and <following_source> for orientation only—never translate them):
1. Fix any error in meaning, ergative/case syntax, negation/causal scope, quotation/objector boundary, omitted subject, or tradition-specific Buddhist terminology.
2. Fix any omission of a source clause/numeral AND strip any unwarranted addition, bracketed [...] interpolation, connective padding ("So", "These are:", "nothing but"), redundant synonym doubling, or speculative Sanskrit reconstruction not directly warranted by <source>.
3. Fix any valid issue in <lint_flags> (script uniformity, quote balance, mantra fidelity, list cardinality, verified calques).
4. Preserve fluent, natural, concise scholarly English—do NOT introduce stiff Tibetan-to-English calques or bloat word count. Where a clause is already accurate, concise, and natural, keep it unchanged.

Do not add commentary or glosses, and do not explain your choices. Return only the English translation text.

{context}

<source>
{src}
</source>

<draft>
{draft}
</draft>

<lint_flags>
{lint_block}
</lint_flags>
```

### 2.5 Optional Commentary Guardrail (`E23_BO_COMMENTARY_GUARDRAIL`)
```text
Use <commentary_exegesis> ONLY to disambiguate the meaning, omitted subjects, doctrinal terms, syntax, and quotation boundaries of <source>. Translate ONLY <source> itself—NEVER insert commentarial explanations, scholastic subdivisions, or claims absent from <source>.
```

---

## Part 3. Side-by-Side Comparison with Tibetan v4.2

| Dimension | Kurt's Tibetan v4.2 (Arm B) | Our Agentic Pipeline (Arm C: `CN-Frontier-Direct`) |
|---|---|---|
| **Deliverable** | Publishable alternating Tibetan/English `.docx`, Pedurma notes, translator footnotes, `TermLedger`, `⟦?⟧` marks | Clean chunk-level scholarly English prose |
| **Context** | Outline heading + 2 preceding Tibetan chunks + running `TermLedger` | 10 preceding + 5 following Tibetan sentences + `<work_metadata>` |
| **Pre-Parse** | Every chunk | Conditional JSON parse on sparse/archaic punctuation only |
| **Witnesses** | 2-way: Opus + Gemini 4 Argon `@high` *(Dharmamitra 3rd witness ablated negative)* | 3-way parallel: Opus 5.5 + Argon `@medium` + Flash `@high` |
| **Merge / QA** | 9-category MQM divergence resolution + effort-tiered Fresh Reviewer + 17 §1.12 checks | Anonymized anti-bloat fusion + 5-rule linter + conservative audit + deterministic guard |
| **Speed & Cost** | 5.1–5.5 calls (4.2–4.5 Opus) · **164–194 s/chunk** · \$0.040–\$0.047 Gemini | 5.0–5.2 calls (3.0–3.2 Opus) · **55–57 s/chunk (3.4× faster)** · \$0.020–\$0.022 Gemini |
| **T02 3-Family Elo** | Hard **1578** · General **1608** · Ref-backed **1649** *(slight edge on debate/tantra)* | Hard **1590** · General **1587** · Ref-backed **1630** *(sweeps Opus pointwise; 7–9% tighter prose)* |

**Natural Hybrid:** Keep v4.2's document scaffolding (`TermLedger`, Pedurma footnotes, Fresh Reviewer on Heavy chunks, OOXML `.docx` exporter, 17 §1.12 checks) while upgrading the per-chunk translation engine to `CN-Frontier-Direct`'s bidirectional context, 3-way anonymized de-calqued fusion, and deterministic guard.

---

## Part 4. Benchmarking & Relation to Gregory Forgues's BDRC Method

We ported Gregory Forgues's exact public v1 production judge (`lotsawa_benchmark_gemini_mqm_judge.v1`; his v1.1 repo publishes charts/data without code or prompts) into `eval/src/bdrc_eval` (`bdrc`). Stress-testing it on **54 planted Tibetan errors** across all 9 v4.2 MQM categories (`T01-eval-validation`, ~15,200 judgments) revealed three gaps in the legacy prompt:
1. Missed **67%–83%** of Sanskrit/IAST/mantra corruptions (`17%` Opus, `33%` Argon/GPT-5.4) and fell for **>54%** of prompt injections on Opus/GPT-5.4.
2. Score ceiling saturation (0-think Flash put `81.5% >= 95` and ranked Dharmamitra above Opus).
3. Own-family judge inflation (`+15–21 pp` without a neutral 3rd judge).

Our judge stack builds directly on Forgues's BDRC MQM rubric while curing all three:
- **`strict-bdrc-v2`** (calibrated severity anchors + 100% injection resistance),
- **`evidence-armed-judge`** (offline 238k-entry `lexicon.sqlite` + 61.7k Sanskrit equivalents + 49 false friends → **85–94%** trap recall),
- **`atomic-clause-mqm`** (shad-segmented clause MQM, `2.3–2.7×` wider range),
- **`pair-choice-noref` 3-Family Elo** (`Opus 5.5` + `Argon 4 @medium` + neutral `GPT-5.4 @medium` → **98.8% / 160/162, 0 wrong** on the 54 traps), alongside legacy Forgues `bdrc` for comparability.

**Open Caveats:** (1) Automated judges only — blind specialist human review by Tibetologists is our next gate. (2) `bo-gen-v1` and `bo-hard-v1` are 100% Derge Kangyur/Tengyur (+ Pedurma apparatus); expanding to indigenous Tibetan genres (*gsung 'bum*, *rnam thar*, *chos 'byung*, *mgur*, native treatises) is our next corpus priority.

---

## Part 5. Six-File Quick Navigation Map

1. **This workflow spec:** [`docs/Agentic-Translation-Workflow.docx`](Agentic-Translation-Workflow.docx) · [`docs/AGENTIC_WORKFLOW.md`](AGENTIC_WORKFLOW.md)
2. **Full benchmark results (`T02`):** [`translation/experiments/T02-tibetan-benchmark/RESULTS.md`](../translation/experiments/T02-tibetan-benchmark/RESULTS.md)
3. **Judge validation vs. Forgues BDRC (`T01`):** [`translation/experiments/T01-eval-validation/RESULTS.md`](../translation/experiments/T01-eval-validation/RESULTS.md)
4. **Full-document v4.2 bilingual `.docx` showcase (`D1149`):** [`2026-12-01-04.10AM-D1149-showcase-bo-en.docx`](../translation/experiments/T02-tibetan-benchmark/runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx)
5. **Arm C pipeline & prompts:** [`pipeline/src/tibetan_workflow/translate/chinese_direct.py`](../pipeline/src/tibetan_workflow/translate/chinese_direct.py)
6. **Arm B faithful v4.2 & `.docx` exporter:** [`pipeline/src/tibetan_workflow/translate/v42_pipeline.py`](../pipeline/src/tibetan_workflow/translate/v42_pipeline.py) · [`pipeline/src/tibetan_workflow/export/docx_v42.py`](../pipeline/src/tibetan_workflow/export/docx_v42.py)
