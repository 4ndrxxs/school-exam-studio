# Workflow 1: Past School Exam Forensics & Examiner DNA Profiling (Mode 1)

Goal: Dissect one or more past school English exam papers using **Triple-Modal Verification (Visual + Programmatic + Deep AI Forensics)** and store structured, reusable profiles in `<vault>/schools/<school>/<grade>/`.

---

## Step 1: Prepare School Vault & Archive Raw Files
1. Run `setup_env.py ensure-school --school "<학교명>" --grade "<학년>"`.
2. Create `<school_dir>/past_exams/<exam_id>/raw/` (e.g., `2026_2학기_중간`) and copy/record the input exam file(s) and any optional original source materials.

---

## Step 2: Run Layer 1 (Visual PNGs) & Layer 2 (Programmatic Layout/Text) in Parallel
Execute BOTH scripts in parallel:
1. **Visual Page Rendering**:
   ```powershell
   python "<skill_dir>/scripts/prepare_visuals.py" --input "<exam_file>" --outdir "<exam_dir>/pages" --dpi 200 --clean-scribbles
   ```
   - Pass `--use-com` ONLY if the input is `.hwp` or `.hwpx` and Hancom Office is active/logged in (the script enforces a strict 18s timeout guard so it will never hang).
   - If the scan has student red/blue pen marks, inspect BOTH `page_00X.png` and `page_00X_clean.png`.
2. **Programmatic Layout & Content Extraction**:
   ```powershell
   python "<skill_dir>/scripts/extract_layout.py" --input "<exam_file>" --out-layout "<exam_dir>/layout_extracted.json" --out-content "<exam_dir>/extracted_content.json" --level "<middle|high>"
   ```

---

## Step 3: Mandatory Visual Inspection of EVERY Page (눈으로 직접 확인)
- Call `read_file` on **EVERY rendered PNG page** in `<exam_dir>/pages/` (parallelize in batches of 3–4 pages for speed).
- Never skip pages! Verify and record into `layout_profile.json` (refining `layout_extracted.json` where visual truth overrides or enriches script measurements):
  1. **1st-Page Header Anatomy**: Exact title wording, school name placement, subject/grade/code/duration bar, student info box (`학년/반/번호/성명`), score notice wording, single vs double bottom rule.
  2. **Grid & Density**: Paper proportions (B4 vs A4), 2-column balance, vertical divider line presence/thickness, margins, visual density & line spacing feel.
  3. **Typography & Markers**: Boldness of question numbers, point badge format (`[3.2점]` vs `(3.2점)`), whether underlined passages use `①` inside underline or before underline, `ⓐ~ⓔ` vs `(A)~(E)` conventions, dialogue speaker formatting (`G:` / `B:` / `M:` / `W:` bold vs plain), footnote `*` placement.
  4. **Boxes & Tables**: Passage border style, `<보기>` / `<조 건>` shading & title formatting, subjective answer line boxes, any charts/schedules/pictures.
  5. **Question Placement Flow**: Exact section order (e.g., Middle school: `1~6 대화문 → 7~10 어휘/영영풀이 → 11~15 문법/개수고르기 → 16~22 교과서 본문 → [서술형 1~6]`), common-passage group headers (`[18~19]`), and footer layout.
  6. Save the visually audited layout into `<school_dir>/profile/layout_profile.json` (always keeping `footer_layout.override_school_copyright_with_academy = true` and `academy_footer_template` from `config.json`).

---

## Step 4: Passage-to-Original Diff (When Originals Are Provided)
- **If original source passages (textbook/mock/handout) ARE provided**:
  1. Match each exam passage to its original source passage and build `<exam_dir>/passage_pairs.json` (`[{"item_no": "14", "original": "...", "exam": "..."}]`).
  2. Run:
     ```powershell
     python "<skill_dir>/scripts/diff_passages.py" --pairs "<exam_dir>/passage_pairs.json" --out "<exam_dir>/diff_report.json"
     ```
  3. Read `diff_report.json` and personally verify every swap, deletion, insertion, and sentence rewrite!
- **If original source passages are NOT provided**:
  - Set `exam_meta.source_originals_provided = false` and `modification_rate_pct = null`.
  - **CRITICAL ANTI-HALLUCINATION RULE**: Never fabricate or guess unseen word changes! Instead, analyze observable linguistic traits directly from the exam paper (vocabulary CEFR level, sentence syntax complexity, grammar traps, stem phrasebook, distractor mechanics, subjective conditions).

---

## Step 5: Deep AI Item-by-Item Forensics (글자로 직접 전수 분석)
Read `extracted_content.json` alongside your visual page observations and classify **EVERY SINGLE QUESTION (1번부터 마지막 서술형까지 누락 0건)** using [english_taxonomy_middle_high.md](./references/english_taxonomy_middle_high.md) and [schemas.md](./references/schemas.md):
- For every item, fill:
  - `item_no`, `is_subjective`, `points`, `group_id`
  - `source_category`, `source_ref`
  - `major_type`, `sub_type`, `cognitive_level`, `choice_language`
  - `stem_text`, `stem_template` (exact wording habit of this school's teacher!)
  - `grammar_targets` (specific grammar point(s) tested — crucial for middle-school target grammar tracking!)
  - `vocab_targets`, `distractor_types`
  - `modification_level`, `modification_rate_pct`, `modification_details` (from `diff_report.json` if originals provided)
  - `subjective_conditions` (exact condition clauses for writing items)
  - `examiner_intent`: Concrete 1–2 sentence diagnosis of **why the teacher wrote this exact item and what student error it targets**!
- Synthesize `examiner_observations`: dominant examiner persona, recurring kill-question traps, subjective rubric habits, and visual formatting habits.
- Save to `<exam_dir>/exam_analysis.json`.

---

## Step 6: Aggregate Recency-Weighted School DNA & Generate School Report
1. Run:
   ```powershell
   python "<skill_dir>/scripts/aggregate_dna.py" --school-dir "<school_dir>"
   ```
   This builds `<school_dir>/profile/examiner_dna.yaml` and `examiner_dna.json` with automatic recency weights (most recent exam weighted highest to account for teacher rotation!).
2. If deliverable `[4] 학교별 기출 분석 종합 보고서` is requested (or when building the profile):
   - Write `<school_dir>/profile/school_report.json` (structured report schema with executive summary, exam history table, structure & score breakdown, type distribution table, top grammar traps, passage modification tendency, subjective rubric habits, and tailored student prep strategy) AND `<school_dir>/profile/school_report.md`.
   - Render editable `.hwpx` and `.docx` via `render_hwpx.py --mode school_report` and `render_docx.py --mode school_report`!
   - Visually inspect rendered report PNG via `visual_qa.py` + `read_file`.
