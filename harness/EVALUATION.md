# 실제 개정 사례로 영향 후보 평가하기

[3단계 이슈](https://github.com/serithemage/law-semantic-diff/issues/3) · [검토 및 승인 절차](README.md) · [판본 비교 결과 읽기](../national/EDITIONS.md#compare)

법률 검토자가 실제 개정 한 건에 대해 예상 영향 조문을 먼저 기록하고, 그 뒤에 시스템이 찾은 후보와 대조하는 도구다. 이 저장소에는 아직 실제 평가 사례가 없다. [예시 초안](cases/example.json)과 테스트의 법령·개정·검토자는 모두 가상이며 `hypothetical: true`로 표시한다. 가상 사례의 수치는 탐지 정확도를 뜻하지 않는다.

## 사례 기록

사례 한 건은 JSON 파일 하나다. 예시 초안을 복사해 아래 항목을 채운다.

| 항목 | 내용 |
|---|---|
| `id`, `split`, `domain` | 영문 소문자 ID, `development`(개발용) 또는 `evaluation`(최종 평가용), `선거` 또는 `복지` |
| `hypothetical` | 가상 사례면 true. 실제 개정(false)은 공식 원문 링크가 한 개 이상 필요하다 |
| `amendment` | 법령명 또는 법령 ID(`law`), 개정 조 번호(`articles`), 비교할 두 판본 기준일(`before`, `after`), 공포일(`promulgated`), 시행일(`effective`), 원문 링크(`sources`) |
| `trace` | 인용 경로 깊이(`depth` 1 또는 2)와 추론 관계 포함 여부(`inferred`) |
| `expectations` | 검토자별 기록. 검토 범위(`scope`), 영향이 있다고 본 조문(`affected`), 판단을 보류한 조문(`held`), 조건식의 기대 판정(`decisions`) |
| `context` | 예외(`exceptions`), 경과조치(`transitional`), 해석 가정(`assumptions`). 결과 보고서에 그대로 표시한다 |
| `spec` | 선택 사항. 연령·소득·기간 조건을 [lawdiff 명세](../examples/transition.json) 형식으로 적는다 |

조문은 전국 그래프의 `법령ID:조번호`(예: `001725:15`)로 적는다. 개정 대상 조문 자체는 후보와 채점에서 제외한다. `decisions`의 입력은 `spec.domain`의 모든 변수를 범위 안의 정수로 적는다. 따라서 변수 이름과 범위는 검토자와 명세 작성자가 먼저 합의해야 한다.

## 결과를 보기 전에 기대를 고정하는 방법

```sh
uv run --locked python -m harness.evaluation register case.json
uv run --locked python -m harness.evaluation run CASE_ID
uv run --locked python -m harness.evaluation score --split evaluation
```

1. `register`는 기대마다 기록 시각(`recorded_at`)과 SHA-256을 붙여 `cases/development/` 또는 `cases/evaluation/`에 저장한다. 해시는 사례 ID, 개정 정보, 추적 설정, 기대 내용을 함께 묶는다. 출력된 `publish_before_run` 해시를 `run` 전에 커밋하거나 해당 이슈에 댓글로 남긴다. 도구가 기록한 시각은 실행한 컴퓨터의 시계이므로, 제3자가 순서를 확인하려면 이 외부 기록이 필요하다.
2. `run`은 두 판본에서 후보를 찾아 `cases/results/`에 한 번만 저장한다. 결과 파일에는 그 시점의 사례 해시가 들어간다. 결과가 있으면 `register`는 기대를 추가하지 않고, 같은 사례의 결과를 다시 저장하지 않는다. 기대 기록과 같은 초에 실행한 결과도 저장하지 않는다.
3. `score`는 기대의 해시, 사례 해시, 결과 해시, 시각 순서를 다시 계산한다. 기대나 결과가 바뀌었으면 채점하지 않고 오류로 끝난다. `harness check`도 같은 검사를 한다.

두 번째 검토자는 첫 기록을 수정하지 않은 초안에 자신의 기대를 추가해 `register`를 다시 실행한다. 결과가 저장된 뒤에는 추가할 수 없다. 조건식 명세(`spec`)는 평가 대상인 시스템 쪽 산출물이므로 사례 해시에서 제외한다. 결과 파일이 실행 당시 명세의 해시와 판정을 보관하고, 채점은 그 보관된 판정만 사용한다.

`run`은 기본적으로 [보관된 판본](../national/EDITIONS.md)에서 두 기준일의 데이터베이스를 내려받는다. `LAW_EDITION_BUCKET`과 AWS 인증, 복원한 `national.sqlite`가 필요하다. 두 판본 파일을 이미 갖고 있으면 `--before-db`와 `--after-db`로 지정한다. 이 경우 공포일은 시스템 출력에 포함되지 않는다.

## 개발용과 최종 평가용의 분리

사례 파일은 `split` 값과 같은 폴더에만 둘 수 있다. 같은 ID가 두 폴더에 있거나, 법령·조문·시행일이 같은 개정이 두 사례에 있으면 모든 명령이 실패한다. 개발용 사례의 반례는 [프로젝트 기준 사례](baseline.json)에 넣을 수 있다. 최종 평가용 사례는 아래 승인 절차를 거친 파일로만 회귀 테스트에 들어가며, 기준 사례에 직접 넣으면 `harness check`가 실패한다. 이 검사는 `harness`가 읽는 회귀 테스트에만 적용된다. 평가 사례의 내용을 Python 테스트에 옮겨 적는 것은 도구가 막지 못하므로 PR 검토에서 확인한다.

## 지표

`score`는 한 분할의 사례만 집계하고, 전체와 분야별 지표를 따로 출력한다. 모든 지표는 분자, 분모와 함께 표시한다. 분모가 0이면 `value`는 null, `computable`은 false다.

| 지표 | 분자 / 분모 |
|---|---|
| `precision` | 영향 있음으로 기록된 후보 / 범위 안에서 영향 있음 또는 없음으로 기록된 후보 |
| `recall` | 영향 있음으로 기록된 후보 / 영향 있음으로 기록된 조문 |
| `condition_error_rate` | 기대 판정과 한 점이라도 다른 조건식 / 기대 판정이 있는 조건식 |
| `decision_error_rate` | 기대와 다른 판정 입력 / 대조한 판정 입력 |
| `candidate_hold_rate` | 추론 관계로만 연결된 범위 안 조문 / 경로가 닿은 범위 안 조문 |
| `condition_hold_rate` | 명세가 없거나 Z3가 결론을 내지 못한 사례 / 조건 비교를 요청한 사례 |
| `reviewer_disagreement` | 분류가 다른 조문과 한 검토자만 범위에 넣은 조문 / 두 검토자의 범위를 합친 조문 |

후보는 개정 조문을 인용하는 조문이다. 두 판본 각각에서 [판본 비교 도구](../national/changes.py)의 인용 경로를 따라가며, 모든 단계가 명시 인용인 경로가 있으면 후보로, 추론 관계가 섞인 경로만 있으면 보류로 분류한다. 보류한 조문은 탐지한 후보로 세지 않는다. 검토 범위 밖의 후보는 `outside_scope`에 나열하고 채점하지 않는다. 검토자가 두 명이면 두 범위에 모두 있고 분류가 같은 조문만 정밀도와 재현율에 사용한다. 분류가 갈린 조문(`disputed`)과 검토자가 보류한 조문은 제외하고 건수를 따로 표시한다. 이견을 조정한 최종 분류는 이 도구가 만들지 않는다.

사례별 출력에는 두 판본 ID, 기대 해시와 시각, Z3가 찾은 판정이 달라지는 입력(`differing_inputs`의 `gained`, `lost`), 사례 기록의 예외·경과조치·해석 가정, 오류 목록(`findings`)이 있다. `notes`는 저장된 두 판본에서 개정 조문의 본문이 같거나(`no_text_change`), 조문 이동 여부가 불분명하거나(`ambiguous_move`), 기록한 시행일이 판본의 시행일과 다를 때(`effective_date_differs`) 표시된다. Z3의 결론은 입력한 명세와 범위에 한정된다.

## 오류 분류와 회귀 테스트 승격

`findings`는 세 종류다. `missed`는 영향이 있다고 기록됐으나 후보에 없는 조문, `wrong_link`는 영향이 없다고 기록됐으나 후보에 있는 조문, `decision`은 기대와 다른 조건식 판정이다. 원인은 [독립 검토 절차](README.md)의 승인자가 확정한다. 허용하는 원인은 `missed`와 `wrong_link`에서 `detection`(탐지 또는 인용 그래프 오류)과 `expectation`(기대가 틀림), `decision`에서 `spec`(명세가 조문과 다름), `verifier`(검증기 오류), `expectation`이다.

```sh
uv run --locked python -m harness.evaluation counterexample CASE_ID --article 001725:38 --cause detection > case.json
uv run --locked python -m harness draft --issue 42 --case case.json > pending.json
uv run --locked python -m harness approve pending.json --comment 123456
```

`counterexample`은 고정된 결과에 실제로 있는 오류만 테스트로 바꾼다. 조건식 판정은 `--article` 대신 `--input '{"day":89,...}'`으로 지정한다. 원인이 `expectation`이면 시스템의 현재 동작을, 그 밖의 원인이면 기대한 동작을 테스트 기대값으로 쓴다. 이후 초안 생성, 제보자와 다른 검토자의 `/approve-case` 댓글, `harness/approved/` 제출은 기존 절차와 같다. 승인 해시는 사례 해시와 결과 해시를 포함하므로, 사례나 결과가 바뀌면 재검토가 필요하다. `score`의 `classification`은 승인된 원인별 건수와 아직 검토하지 않은 오류 수(`unreviewed`)를 보여 준다.

조건식 반례는 `harness check`가 현재 명세로 매번 다시 계산하고, 다르면 실패한다. 후보 반례는 두 판본의 데이터베이스가 있어야 다시 계산할 수 있다. 재생 결과를 넘기면 다를 때 실패하고, 넘기지 않으면 고정된 첫 결과와 대조해 `amendments_awaiting_replay`에 나열한다.

```sh
uv run --locked python -m harness.evaluation replay CASE_ID > replay.json
uv run --locked python -m harness check --amendments replay.json
```

## 사람이 해야 하는 일

이 도구는 [3단계 완료 기준](../ROADMAP.md)을 충족하지 않는다. `completion.met`은 최종 평가용 분할에 채점된 실제 사례가 분야마다 10건 이상이고 결과가 없는 사례가 없을 때만 true가 된다. 다음은 사람이 제공해야 한다.

- 선거와 복지 분야에서 각각 10건 이상의 실제 개정 선정, 공포일·시행일과 공식 원문 링크 확인
- 자격을 확인한 법률 검토자가 시스템 결과를 보기 전에 기록한 검토 범위, 예상 영향 조문, 기대 판정. 이견을 보고하려면 서로의 기록을 보지 않은 두 명이 필요하다
- 기대 해시를 결과 실행 전에 공개한 기록(커밋 또는 이슈 댓글)
- 개정 전후 두 날짜의 보관 판본. 판본 보관은 2026-12-13부터이므로 그 이전 개정은 현재 평가할 수 없다
- 조건식 명세 작성. 명세 작성자는 검토자의 기대 판정을 보지 않아야 한다
- 오류 원인의 독립 검토와 승인, 그리고 결과 공개 여부의 결정
