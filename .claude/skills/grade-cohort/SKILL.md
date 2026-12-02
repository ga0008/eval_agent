---
name: grade-cohort
description: 기수 하나의 학생 제출물 전체를 채점해 평가 완료 엑셀과 monitoring을 만든다. 필요하면 시범 채점부터 한다. 사용자가 /grade-cohort N기 로 실행한다.
argument-hint: "[기수, 예: 4기] [시범]"
disable-model-invocation: true
---

인자: $ARGUMENTS  (첫 번째가 <기수>, 두 번째가 "시범"이면 시범 채점만 한다)

0. 설정 점검
   - `.venv/bin/python scripts/check_config.py <기수>` 실행. 실패하면 출력된 안내를 사용자에게 그대로 보여주고 멈춘다.
   - rubrics/<기수>.yaml, <기수>/input/, <기수>/input/<기수>_평가시트.xlsx 가 있는지 확인. 없으면 멈추고 알린다.

1. 준비 (스크립트, 전원)
   - `.venv/bin/python scripts/prepare.py <기수>` 실행.
   - <기수>/output/플젝 폴더/_prepare.json 의 targets와 excluded(이유 포함)를 사용자에게 요약해 보여준다.
   - match.json 의 status 가 needs_topic_check 인 학생: 후보 행들의 '주제'와 ppt/slides.md 슬라이드 1~2 제목을 비교해, 한 행이 명백히 같은 주제일 때만 status=matched, method=topic 으로 갱신한다. 아니면 status=unmatched, reason="동명이인 미해결". 판단 근거를 note 에 남긴다.

2. 상태 확인
   - `.venv/bin/python scripts/state.py <기수> show` 로 _state.json 을 읽는다.
   - 평가 완료 파일이 하나도 없으면(새 기수): pilot=필수, mode=new.
   - pending_regrade=true 이면: mode=regrade. `state.py <기수> archive` 로 restart_stage 이후의 학생별 결과를 _이전/<회차>/ 로 옮긴다. pilot 은 기록된 값.
   - 그 외: mode=normal, pilot=생략.
   - pilot=선택이면 사용자에게 시범 채점을 할지 묻는다. 안 하기로 하면 `.venv/bin/python scripts/state.py <기수> pilot-skip`.
   - mode=normal 인데 _state.json 에 pilot_passed 가 true 가 아니고 pilot 이 "생략"도 아니면 `.venv/bin/python scripts/state.py <기수> pilot-skip`.
   - 시범 통과(pilot_passed=true) 전에는 서브에이전트가 시범 학생 3명 외의 제출물에 접근하지 못한다(훅 gate_pilot.py).
   - 인자에 "시범"이 있으면 pilot=필수로 보고 3단계까지만 한다.

3. 시범 채점 (pilot=필수 또는 사용자가 하기로 한 경우)
   - `check_config.py <기수>` 출력에서 시범 학생을 읽는다. 비어 있으면(D42) 후보를 제안한다.
     ① 후보 표 만들기: matched 학생마다 `플젝 폴더/<폴더명>/manifest.json`의 `ppt_need_render` 길이(기준 ① 0쪽 / 1~3쪽 / 4쪽 이상), `플젝 폴더/<폴더명>/code_index.json`의 `langgraph`가 비어 있는지(기준 ② 있음/없음), `match.json`의 row 행에 해당하는 평가 시트 '중간평가' 점수(기준 ③ 그 기수의 가장 높은 값/중간/가장 낮은 값)를 읽는다. `ppt/images` 폴더의 파일 수는 기준 ①이 아니므로 쓰지 않는다.
     ② 기준 ①은 구분마다 1명, 기준 ②는 LangGraph 있음 2명 이상과 없음 1명 이상, 기준 ③은 구분마다 1명이 되도록 후보 3명을 고른다. 폴더명, ①②③ 값, 고른 이유를 표로 보여준다. 세 기준을 동시에 채우는 조합이 없으면 어느 기준을 양보할지 사용자에게 묻는다.
     ③ 사용자가 확정하거나 바꿀 이름을 채팅으로 말하면 `check_config.py --set-pilot <기수> "이름1, 이름2, 이름3"` 로 저장한다. 순서가 시범1, 시범2, 시범3이다. 목록에 없는 이름이면 다시 묻는다. 사용자가 확정하기 전에는 저장하지 않는다.
   - 시작 단계: mode=regrade 이면 restart_stage, 아니면 ppt. 아래 단계 중 시작 단계부터 진행한다. 각 단계는 3명을 동시에 실행하고, 끝나면 `.venv/bin/python scripts/visualize.py <기수> <단계> <폴더명들>` 을 실행한 뒤 멈춰서 사용자에게 확인 자료 경로와 확인할 것을 알려 준다.
     ① ppt: ppt-analyst(rendered/ 에 이미지가 있으면 ppt-analyst-visual) → visualize ppt
        확인할 것: 원본 슬라이드와 도식 비교(박스 누락, 화살표 방향·연결), 기능-슬라이드 대조 결과의 "슬라이드에서 못 찾음" 항목, 미사용 슬라이드
     ② code: code-analyst → visualize code
        확인할 것: LangGraph 도식과 PPT 도식 비교, 도달 불가능 함수 중 하나 이상을 코드에서 열어 확인, 근거 위치 확인 결과의 "없음" 항목
     ③ score: scorer → 검증 대상이면 evidence-verifier (5단계와 같은 규칙, 3명만) → visualize score
        확인할 것: 근거 위치 5개 이상을 직접 열어 단계를 뒷받침하는지
     ④ 사용자에게 /usage 로 사용량을 확인하도록 안내하고, 동시 채점 수(기본 3)와 Haiku 유지 여부를 묻는다.
     ⑤ 시범 통과 기록: 3명의 ①~③을 사용자가 모두 확인하고 통과라고 말한 경우에만 `.venv/bin/python scripts/state.py <기수> pilot-pass` 를 실행한다. 사용자가 말하기 전에는 실행하지 않는다. 결과 파일이 빠졌거나 형식 검사에 실패하면 기록되지 않는다.
   - 확인 자료는 `<기수>/output/시범/<폴더명>/<ppt|code|score>/` 에 생긴다. 단계마다 각 폴더의 확인할것.md 를 안내한다.
   - 사용자가 "진행"하면 다음 단계로. 고칠 점을 말하면 고친 뒤(지시문·스크립트·루브릭) 그 단계의 결과 파일을 지우고 그 단계부터 다시 실행한다. 고친 내용은 기획 문서 기록 초안 목록에 추가한다.
   - 인자가 "시범"이면 여기서 끝내고 8단계로 간다.

