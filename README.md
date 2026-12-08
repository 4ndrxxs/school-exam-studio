# `school-exam-studio` — 학교별 영어 내신 기출 분석 · 출제 예측 · 시험지 자동 조판 Antigravity 스킬

> **중등(최우선) · 고등 영어 내신 전용**  
> 기존 학교 기출 시험지(PDF / HWP / HWPX / DOCX / 스캔본)를 **눈(PNG 시각 확인) + 글자(문항 전수 분석) + 정보(XML/PyMuPDF 계측 & 원문 Diff)** 3중으로 해부하여 학교별 출제자 DNA를 로컬 DB에 누적하고, 새 시험범위를 입력받으면 **실제 학교 시험지 레이아웃과 동일한 편집 가능 파일(`.hwpx` + `.docx`)**을 맨 밑 **우리 학원명 바닥글**과 함께 자동 생성·검증하는 Antigravity 스킬입니다.

---

## 🤖 Antigravity 에이전트용 자동 세팅 지침 (Instructions for Antigravity Agent)

사용자가 이 GitHub 링크를 주며 **"알아서 세팅해줘"**라고 요청했다면, 아래 **5단계**를 순서대로 실행하세요.

### Step 1. 글로벌 스킬 경로에 클론 (Windows PowerShell)
```powershell
$Target = Join-Path $env:USERPROFILE ".agents\skills\school-exam-studio"
if (Test-Path (Join-Path $Target ".git")) {
    git -C $Target pull --ff-only
} else {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    git clone https://github.com/4ndrxxs/school-exam-studio.git $Target
}
```
*(macOS/Linux 환경이라면 `~/.agents/skills/school-exam-studio`에 클론하세요.)*

### Step 2. Python 필수 패키지 설치
```powershell
python -m pip install -r "$env:USERPROFILE\.agents\skills\school-exam-studio\requirements.txt"
```

### Step 3. 로컬 PC 환경 진단
```powershell
python "$env:USERPROFILE\.agents\skills\school-exam-studio\scripts\setup_env.py" check
```
- `missing_required`가 비어 있는지 확인하세요.
- `libreoffice_path`가 `null`이라면, **생성된 시험지를 PNG로 변환해 눈으로 직접 검증(Visual QA)**하기 위해 LibreOffice 설치를 권장하거나 사용자 동의 후 설치하세요:
  ```powershell
  winget install --id TheDocumentFoundation.LibreOffice -e --accept-source-agreements --accept-package-agreements
  ```

### Step 4. 최초 온보딩 설정 (사용자에게 질문 후 `config.json` 생성)
사용자에게 아래 2가지를 물어본 뒤 `setup_env.py init`을 실행하세요:
1. **학교별 기출·프로파일 누적 DB(`exam_vault`) 로컬 저장 폴더 경로** (예: `D:\학원자료\ExamVault` 또는 원드라이브/구글드라이브 동기화 폴더)
2. **시험지 맨 밑 바닥글에 넣을 우리 학원명** (예: `OO영어학원`)

답변을 받으면 실행:
```powershell
python "$env:USERPROFILE\.agents\skills\school-exam-studio\scripts\setup_env.py" init `
  --vault "<사용자_DB_경로>" `
  --academy "<우리학원명>" `
  --level middle `
  --formats hwpx,docx
```

### Step 5. 세팅 완료 안내
- `SKILL.md`가 `%USERPROFILE%\.agents\skills\school-exam-studio\SKILL.md`에 정상 설치되었고 `config.json`이 준비되었음을 알리세요.
- 이제 사용자가 기출 시험지 파일이나 새 시험범위 자료를 주면 즉시 분석·예측·시험지 생성을 시작할 수 있습니다. (생성 시 매번 4종 산출물 중 원하는 항목을 선택받습니다.)

---

## 👤 원클릭 설치 (직접 실행 시)

PowerShell에서 아래 명령으로 설치할 수 있습니다:
```powershell
git clone https://github.com/4ndrxxs/school-exam-studio.git "$env:USERPROFILE\.agents\skills\school-exam-studio"
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.agents\skills\school-exam-studio\install.ps1"
```

---

## ✨ 주요 기능

