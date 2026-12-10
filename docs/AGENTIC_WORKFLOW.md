# Agentic Buddhist Translation Workflow

**Plain-Language Specification for Classical Tibetan & Chinese Passage Translation**  
*Prepared for Kurt Keutzer in the same standalone format as `Tibetan-English Translation Instructions v4.2`. Also available as a formatted Word document: [`Agentic-Translation-Workflow.docx`](Agentic-Translation-Workflow.docx).*

> **The short version:** Instead of long multi-turn critique loops or external dictionary lookups, our pipeline makes five focused steps per passage: (1) gather surrounding Tibetan sentences and work metadata in code (0 LLM calls), (2) run a quick syntax parse only when punctuation is sparse or archaic, (3) draft three independent translations in parallel across Claude and Gemini, (4) have Claude blindly merge the three drafts against the Tibetan under strict anti-bloat rules, and (5) run a conservative clause-by-clause accuracy check wrapped in automated safety rules. On unseen Tibetan passages, this ties v4.2 on translation quality while running **3.4× faster** at **half the Gemini API cost** — making it a natural core engine to pair with v4.2's footnotes, terminology ledger, and Word formatting.

---

## How to Read This Document

| Part | What It Covers |
|---|---|
| **Part 1** | The 5-step workflow, two model tiers (Claude+Gemini vs. Gemini-only), automated safety checks, and ideas we tested and dropped |
| **Part 2** | Side-by-side comparison with Kurt's Tibetan v4.2 workflow and a proposed hybrid design |
| **Part 3** | How we benchmark — exact relationship to Gregory Forgues's BDRC method, blind spots we found, and summary results |
| **Part 4** | Where everything lives on GitHub (6-file map) |
| **Part 5** | Appendix: exact verbatim prompt templates sent to each model |

---

## Part 1. How the Workflow Works

### 1.1 Two Model Tiers

| Configuration | Models Used | Calls / Passage | Time / Passage | Gemini Cost | When to Use |
|---|---|---:|---:|---:|---|
| **Flagship Tier (Claude + Gemini)** *(`CN-Frontier-Direct`)* | Claude Opus 5.5 + Gemini 4 Argon (medium thinking) + Gemini 3.8 Flash (high thinking) | 5.0–5.2 (3.0–3.2 Claude) | ~55 s | \$0.020–\$0.022 | Scholarly translation across hard prose, debate, tantra, verse, and apparatus; ties v4.2 at 3.4× speed |
| **Fast Budget Tier (Gemini-Only)** *(`CN-Budget-Direct`)* | Gemini 4 Argon (medium) + Gemini 3.8 Flash (high) — **0 Claude calls** | 3.1–3.3 (0 Claude) | ~9 s | \$0.011–\$0.014 | High-volume general prose (+69 to +109 Elo over single-call Opus), though weaker on tantra and verse |

### 1.2 The Five Steps, in Order

Passages are split strictly at *shad* boundaries (`།` / `༎`, ~150 syllables / ~5 sentences), never breaking title blocks, mantras, or colophons:

1. **Gather Context (0 LLM calls, code):** Attach the **10 preceding** and **5 following** Tibetan sentences plus a brief header (title, author/translator, collection, genre, punctuation style). Models are told never to translate this context — only to use it for omitted subjects, pronouns, speaker turns, and quote boundaries.
2. **Conditional Syntax Parse (0–1 call, ~0.07 avg):** Runs **only** when punctuation is sparse, unpunctuated verse, or archaic Old Tibetan. Produces a concise structured note (≤1,200 chars) identifying clause breaks, up to 6 hard compounds, the speaker frame, and up to 3 ergative/negation/quote traps.
3. **Three Independent Drafts (3 parallel calls; 2 in Budget):** Claude Opus 5.5, Gemini 4 Argon, and Gemini 3.8 Flash translate independently without seeing one another's outputs. Cross-family diversity beat both 2-call self-revision (83–87%) and 3-call same-family merging (66–67%).
4. **Blind De-Calqued Synthesis (1 Claude call; Argon in Budget):** The three drafts are shuffled into anonymous `<translation_1..3>` slots and merged clause-by-clause against the Tibetan under strict anti-bloat rules (banning `[...]` glosses, filler padding, synonym doubling, and speculative Sanskrit).
5. **Source Audit + Code Safety Gate (1 Claude call + 0-call code gate; conditional in Budget):** Deterministic Python checks scan for 5 objective issues (mixed Pāli/Sanskrit or raw Wylie/IAST or stray Tibetan, unbalanced quotes, truncated mantras, dropped list counts, known calques/length outliers). Claude then audits clause-by-clause against the Tibetan, and a zero-call code gate accepts the edit only if it adds no AI chatter, adds zero new `[...]` brackets, and stays within **88%–108%** of Step 4's word count (85%–112% with non-regressing lint flags in Budget mode).

