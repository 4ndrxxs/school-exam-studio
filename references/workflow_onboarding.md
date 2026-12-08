# Workflow 0: First-Run Onboarding & Local Environment Setup

Run this workflow whenever `<skill_dir>/config.json` does not exist yet, OR when the user asks to change their local Exam Vault path, academy name, or environment settings.

---

## Step 1: Check Local Environment
Run:
```powershell
python "<skill_dir>/scripts/setup_env.py" check
```
Inspect the JSON output:
- If `missing_required` is non-empty, install missing packages automatically (with user awareness if needed):
  `pip install -r "<skill_dir>/requirements.txt"`
- Note whether `libreoffice_path` is found (used for fast headless `.docx` → PDF → PNG Visual QA).
- Note `config_exists`.

---

## Step 2: Interactive First-Run Setup (When `config_exists == false`)
Ask the user concisely (using plain text or `ask_question` for choice items + path input) for:
1. **학교 누적 DB(`exam_vault`) 로컬 저장 경로**:
   - 예: `D:\학원자료\ExamVault`, `C:\Users\<이름>\Documents\ExamVault`, 또는 구글 드라이브/원드라이브 동기화 폴더 경로
2. **시험지 맨 밑(바닥글)에 표시할 우리 학원명**:
   - 예: `OO영어학원` (원하는 하단 문구 형식이 있으면 함께 지정; 기본: `{우리학원명}  |  {학교명} {학년} 영어 실전 대비`)
3. **기본 학교급 & 출력 포맷 확인**:
   - 기본 학교급: `중등 (middle)` 우선 (고등도 동일 지원)
   - 기본 출력 포맷: `한글(.hwpx) + 워드(.docx) 둘 다 생성`

Wait for the user's answer, then save persistently:
```powershell
python "<skill_dir>/scripts/setup_env.py" init --vault "<USER_VAULT_PATH>" --academy "<USER_ACADEMY_NAME>" --level middle --formats hwpx,docx
```

---

## Step 3: Deliverable Selection Prompt (At Start of Every Generation Job)
Even after onboarding is complete, whenever starting a task that will generate deliverables, ALWAYS ask the user (via `ask_question` with `is_multi_select: true`) which of the **4 deliverables** they want this time:
1. `(Recommended) 4종 전부 생성 (학생용 시험지 + 강사용 해설/변형내역서 + 출제예측 리포트 + 학교 종합분석서)`
2. `[학생용] 편집 가능한 실전 예상 시험지 (.hwpx + .docx, 학교 양식 복제 + 하단 우리학원명)`
3. `[강사용] 정답·상세 해설지 + 출제의도 & 원문 대비 변형 내역서 (.hwpx + .docx)`
4. `[사전 예측용] 새 시험범위 지문/단원별 출제 예측 리포트 (.md + .hwpx + .docx)`
5. `[누적 DB용] 학교별 기출 분석 종합 보고서 (.md + .hwpx + .docx, 상담·설명회용)`

Also confirm if they want **both `.hwpx` and `.docx`** (default) or only one format.
