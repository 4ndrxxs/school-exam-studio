# Workflow 2: Scope Ingestion, Future Question Prediction & Exam Paper Generation (Mode 2)

Goal: Take new exam scope materials of ANY format, cross-reference them with the school's `examiner_dna.yaml` & `layout_profile.json`, predict high-probability upcoming exam questions, generate QA-verified items, and produce editable `.hwpx` + `.docx` files visually verified against the actual school layout.

---

## Step 1: Confirm Deliverable Selection & Load School Profile
1. Confirm which of the **4 deliverables** and which formats (`.hwpx`, `.docx`, or both) the user selected.
2. Read `<school_dir>/profile/examiner_dna.yaml`, `<school_dir>/profile/layout_profile.json`, and `<skill_dir>/config.json` (especially `academy_name` for the bottom footer!).
   - If the user has not yet analyzed a past exam for this school, either ask for a past exam first OR explicitly confirm using the middle/high default baseline (`default_layout_middle_b4.json` / `default_layout_high_b4.json`).

---

## Step 2: Comprehensive Multi-Format Scope Ingestion (모든 유형의 시험범위 자료 처리)
The upcoming exam scope may arrive in ANY combination of files and formats:
- Textbook lessons (`교과서 본문`, `Listen & Speak 대화문`, `Language Focus 핵심 문법 2개`, `Think & Write`, `After You Read`)
- Mock exams (`모의고사 PDF/HWP/TXT`), Supplementary books (`부교재`), School handouts (`유인물/학습지`)
- **Teacher board/handwritten lecture notes photos or scanned PDFs** (`선생님 필기/프린트` — goldmine for exam hints!)
- Vocabulary lists / English-English definition sheets (`단어장/영영풀이`)

**Ingestion Protocol**:
1. For every PDF/DOCX/HWPX/HWP/Image in the scope folder:
   - Run `prepare_visuals.py` to convert pages to PNGs AND `extract_layout.py` (or text read) to extract text.
   - **Visually inspect** scanned pages, teacher notes, highlighted/starred items, tables, and dialogues using `read_file`!
2. Organize all ingested scope items into a clean inventory (`<gen_dir>/scope_inventory.json`):
   - `dialogues`: all conversation scripts & target communicative functions
   - `target_grammars`: exact target grammar rules & textbook/handout example sentences (especially critical for middle school!)
   - `vocabulary`: key words, idioms, multi-meaning words, and English-English definitions
   - `reading_passages`: every passage/section with exact original text preserved verbatim
   - `teacher_emphasis`: any underlined/starred/repeated points noticed in teacher notes/handouts (give these **highest prediction priority**!)

---

## Step 3: Predictive Mapping — Deliverable `[3] 시험범위 출제 예측 리포트`
Cross-match every unit in `scope_inventory.json` against `examiner_dna.yaml`:
1. Score each dialogue, grammar rule, vocabulary set, and reading passage for **predicted exam probability (상/중/하)** and **most likely question types** based on this school's exact DNA:
   - *Middle school example*: Map Lesson 6~7 target grammars directly to the school's favorite **"어법 개수 고르기(A~E)"** and **"조건 영작 / 문장 전환 서술형"**; map key dialogue expressions to **빈칸 응답 / 대화 흐름 / 내용 일치**; identify top 5–8 **서술형 1순위 핵심 문장** containing target grammar + high syntactic value; identify top **영영풀이/다의어 후보 어휘**.
   - *High school example*: Identify which mock/supplementary passages have logical turns (ideal for **문장 삽입/글의 순서**), abstract topic sentences (ideal for **빈칸 추론/요약문 완성/함축의미**), dense syntax (ideal for **어법/조건 영작**), and contrasting lexical pairs (ideal for **어휘 패러프레이징**).
