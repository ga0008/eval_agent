---
name: grade-cohort
description: 기수 하나의 학생 제출물 전체를 채점해 평가 완료 엑셀과 monitoring을 만든다. 시범이 필요한데 통과 전이면 /pilot-cohort 를 안내하고 멈춘다. 사용자가 /grade-cohort N기 로 실행한다.
argument-hint: "[기수, 예: 4기]"
disable-model-invocation: true
---

기수: $ARGUMENTS  (아래에서 <기수>)

학생별 작업 폴더: `<기수>/output/플젝 폴더/<폴더명>/`. 시범 학생 3명도 여기서 다시 채점한다(시범 결과는 쓰지 않는다).

1. 설정 점검
   - `.venv/bin/python scripts/check_config.py <기수>` 실행. 실패하면 출력된 안내를 그대로 보여주고 멈춘다.
   - rubrics/<기수>.yaml, <기수>/input/, <기수>/input/<기수>_평가시트.xlsx 가 있는지 확인. 없으면 멈추고 알린다.

2. 상태 확인
   - `.venv/bin/python scripts/state.py <기수> show`.
   - 평가 완료 파일이 하나도 없으면(새 기수) mode=new. pilot_passed=true 가 아니면 `/pilot-cohort <기수>` 를 먼저 하라고 알리고 멈춘다.
   - pending_regrade=true 이면 mode=regrade.
     - pilot=필수 이고 pilot_passed=true 가 아니면 `/pilot-cohort <기수>` 를 먼저 하라고 알리고 멈춘다.
     - pilot=선택 이고 pilot_passed=true 가 아니면 시범을 할지 묻는다. 하면 `/pilot-cohort` 안내 후 멈춘다. 안 하면 `.venv/bin/python scripts/state.py <기수> pilot-skip`.
     - pilot_passed=true 가 아니면(시범을 건너뛴 경우) `.venv/bin/python scripts/state.py <기수> archive` 로 restart_stage 이후 결과를 _이전/<회차>/ 로 옮긴다. 시범을 한 경우는 /pilot-cohort 가 이미 옮겼다.
   - 그 외: mode=normal. pilot_passed=true 도 pilot="생략"도 아니면 `.venv/bin/python scripts/state.py <기수> pilot-skip`.

3. 준비 (스크립트)
   - 실행 전에 처리 대상(전원, 시범 학생 포함)을 알린다.
   - `.venv/bin/python scripts/prepare.py <기수>` 실행. 이미 추출된 학생은 건너뛴다. restart_stage=ppt 인 재채점은 archive 후 추출을 새로 만든다.
   - `<기수>/output/플젝 폴더/_prepare.json` 의 targets와 excluded(이유 포함)를 요약해 보여준다.
   - match.json 의 status 가 needs_topic_check 인 학생: 후보 행들의 '주제'와 ppt/slides.md 슬라이드 1~2 제목을 비교해, 한 행이 명백히 같은 주제일 때만 status=matched, method=topic. 아니면 status=unmatched, reason="동명이인 미해결". 근거를 note 에 남긴다.

4. 전원 채점 (에이전트, targets 중 status=matched 인 학생)
   - 학생마다 단계 순서: ppt-analyst(rendered/ 에 이미지가 있으면 ppt-analyst-visual) → code-analyst → scorer.
   - 각 단계 결과 파일이 이미 있고 `.venv/bin/python scripts/validate.py <파일>` 이 통과하면 그 단계를 건너뛴다.
   - 서브에이전트에는 작업 폴더 경로와 기수만 전달한다. 결과 내용을 메인으로 가져오지 않는다.
   - 시범 ④에서 정한 수(기본 3)씩 묶어, 같은 단계의 서브에이전트를 동시에 호출한다. 묶음이 그 단계를 마치면 다음 단계로, 모두 끝나면 다음 묶음으로.
   - 한 학생의 한 단계가 2번 실패하면 그 학생은 건너뛰고 작업 폴더에 failed.json {stage, reason} 을 남긴다.

5. 검증 대상 선정 (스크립트)
   - `.venv/bin/python scripts/finalize.py <기수> --plan --mode <mode>` 실행. `플젝 폴더/_verify_targets.json` 에 {folder, reasons:[boundary|zero|ambiguous]} 목록이 생긴다.

6. 근거 검증 (에이전트, 대상 학생만)
   - verify.json 이 없거나 검증을 통과하지 못한 대상 학생마다 evidence-verifier 를 호출한다. 작업 폴더 경로, 기수, reasons 를 전달한다. 묶음 수만큼 동시에.

7. 마무리 (스크립트)
   - `.venv/bin/python scripts/finalize.py <기수> --mode <mode>` 실행.
   - 출력 요약(만든 파일 이름, 기입 학생 수, 피드백 기입 수, 미평가 수, 검증 수정 학생 수, 강사 검토 권장 수)을 보여준다.
   - mode=regrade 였으면 `.venv/bin/python scripts/state.py <기수> clear` 로 재채점 대기를 지운다.

8. 기록 초안
   - docs/기획문서.md 의 0.2 규칙으로 아래 초안을 만들어 보여준다.
     - 3.7 결과 표에 추가할 한 줄 (태그, 결과 파일, 시범 채점 여부, 미평가 비율, 검증 수정 비율)
     - 5부 해당 기수 절에 추가·수정할 내용 (실행 이력, 입력, 결과는 집계만)
   - 사용자가 승인하면 반영하고, 커밋 전 확인을 거쳐 커밋한 뒤 `git push` 한다(D41).

중단되었을 때: 같은 명령을 다시 실행하면 끝난 단계는 건너뛴다고 알린다.
