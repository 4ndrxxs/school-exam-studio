# 3-Gate Quality Assurance Rubric (`school-exam-studio`)

Every generated exam paper MUST pass ALL THREE GATES before delivery. Never deliver an unverified exam.

---

## Gate 1: Deterministic Python QA (`scripts/validate_exam.py`)
Run `validate_exam.py --exam exam_paper.json` and require `"passed": true` (`error_count == 0`):
- [ ] `meta.academy_name` is non-empty (ensuring bottom footer branding on every page)
- [ ] Sum of all item points equals `meta.total_points` (tolerance ≤ 0.05)
- [ ] Zero duplicate or missing question numbers
- [ ] Every objective item has exactly 5 non-empty, distinct choices and valid matching `answer` / `answer_index`
- [ ] Every `밑줄 친 ①~⑤` or `ⓐ~ⓔ` stem actually contains all 5 markers in its passage/box
- [ ] Every subjective writing item with `writing_constraints` passes **exact English word count** (`exact_word_count`, `min`, `max`) and **word bank completeness** checks
- [ ] Choice answer distribution (`①~⑤`) is reasonably balanced (no single option > 45%)

---

## Gate 2: Adversarial Blind Solver & Critic QA
For exams with 10+ items, invoke a `self` subagent (Role: `"Blind Exam QA Solver"`) given ONLY the student-facing questions (stripped of `answer`, `answer_index`, `explanation`). For smaller sets, execute the exact same blind audit carefully.

For EVERY item, the Blind Solver verifies:
1. **Unique Answer Proof (복수정답 원천 차단)**:
   - Can any distractor be reasonably argued as true or grammatically valid?
   - For **어법 (especially 중등 개수 고르기 & 밑줄 어법)**: Verify EVERY sentence/underline individually! Confirm the wrong options have an indisputable grammar error and ALL correct options are 100% natural, indisputable standard English!
   - For **주제/제목/요지/요약**: Confirm distractors are clearly false, reversed, or out-of-scope — NEVER "narrowly true" statements that invite student appeals!
2. **Distractor Quality (오답 매력도)**:
   - Are distractors plausible at the school's actual difficulty level (matching `examiner_dna.yaml`), not absurdly obvious giveaways?
3. **Subjective Condition Precision (서술형 조건 무결성)**:
   - Does the Korean prompt unambiguously lead to the model answer?
   - Could a valid student answer satisfy all printed `<조건>` yet differ from the model answer? If so, either tighten `<조건>` or explicitly list acceptable alternative answers in `explanation`!
   - Check capitalization, punctuation, tense consistency, and exact word count manually once more.
4. **Scope & Persona Fidelity**:
   - Does every item stay strictly within the provided exam scope (`scope_inventory.json`)?
   - Does the style, stem phrasing, modification level, and difficulty feel authentically like THIS specific school's teacher wrote it?

**Resolution Rule**: If ANY item fails or creates disagreement between generator and Blind Solver, rewrite that item, re-run Gate 1 (`validate_exam.py`), and re-verify the fixed item!

---

## Gate 3: Dual Format Validation & Mandatory Visual PNG Inspection (눈으로 직접 검증)

### 3A. File Integrity Checks
- `.hwpx`: `render_hwpx.py` MUST report `"xsd_validation_issues": []` (official KS X 6101 OWPML XSD pass!).
- `.docx`: `render_docx.py` MUST complete with exit code 0 and cleanly convert to PDF/PNG via `visual_qa.py`.

### 3B. Mandatory Visual Inspection via `read_file`
Run `scripts/visual_qa.py` and open **EVERY rendered PNG page** (`generated_pages/page_00X.png`) AND **EVERY side-by-side comparison PNG** (`side_by_side/compare_00X.png` when original exam pages exist) using `read_file`:

- [ ] **1면 상단 헤더**: 학교명·시험명·과목/학년/시간·학년/반/번호/성명·총문항/배점 안내가 1단 전체 폭으로 반듯하게 정렬되었는가? 이중 밑줄이 깔끔한가?
- [ ] **2단 본문 & 구분선**: 1면 헤더 바로 아래에서 2단 편집이 자연스럽게 시작되고, 중앙 세로 실선 구분선이 선명하며, 좌우 여백과 단 간격이 원본 시험지와 유사한가?
- [ ] **문항 보호 & 가독성**: 지문 박스나 선지가 단 경계에서 어정쩡하게 찢어지거나 겹치지 않았는가?
- [ ] **글꼴·굵기·밑줄·박스**: 문항 번호 볼드, 지문 내 밑줄(`① __word__`), 대화문 화자 볼드(`G:`), `<조 건>`/`<보 기>` 음영 박스, 표 테두리, 각주(`*`)가 깨짐이나 원시 마크업(`**`, `__`) 노출 없이 깔끔하게 렌더링되었는가?
- [ ] **맨 밑 우리학원명 바닥글**: 모든 페이지 맨 아래에 쪽번호(`- 1 / N -`)와 **우리학원명**이 잘림이나 본문 겹침 없이 선명하게 표시되는가?
- [ ] **원본 시험지 대비 일치도**: Side-by-side 비교 이미지에서 원본 학교 시험지의 시각적 밀도(줄간격, 폰트 크기감, 박스 패딩, 여백 비율)와 위화감 없이 일치하는가?

If ANY visual issue is spotted → tune `layout_profile.json` or item layout properties → re-render BOTH `.hwpx` and `.docx` → re-run `visual_qa.py` → re-inspect visually until 100% clean!