2. Save `<gen_dir>/prediction_report.json` and `<gen_dir>/prediction_report.md`.
3. If Deliverable `[3]` was selected, render editable `.hwpx` and `.docx` via `render_hwpx.py --mode prediction_report` and `render_docx.py --mode prediction_report`.
4. **Checkpoint**: In semi-auto mode (when user didn't explicitly ask for one-shot auto), briefly show the top predicted blueprint summary or proceed smoothly if the user requested immediate full generation.

---

## Step 4: Exam Blueprint & High-Fidelity Item Generation
1. Design `<gen_dir>/exam_blueprint.json` matching `examiner_dna.yaml`:
   - Exact total item count, objective/subjective split, exact 100-point (or school-specific) point allocation per item
   - Exact source ratio (dialogue / grammar / vocab / textbook reading / mock / handout)
   - Exact question number sequence (e.g., Middle school: dialogue first → vocab/grammar → reading → subjective at end)
   - Exact recurring Korean stem phrasings from `stem_phrasebook`
2. Draft every single question into `<gen_dir>/exam_paper.json` following [schemas.md](./references/schemas.md):
   - **Strict Scope Fidelity**: Every passage, dialogue, grammar target, and vocabulary item MUST come strictly from `scope_inventory.json` (plus school-DNA-calibrated external grammar examples ONLY when `examiner_dna.yaml` shows this school uses external grammar sentences!).
   - **Authentic Passage Modification**: Match the school's measured modification rate & tricks (e.g., synonym swaps, syntactic shifts, inserted distractors — never over-rewrite a low-modification middle school passage, and never leave a high-modification high school passage untouched!).
   - **Rich Inline Formatting**: Use `**bold**`, `__underline__`, `*italic*`, `^^*^^` cleanly so HWPX and DOCX render crisp underlines on `①~⑤`, bold speakers in dialogues, and crisp footnotes.
   - **Mandatory Metadata**: Set `meta.academy_name` from `config.json` (NEVER empty!), and populate `source_ref`, `examiner_intent`, `modification_note`, `explanation`, `wrong_choice_analysis`, and `writing_constraints` (for every subjective writing item!) so the deterministic validator and Answer Key are 100% complete.

---

## Step 5: Mandatory 3-Gate Quality Assurance (철저한 검증)
Follow [qa_checklist.md](./references/qa_checklist.md) completely — DO NOT SKIP ANY GATE:

### Gate 1 — Deterministic Code Validation
```powershell
python "<skill_dir>/scripts/validate_exam.py" --exam "<gen_dir>/exam_paper.json" --out "<gen_dir>/qa_deterministic.json"
```
- Must pass with `"passed": true` and `"error_count": 0`.
- Fix ANY error (total points mismatch, exact word count off by 1, missing word bank token, missing `①~⑤` marker, duplicate choice) and re-run until 0 errors!

### Gate 2 — Independent Blind Solver & Critic QA
- Launch a `self` subagent (Role: `"Blind Exam QA Solver"`) — OR run a strict blind-solving pass for small exams (<10 items) — passing ONLY the questions (WITHOUT `answer`, `answer_index`, or `explanation`).
- The Blind Solver must independently solve EVERY question, flag ANY ambiguity, multiple-answer risk, grammar flaw, awkward English, weak distractor, or unstated condition.
- Compare Blind Solver answers against `exam_paper.json`. Fix EVERY single flagged item and re-run Gate 1 (`validate_exam.py`)!

### Gate 3 — Dual Rendering (HWPX + DOCX) & Mandatory Visual PNG Inspection
1. Render selected deliverables in parallel:
   - **Deliverable `[1]` Student Exam Paper**:
     - `render_hwpx.py --mode exam` → verify `xsd_validation_issues == []`!
     - `render_docx.py --mode exam`
   - **Deliverable `[2]` Teacher Answer Key + Intent/Modification Report**:
     - `render_hwpx.py --mode answer_key` → verify `xsd_validation_issues == []`!
     - `render_docx.py --mode answer_key`
   - (Deliverables `[3]` and `[4]` rendered in their respective steps with the same `.hwpx` + `.docx` dual pipeline.)
2. Run Visual QA rendering:
   ```powershell
   python "<skill_dir>/scripts/visual_qa.py" --generated "<exam.docx>" --outdir "<gen_dir>/visual_qa" --original-dir "<latest_past_exam>/pages"
   ```
   - Also attempt `--use-com` on `.hwpx` if Hangul COM is active on the PC; if COM times out, rely on XSD validation (`issues == []`) + DOCX LibreOffice PNG inspection (same `layout_profile.json` geometry).
3. **Open EVERY generated page PNG and EVERY `side_by_side/compare_XXX.png` with `read_file` and inspect with your own eyes!**
   - Check the Visual QA Rubric in [qa_checklist.md](./references/qa_checklist.md):
     - Header proportions & alignment match the original school paper
     - 2-column grid + center divider line clean, no awkward splits/tears/overflows
     - Underlines, bolding, boxes, tables, choice alignment crisp
     - **Bottom footer cleanly displays `우리학원명` + page numbers on every page with zero clipping!**
   - If ANY visual flaw appears, adjust `layout_profile.json` spacing/margins or `exam_paper.json` box/choice column flags, re-render, and re-verify visually until every page passes cleanly!

---

## Step 6: Save QA Report & Deliver Clean Links
Save `<gen_dir>/qa_report.md` documenting Gate 1, Gate 2, and Gate 3 verification results, then present clickable file links to all generated `.hwpx`, `.docx`, and `.md` deliverables.
