---
name: pilot-cohort
description: 기수 하나의 시범 학생 3명을 단계마다 멈추며 채점해 사용자 확인을 받고, 통과하면 전원 채점이 가능하도록 기록한다. 사용자가 /pilot-cohort N기 로 실행한다.
argument-hint: "[기수, 예: 4기]"
disable-model-invocation: true
---

기수: $ARGUMENTS  (아래에서 <기수>)

시범 실행 단위 (학생별 작업 폴더: `<기수>/output/시범/<폴더명>/작업/`)

| 순서 | 단위 | 실행 | 만드는 것 | 끝난 뒤 |
|---|---|---|---|---|
| 0 | 전처리: 압축 해제(전원), 시범 3명의 파일 분류·PPT 정보 추출·코드 정보 추출·행 매칭 | prepare.py | src/, ppt/, code_index.json, callgraph.json, manifest.json, match.json | 이어서 진행 |
| ① | PPT 분석 | ppt-analyst / ppt-analyst-visual | ppt_features.json | 멈춤, `ppt/확인 필요.md` |
| ② | 코드 분석 | code-analyst | code_findings.json | 멈춤, `code/확인 필요.md` |
| ③ | 채점 → 검증 대상 선정 → 근거 검증(대상만) | scorer → finalize.py --plan --pilot → evidence-verifier | score.json, verify.json | 멈춤, `score/확인 필요.md` |
| ④ | 사용량 확인, 동시 실행 수·Haiku 유지 결정 | 사용자 | | |
| ⑤ | 시범 통과 기록 | state.py pilot-pass (사용자가 통과라고 한 뒤) | _state.json | 전원 채점 가능 |

시범 결과는 전원 채점에 재사용하지 않는다. 통과 후 `/grade-cohort <기수>` 가 시범 3명도 플젝 폴더에서 다시 채점한다.

1. 설정 점검
   - `.venv/bin/python scripts/check_config.py <기수>` 실행. 실패하면 출력된 안내를 그대로 보여주고 멈춘다.
   - rubrics/<기수>.yaml, <기수>/input/, <기수>/input/<기수>_평가시트.xlsx 가 있는지 확인. 없으면 멈추고 알린다.

2. 상태 확인
   - `.venv/bin/python scripts/state.py <기수> show`.
   - pilot_passed=true 이면 이미 통과했다고 알리고, 다시 할지 사용자에게 묻는다.
   - pending_regrade=true 이면 mode=regrade, 시작 단계=restart_stage. `.venv/bin/python scripts/state.py <기수> archive` 로 그 단계 이후의 결과를 _이전/<회차>/ 로 옮긴다. 아니면 mode=new, 시작 단계=ppt.

3. 시범 학생
   - check_config.py 출력의 시범 학생이 비어 있으면(D42) 후보를 제안한다. 후보 선정에는 전원 추출 결과가 필요하므로, 사용자 승인을 받은 뒤 `.venv/bin/python scripts/prepare.py <기수> --all-for-selection` 을 실행한다(결과는 플젝 폴더에 생긴다).
     ① 후보 표: matched 학생마다 `플젝 폴더/<폴더명>/manifest.json`의 `ppt_need_render` 길이(기준 ① 0쪽 / 1~3쪽 / 4쪽 이상), `code_index.json`의 `langgraph`가 비어 있는지(기준 ② 있음/없음), `match.json`의 row 행의 평가 시트 '중간평가' 점수(기준 ③ 가장 높은 값/중간/가장 낮은 값). `ppt/images` 파일 수는 쓰지 않는다.
     ② 기준 ①은 구분마다 1명, ②는 있음 2명 이상과 없음 1명 이상, ③은 구분마다 1명이 되도록 3명을 고르고 폴더명, 기준 값, 고른 이유를 표로 보여준다. 동시에 채우는 조합이 없으면 어느 기준을 양보할지 묻는다.
     ③ 사용자가 확정하거나 바꿀 이름을 말하면 `.venv/bin/python scripts/check_config.py --set-pilot <기수> "이름1, 이름2, 이름3"` 로 저장한다(순서가 시범1~3). 확정 전에는 저장하지 않는다.