1. **눈 · 글자 · 정보 3중 기출 해부 (`Mode 1`)**
   - PDF(벡터/스캔/학생 빨간펜·파란펜 필기본), HWP, HWPX, DOCX, 사진 입력 지원
   - XML/PyMuPDF/OpenCV 정밀 레이아웃 계측(B4/A4, 4면 여백, 2단 간격·구분선, 글꼴·크기·줄간격·박스 패딩) + 모든 페이지 PNG 시각 확인
   - 원문 동시 제공 시 기계 대조(`diff_passages.py`)로 정확한 지문 변형률·어휘 치환·구문 변형 추출 (원문 미제공 시 기출 단독 정밀 분석 자동 전환)
   - 회차가 쌓일수록 최신 기출에 높은 가중치를 두어 **학교별 출제자 DNA(`examiner_dna.yaml`)** 영구 누적
2. **중등(최우선) · 고등 영어 내신 특화 분류 & 출제 예측 (`Mode 2`)**
   - 중등 핵심: 대화문(Listen & Speak), 단원 목표 문법 2개, **어법 개수 고르기(ⓐ~ⓔ)**, 영영풀이/다의어, 도표·실용문, 중등 서술형 6대 유형
   - 고등 심화: 모의고사·부교재 패러프레이징, 함축 의미, 빈칸 추론, 순서/삽입, 복합 조건 영작, 요약문 완성
   - 교과서·모의고사·부교재·유인물·선생님 판서/필기 사진 등 모든 형태의 시험범위 자료 흡수
3. **4종 산출물 선택 생성 (`.hwpx` + `.docx` 동시 지원)**
   - `[1] 학생용` 편집 가능한 실전 예상 시험지 (학교 양식 100% 복제 + 맨 밑 **우리학원명** 바닥글)
   - `[2] 강사용` 정답·상세 해설지 + 출제의도 & 원문 대비 변형 내역서
   - `[3] 사전 예측용` 새 시험범위 지문/단원별 출제 유력 유형·서술형 1순위 예측 리포트
   - `[4] 누적 DB용` 학교별 기출 분석 종합 보고서 (상담·설명회 활용 가능)
4. **3-Gate 철저 검증 파이프라인**
   - **Gate 1 (결정론적 Python QA)**: 총점 합계, 번호 연속성, `①~⑤`/`ⓐ~ⓔ` 누락, 서술형 **정확한 단어 수 및 제시어 포함 여부** 자동 검증
   - **Gate 2 (블라인드 풀이 QA)**: 정답을 가리고 독립 풀이로 복수정답·어법 결함·오답 매력도 검증
   - **Gate 3 (XSD + 직접 눈으로 Visual QA)**: `.hwpx` 공식 KS X 6101 OWPML XSD 통과 확인 + 생성 문서를 PNG로 렌더링하여 원본 시험지와 나란히 시각 대조

---

## 📁 저장소 구조

```text
school-exam-studio/
├── SKILL.md                           # Antigravity 마스터 스킬 지침서
├── README.md                          # 에이전트 자동 설치 & 사용자 가이드
├── install.ps1                        # Windows PowerShell 원클릭 설치기
├── requirements.txt                   # Python 필수 패키지 목록
├── references/
│   ├── workflow_onboarding.md         # 최초 설정(DB 경로, 학원명) 및 산출물 선택 흐름
│   ├── workflow_analyze.md            # 기출 3중 분석 & 출제자 DNA 누적 절차
│   ├── workflow_predict_build.md      # 시험범위 예측, 변형 출제, QA 및 조판 절차
│   ├── english_taxonomy_middle_high.md# 중등(최우선)·고등 영어 내신 표준 분류표
│   ├── schemas.md                     # JSON/YAML 영구 데이터 스키마 명세
│   └── qa_checklist.md                # 3-Gate 검증 체크리스트
├── scripts/
│   ├── setup_env.py                   # PC 환경 진단 & config.json 초기화
│   ├── prepare_visuals.py             # 문서 -> PNG 변환 & 스캔 필기 제거
│   ├── extract_layout.py              # HWPX/DOCX/PDF/스캔 정밀 레이아웃 & 텍스트 추출
│   ├── diff_passages.py               # 기출 지문 vs 원문 기계 대조(Diff)
│   ├── aggregate_dna.py               # 다회차 기출 시간 가중치 DNA 집계
│   ├── validate_exam.py               # 배점·단어수·제시어·마커 결정론적 QA
│   ├── render_hwpx.py                 # XSD 검증 포함 편집 가능 한글(.hwpx) 조판기
│   ├── render_docx.py                 # 편집 가능 MS 워드(.docx) 조판기
│   └── visual_qa.py                   # PNG 렌더링 & 원본 좌우 비교 이미지 생성
└── resources/
    └── sample_configs/
        ├── default_layout_middle_b4.json
        └── default_layout_high_b4.json
```