### 1.3 What We Tested and Deliberately Left Out
- **Dharmamitra MT as a 3rd witness:** Lost head-to-head across all three judge families (winning only 31%–40% of decided pairs on hard passages) while adding an extra call.
- **Automatic dictionary & name-list lookups:** Frontier models already know 89–99% of standard dictionary senses; out-of-context lookups added noise to the translator (dictionaries proved far more valuable inside the *evaluator*).
- **Unconditional medieval commentary:** Hurt average quality because later commentaries override the bare root text; helpful only for contemporaneous disciple treatises with a strict guardrail.
- **English surrounding context:** Did not outperform keeping surrounding context in the original Tibetan/Chinese.

---

## Part 2. Comparison with Kurt's Tibetan v4.2 Workflow

| Dimension | Your Tibetan v4.2 Workflow | Our 5-Step Pipeline (Flagship) |
|---|---|---|
| **Primary Output** | Publishable bilingual `.docx` with alternating Tibetan/English, Pedurma notes, translator footnotes, Term Ledger, and `⟦?⟧` marks | Clean, tight chunk-level English prose |
| **Context Used** | Outline heading + 2 preceding Tibetan chunks + running Term Ledger | 10 preceding + 5 following Tibetan sentences (bidirectional) + work metadata card |
| **Pre-Parse** | Every chunk | Only when punctuation is sparse or archaic |
| **Drafting Models** | 2 models: Claude Opus + Gemini 4 Argon (high) | 3 models in parallel: Claude Opus + Gemini 4 Argon + Gemini 3.8 Flash |
| **Synthesis & QA** | 9-category MQM resolution + Fresh Independent Reviewer (Heavy + 1-in-10) + 17 §1.12 checks | Blind shuffled de-calqued synthesis + 5 hygiene checks + conservative source audit + code safety gate |
| **Speed & Cost** | 5.1–5.5 calls (4.2–4.5 Claude) · ~164–194 s · \$0.040–\$0.047 Gemini | 5.0–5.2 calls (3.0–3.2 Claude) · **~55–57 s (3.4× faster)** · \$0.020–\$0.022 Gemini |
| **Observed Quality** | Statistical tie on 3-family Elo; slight edge on debate & esoteric tantra | Statistical tie on 3-family Elo; 7–9% tighter, less calqued prose |

**Natural Hybrid:** Keep v4.2's document scaffolding (Term Ledger, Pedurma footnotes, Fresh Reviewer on Heavy chunks, bilingual Word exporter, 17 checks) while upgrading the per-chunk translation core to our 5-step bidirectional + 3-way blind synthesis engine.

---

## Part 3. Benchmarking & Building on Gregory Forgues's BDRC Method

We ported Gregory Forgues's exact published v1 production judge (`GregoryForgues/benchmark_Tib_Eng_v.1`; his v1.1 site publishes charts/data without code or prompts) directly into our harness as a baseline. When we stress-tested it against **54 planted Tibetan translation errors** spanning all 9 v4.2 categories plus 54 harmless paraphrases (~15,200 validation judgments), we uncovered three blind spots in the legacy prompt:
1. **Mantra/Sanskrit & prompt-injection misses:** Missed 67%–83% of Sanskrit/IAST/mantra corruptions (17% Claude, 33% Gemini/OpenAI) and failed >54% of prompt-injection traps under Claude and OpenAI.
2. **Score compression:** Endpoint-only (0/100) anchors bunched top scores tightly; zero-thinking Flash put 81.5% ≥ 95 and ranked Dharmamitra MT above Claude Opus.
3. **Own-family judge bias:** Claude and Gemini favored their own model family by +5 to +21 percentage points; adding neutral OpenAI GPT-5.4 (medium reasoning) exposed this bias cleanly.

Our evaluation suite builds directly on Forgues's BDRC MQM framework while fixing all three:
- **Hardened BDRC Rubric (`strict-bdrc-v2`):** Calibrated severity bands + Tibetan criteria + 100% injection resistance (**87%–91%** trap detection).
- **Dictionary-Backed Judge (`evidence-armed-judge`):** Armed offline (0 extra LLM calls) with a 238,000-entry Tibetan lexicon, 61,700 Sanskrit equivalents, and 49 doctrinal false friends (**85%–94%** trap detection).
- **Clause-by-Clause Error Counter (`atomic-clause-mqm`):** Shad-segmented clause auditing (`2.3–2.7×` wider score spread).
- **3-Family Head-to-Head Elo (`pair-choice-noref`):** Both-order anonymized pairwise comparison across Claude Opus, Gemini 4 Argon, and neutral OpenAI GPT-5.4 (**98.8% / 160/162, 0 wrong verdicts** on the 54 traps) — alongside legacy Forgues `bdrc` for comparability.

### Headline Results Across Three Unseen Test Sets (27,999 Live Judgments)