4. 전처리 (실행 단위 0)
   - 실행 전에 처리 대상을 알린다: 압축 해제는 전원, 추출은 시범 3명. PPT 정보 추출과 코드 정보 추출이 함께 생기며 사람 확인 지점은 없다.
   - `.venv/bin/python scripts/prepare.py <기수>` 실행. 결과는 `<기수>/output/시범/<폴더명>/작업/`, 요약은 `<기수>/output/시범/_prepare.json`.
   - restart_stage=ppt 인 재채점이면 archive 후 이 단계를 반드시 다시 실행한다.
   - match.json 의 status 가 needs_topic_check 인 학생: 후보 행들의 '주제'와 ppt/slides.md 슬라이드 1~2 제목을 비교해, 한 행이 명백히 같은 주제일 때만 status=matched, method=topic. 아니면 status=unmatched, reason="동명이인 미해결". 근거를 note 에 남긴다.

5. 단계 실행 (①~③, 시작 단계부터)
   - 3명 모두 그 단계의 결과 파일이 있고 validate.py 를 통과하면, 그 단계는 실행하지 않고 확인 자료만 다시 만들어 사용자가 이미 확인했는지 묻는다.
   - 각 단계는 3명을 동시에 실행한다. 서브에이전트에는 기수와 `<기수>/output/시범/<폴더명>/작업` 경로만 전달한다.
   - 단계가 끝나면 `.venv/bin/python scripts/validate.py <결과 파일>` 로 검사하고, `.venv/bin/python scripts/visualize.py <기수> <ppt|code|score> <폴더명들>` 을 실행한 뒤 멈춘다. 각 학생의 `<기수>/output/시범/<폴더명>/<단계>/확인 필요.md` 경로와 확인할 것을 알린다.
     ① ppt: rendered/ 에 이미지가 있으면 ppt-analyst-visual, 없으면 ppt-analyst.
        확인할 것: 원본 슬라이드와 도식 비교(박스 누락, 화살표 방향·연결), "슬라이드에서 못 찾음" 항목, 미사용 슬라이드
     ② code: code-analyst.
        확인할 것: LangGraph 도식과 PPT 도식 비교, 도달 불가능 함수 하나 이상을 코드에서 열어 확인, 근거 위치 "없음" 항목
     ③ score: scorer → `.venv/bin/python scripts/finalize.py <기수> --plan --pilot --mode <mode>` → `<기수>/output/시범/_verify_targets.json` 의 대상마다 evidence-verifier(작업 폴더, 기수, reasons 전달).
        확인할 것: 근거 위치 5개 이상을 직접 열어 단계를 뒷받침하는지
   - 사용자가 "진행"하면 다음 단계로. 고칠 점을 말하면 고친 뒤(지시문·스크립트·루브릭) 그 단계의 결과 파일을 지우고 그 단계부터 다시 실행한다. 고친 내용은 기록 초안 목록에 추가한다.

6. 마무리
   ④ /usage 로 사용량을 확인하도록 안내하고, 동시 채점 수(기본 3)와 Haiku 유지 여부를 묻는다.
   ⑤ 3명의 ①~③을 사용자가 모두 확인하고 통과라고 말한 경우에만 `.venv/bin/python scripts/state.py <기수> pilot-pass` 를 실행한다. 이후 `/grade-cohort <기수>` 로 전원 채점을 하라고 안내한다.

7. 기록 초안
   - docs/기획문서.md 0.2 규칙으로 5부 해당 기수 절(시범 학생은 가명 시범1~3, 단계별 발견 오류, 결과는 집계만)과, 고친 것이 있으면 제자리 내용과 0.3 변경 이력 한 줄의 초안을 보여준다. 승인되면 반영한다.

중단되었을 때: 같은 명령을 다시 실행하면 결과가 있는 단계는 건너뛴다고 알린다.
