---
name: school-exam-studio
description: >-
  Korean middle-school (priority) and high-school English exam forensics, examiner-intent profiling,
  scope-based future question prediction, and editable school-identical exam paper generation (.hwpx + .docx)
  with academy bottom footer. Use whenever the user wants to analyze past school English exams (PDF, HWP, HWPX,
  DOCX, scans), build or update a school's persistent exam DNA database, predict upcoming test questions from
  new exam scope materials, or generate editable mock exam papers, answer keys, prediction reports, or school
  analysis reports.
---

# School Exam Studio (학교별 영어 내신 기출 분석 · 출제 예측 · 시험지 자동 조판)

This skill turns raw school English exam papers and new exam-scope materials into:
1. A persistent, recency-weighted **School Examiner DNA & Layout Database (`exam_vault/`)**
2. High-precision **Upcoming Exam Predictions & Verified Variant Questions**
3. **Editable Hangul (`.hwpx`/`.hwp`) AND Word (`.docx`) files** whose physical layout mirrors the target school's actual exam paper — with the user's **academy name cleanly placed at the bottom footer**.

---

## Core Operating Principles (Non-Negotiable)

1. **First-Run Setup First**: Before doing any work, check `<skill_dir>/config.json` via `scripts/setup_env.py check`. If not configured yet, IMMEDIATELY ask the user for (a) local `exam_vault` DB directory path and (b) academy name for the bottom footer, then initialize via `scripts/setup_env.py init`. See [workflow_onboarding.md](./references/workflow_onboarding.md).
2. **Deliverable Selection Prompt**: Whenever generating outputs, ALWAYS let the user select which of the **4 deliverables** to produce (defaulting to all 4 if they want a full set) and which file formats (`.hwpx` + `.docx` both by default):
   - `[1] 학생용 실전 예상 시험지` (`.hwpx` + `.docx`, 학교 양식 100% 복제 + 맨 밑 우리학원명)
   - `[2] 강사용 정답·상세 해설지 + 출제의도 & 원문 변형 내역서` (`.hwpx` + `.docx`)
   - `[3] 시험범위 출제 예측 리포트` (`.md` + `.hwpx` + `.docx`)
   - `[4] 학교별 기출 분석 종합 보고서` (`.md` + `.hwpx` + `.docx`, 상담·설명회 활용 가능)
3. **Triple-Modal Verification (눈 + 글자 + 정보 3중 확인)**:
   - NEVER rely solely on text extraction or scripts, and NEVER rely solely on visual guessing.
   - ALWAYS inspect **EVERY page visually** (PNG via `read_file`), extract **programmatic layout/diff metadata** (`extract_layout.py`, `diff_passages.py`), AND **personally analyze every single question item** from #1 to the last subjective item.
4. **Middle School Priority + High School Full Support**: Default to middle-school English Naesin depth (대화문 Listen & Speak, 단원 핵심 문법 2개, 어법 개수 고르기, 영영풀이, 중등 서술형 6대 유형) when the school is a middle school, and full high-school CSAT/Naesin depth for high schools. See [english_taxonomy_middle_high.md](./references/english_taxonomy_middle_high.md).
5. **Mandatory 3-Gate QA (코드 + 블라인드 풀이 + 눈으로 시각 검증)**:
   - Gate 1: `scripts/validate_exam.py` MUST return `passed: true` (`error_count == 0`).
   - Gate 2: Independent Blind Solver QA checks for multiple answers, grammar bugs, weak distractors, and scope leakage.
   - Gate 3: Render BOTH `.hwpx` (must pass official XSD `xsd_validation_issues == []`) and `.docx`, run `scripts/visual_qa.py`, and **open EVERY generated PNG (and side-by-side original comparison PNG) with `read_file` to inspect visually** before delivering!
6. **Speed + Thoroughness**: Parallelize independent tool calls (visual prep + layout extraction, multi-page `read_file` reads, parallel `.hwpx` + `.docx` rendering) while never skipping a single verification gate.

---

## Mode Routing

Determine which mode(s) the user needs and read ONLY the relevant reference file(s):

| User Intent | Mode | Read Reference |
| :--- | :--- | :--- |
| First run, changing DB folder, changing academy name, checking PC setup | **Onboarding / Setup** | [workflow_onboarding.md](./references/workflow_onboarding.md) |
| Analyzing past school exam(s), building/updating school profile & layout | **Mode 1: Dissect & Profile** | [workflow_analyze.md](./references/workflow_analyze.md) + [english_taxonomy_middle_high.md](./references/english_taxonomy_middle_high.md) |
| Analyzing new exam scope to predict questions / generating exam papers & deliverables | **Mode 2: Predict & Build** | [workflow_predict_build.md](./references/workflow_predict_build.md) + [qa_checklist.md](./references/qa_checklist.md) |
| Both past exam analysis + new scope exam generation in one session | **Full E2E Pipeline** | Run Mode 1 first, update School DNA DB, then run Mode 2 |
| Checking exact JSON/YAML file contracts | **Schema Reference** | [schemas.md](./references/schemas.md) |

---

## Quick Script Command Reference

All scripts live in `<skill_dir>/scripts/`:

- **Check environment & config**:
  `python "<skill_dir>/scripts/setup_env.py" check`
- **Initialize config & Exam Vault**:
  `python "<skill_dir>/scripts/setup_env.py" init --vault "<path>" --academy "<우리학원명>" --level middle`
- **Ensure school folder structure**:
  `python "<skill_dir>/scripts/setup_env.py" ensure-school --school "<학교명>" --grade "<학년>"`
- **Render input pages to PNG (with optional scribble removal)**:
  `python "<skill_dir>/scripts/prepare_visuals.py" --input "<file>" --outdir "<dir>" --dpi 200 --clean-scribbles`
- **Extract exact layout & column-ordered text**:
  `python "<skill_dir>/scripts/extract_layout.py" --input "<file>" --out-layout "<layout.json>" --out-content "<content.json>" --level middle`
- **Diff exam passages vs originals (when originals are provided)**:
  `python "<skill_dir>/scripts/diff_passages.py" --pairs "<pairs.json>" --out "<diff.json>"`
- **Aggregate multi-exam Examiner DNA**:
  `python "<skill_dir>/scripts/aggregate_dna.py" --school-dir "<vault>/schools/<school>/<grade>"`
- **Validate exam JSON deterministically**:
  `python "<skill_dir>/scripts/validate_exam.py" --exam "<exam_paper.json>" --out "<qa_det.json>"`
- **Render editable `.hwpx` and `.docx` (modes: `exam` | `answer_key` | `prediction_report` | `school_report`)**:
  `python "<skill_dir>/scripts/render_hwpx.py" --mode exam --input "<in.json>" --layout "<layout.json>" --out "<out.hwpx>"`
  `python "<skill_dir>/scripts/render_docx.py" --mode exam --input "<in.json>" --layout "<layout.json>" --out "<out.docx>"`
- **Render Visual QA PNGs & side-by-side comparison vs original**:
  `python "<skill_dir>/scripts/visual_qa.py" --generated "<out.docx>" --outdir "<qa_dir>" --original-dir "<orig_pages_dir>"`