| Test Set (Work-Disjoint) | Dharmamitra MT | Single-Call Argon | Single-Call Opus | Gemini-Only Pipeline | Your v4.2 Workflow | Our 5-Step Flagship |
|---|---:|---:|---:|---:|---:|---:|
| **Hard Unseen Derge** (`bo-hard-v1`, n=60) | 1326 Elo *(18 maj)* | 1438 Elo *(7 maj)* | 1499 Elo *(3 maj)* | 1567 Elo *(12 maj)* | 1578 Elo *(2 maj)* | **1590 Elo** *(3 maj)* |
| **General Unseen Derge** (`bo-gen-v1-core64`, n=64) | 1349 Elo *(21 maj)* | 1376 Elo *(17 maj)* | 1496 Elo *(1 maj)* | 1585 Elo *(6 maj)* | **1608 Elo** *(2 maj)* | 1587 Elo *(5 maj)* |
| **Published-Reference MITRA-bo** (`mitra-bo-wd`, n=64) | 1321 Elo *(12 maj)* | 1375 Elo *(13 maj)* | 1458 Elo *(6 maj)* | 1568 Elo *(7 maj)* | **1649 Elo** *(2 maj)* | 1630 Elo *(1 maj)* |

**Two Caveats:** (1) All numbers are automated; blind specialist human review by Tibetologists is our next gate. (2) Both sealed unseen sets are currently 100% Derge Kangyur/Tengyur (+ Pedurma apparatus); broadening to indigenous Tibetan genres (*gsung 'bum*, *rnam thar*, *chos 'byung*, *mgur*, native treatises) is our next corpus priority.

---

## Part 4. Six-File GitHub Map

1. **This readable workflow guide:** [`docs/Agentic-Translation-Workflow.docx`](Agentic-Translation-Workflow.docx) · [`docs/AGENTIC_WORKFLOW.md`](AGENTIC_WORKFLOW.md)
2. **Full benchmark tables:** [`translation/experiments/T02-tibetan-benchmark/RESULTS.md`](../translation/experiments/T02-tibetan-benchmark/RESULTS.md)
3. **Judge validation vs. Forgues's BDRC prompt:** [`translation/experiments/T01-eval-validation/RESULTS.md`](../translation/experiments/T01-eval-validation/RESULTS.md)
4. **Full-document v4.2 Word output example (`D1149`):** [`2026-12-01-04.10AM-D1149-showcase-bo-en.docx`](../translation/experiments/T02-tibetan-benchmark/runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx)
5. **5-step pipeline code & prompts:** [`pipeline/src/tibetan_workflow/translate/chinese_direct.py`](../pipeline/src/tibetan_workflow/translate/chinese_direct.py)
6. **Faithful v4.2 pipeline & `.docx` exporter:** [`pipeline/src/tibetan_workflow/translate/v42_pipeline.py`](../pipeline/src/tibetan_workflow/translate/v42_pipeline.py) · [`pipeline/src/tibetan_workflow/export/docx_v42.py`](../pipeline/src/tibetan_workflow/export/docx_v42.py)

---

## Part 5 (Appendix). Verbatim Prompt Templates

Exact prompts executed by [`chinese_direct.py`](../pipeline/src/tibetan_workflow/translate/chinese_direct.py):

### Step 2 — Conditional Syntax Pre-Parse (`SYNTAX_PARSE_BO`)
**System role:** You are a philologist of Classical and Old Tibetan Buddhist texts. Analyse only hard syntactic, shad-punctuation, case-particle, and compound-segmentation traps for a translator. Do not translate into prose. Return only valid JSON.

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

### Step 3 — Independent Translation Draft (`E23_BO_DRAFT`)
**System role:** You are an expert translator of Classical Tibetan (Buddhist) texts into accurate, idiomatic scholarly English. Return only the English translation text.

```text
The material in <context> is orientation only—do NOT translate <work_metadata>, <preceding_source>, or <following_source>. Use <preceding_source> and <following_source> to resolve coreference, ellipsis, speaker turns, and clause/quote boundaries. Translate ONLY <source> into accurate, idiomatic scholarly English matching the work's Buddhist tradition. Do not add commentary or mention being an AI. Return only the English translation text.

{context}

<source>
{src}
</source>
```

### Step 4 — Blind Synthesis & De-Calquing (`GUIDED_INTEGRATE_BO_V2`)
**System role:** You are an expert translator of Classical Tibetan Buddhist texts into English.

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

### Step 5 — Conservative Clause-by-Clause Source Audit (`REVISE_BO_V2`)
**System role:** You are an expert philologist and scholarly editor of Classical Tibetan (Buddhist) translations into English. Perform a conservative, clause-by-clause source-accuracy audit while preserving concise, natural scholarly English. Return only the English translation text.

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

### Optional Guardrail — Contemporaneous Commentary (`E23_BO_COMMENTARY_GUARDRAIL`)
```text
Use <commentary_exegesis> ONLY to disambiguate the meaning, omitted subjects, doctrinal terms, syntax, and quotation boundaries of <source>. Translate ONLY <source> itself—NEVER insert commentarial explanations, scholastic subdivisions, or claims absent from <source>.
```