4. 전원 채점 (에이전트, targets 중 status=matched 인 학생, 시범 학생 제외)
   - 먼저 `.venv/bin/python scripts/state.py <기수> show` 로 pilot_passed=true 또는 pilot="생략"인지 확인한다. 아니면 시작하지 않고 시범 통과가 필요하다고 알린다.
   - 학생마다 단계 순서: ppt-analyst(또는 ppt-analyst-visual) → code-analyst → scorer.
   - 각 단계 결과 파일이 이미 있고 `.venv/bin/python scripts/validate.py <파일>` 이 통과하면 그 단계를 건너뛴다.
   - 서브에이전트에는 작업 폴더 경로와 기수만 전달한다. 결과 내용을 메인으로 가져오지 않는다.
   - 학생 3명씩(시범 ④에서 정한 수) 묶어, 같은 단계의 서브에이전트를 한 번에 동시에 호출한다. 3명이 그 단계를 마치면 다음 단계로, 모두 끝나면 다음 묶음으로.
   - 한 학생의 한 단계가 2번 실패하면 그 학생은 건너뛰고 작업 폴더에 failed.json {stage, reason} 을 남긴다.

5. 검증 대상 선정 (스크립트)
   - `.venv/bin/python scripts/finalize.py <기수> --plan --mode <mode>` 실행. 플젝 폴더/_verify_targets.json 에 {folder, reasons:[boundary|zero|ambiguous]} 목록이 생긴다.

6. 근거 검증 (에이전트, 대상 학생만)
   - verify.json 이 없거나 검증을 통과하지 못한 대상 학생마다 evidence-verifier 를 호출한다. 작업 폴더 경로, 기수, reasons 를 전달한다. 3명씩 동시에.

7. 마무리 (스크립트)
   - `.venv/bin/python scripts/finalize.py <기수> --mode <mode>` 실행.
   - 출력 요약(만든 파일 이름, 기입 학생 수, 피드백 기입 수, 미평가 수, 검증 수정 학생 수, 강사 검토 권장 수)을 사용자에게 보여준다.
   - mode=regrade 였으면 `state.py <기수> clear` 로 재채점 대기를 지운다.

8. 기획 문서 기록 초안
   - docs/기획문서.md 의 0.2 규칙으로 아래 초안을 만들어 보여준다.
     - 3.7 결과 표에 추가할 한 줄 (태그, 결과 파일, 시범 채점 여부, 미평가 비율, 검증 수정 비율)
     - 5부 해당 기수 절에 추가·수정할 내용 (실행 이력, 입력, 시범 학생은 가명 시범1~3으로, 단계별 발견 오류, 결과는 집계만)
     - 시범 채점 중 고친 것이 있으면 바뀐 목차 제자리에 넣을 내용과 0.3 변경 이력 한 줄
   - 사용자가 승인하면 docs/기획문서.md 에 추가하고, 4.1의 커밋 전 확인을 거쳐 git 커밋한 뒤 `git push` 한다(D41). 올라가는 것은 docs/ 등 에이전트 파일뿐이다.

중단되었을 때: 사용량 한도 등으로 중단되면, 같은 명령을 다시 실행하면 끝난 단계는 건너뛴다고 알린다.
