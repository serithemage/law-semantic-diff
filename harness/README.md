# 법령 검토 이슈에서 회귀 테스트까지

같은 오류가 다시 발생하는지 확인하는 도구다. [프로젝트 기준 사례](baseline.json)와 별도로, 지정된 검토자가 승인한 사례만 [approved](approved/)에서 읽는다. 프로젝트 기준 사례는 독립적인 법률 전문가의 정답 평가를 받지 않았다.

## 제보하기

[법령 근거·명세 오류 및 반례 양식](https://github.com/serithemage/law-semantic-diff/issues/new?template=01-legal-review.yml)에 조문, 시행일, 원문 링크, 현재 결과와 기대 결과를 적는다. 비개발자는 테스트 입력란을 비워도 된다. 공개된 문구와 가상 입력만 사용한다.

선택 입력 예시로, 가상 지원법에서 기존 수급자의 보호가 90일째 끝나는지 확인하려면 아래 한 줄을 넣는다. 이슈 양식이 코드 블록을 자동으로 추가하므로 JSON만 붙여 넣는다.

```json
{"case":"transition","input":{"day":90,"existing":1,"income":45000000},"before":true,"after":false}
```

- [지원하는 입력](../experiments/compound/inputs/)은 benefit, candidacy, local, transition, grant다. 해당 파일의 domain에 있는 모든 변수와 범위 안의 정수가 필요하다. 기대 판정은 true 또는 false다.
- 개정 영향 실험은 아래처럼 [기록된 후보](../impact/results.json)의 분류를 검사한다. 허용값은 changed, equivalent, review, unrelated다. 예를 들어 공직선거법 제221조의 ‘제15조’는 행정심판법 조문이다. 이 사례는 해당 경로의 분류를 검사하며 원본 그래프에서 잘못 추출한 연결 자체를 수정하지 않는다.

```json
{"case":"impact","article":"001725:221","status":"unrelated"}
```

지원하지 않는 법령과 새로운 조건식은 일반 설명으로 제보한다. 관리자가 먼저 검증할 입력과 기준을 추가해야 한다.

## 검토와 승인

1. legal-review 라벨이 있는 이슈가 열리거나 편집·재개될 때, 또는 해당 라벨이 추가될 때 [Prepare legal review case](https://github.com/serithemage/law-semantic-diff/actions/workflows/review-case.yml)가 실행된다. 실행 결과에서 pending-issue-N을 다운로드한다. 이슈 본문 전체는 복제하지 않는다. 번호, 본문 해시, 검증한 테스트 데이터와 입력 출처 해시만 보관한다. 테스트가 null이면 아직 승인할 수 없다.
2. 서술형 제보는 관리자가 내용을 검토해 위와 같은 case.json을 작성하고 아래 명령으로 초안을 만든다. 예시 번호는 실제 이슈 번호로 바꾼다. 검토자에게 초안의 **전체 payload와 sha256**을 제공한다. 이때 원래 이슈를 수정하면 해시가 바뀌므로 다시 생성한다.
3. 저장소 관리자가 자격과 역할을 확인한 사람의 GitHub 로그인명만 Settings → Secrets and variables → Actions → Variables의 `LEGAL_REVIEWERS`에 쉼표로 구분해 등록한다. 비어 있으면 아무도 승인할 수 없다. 명단 등록이 자격 검증 절차를 대신하지 않는다.
4. 제보자와 다른 검토자가 원문, 시행 시점, 입력과 기대 판정을 확인한다. 승인할 때는 **같은 이슈**에 `/approve-case ` 뒤에 초안 sha256 전체를 붙여 한 줄로 댓글을 단다. 이슈 번호와 댓글 링크의 `#issuecomment-` 뒤 숫자를 확인한다.
5. 구조화된 입력이 포함된 이슈는 위 워크플로의 Run workflow에서 issue와 approval에 각각 두 번호를 입력한다. 검증을 통과하면 reviewed-issue-N 파일을 받는다. 별도 case.json을 사용했다면 아래 로컬 승인 명령을 사용한다. 생성된 issue-N.json을 harness/approved/에 넣고 PR로 제출한다. 워크플로는 댓글 작성, 직접 커밋, 자동 병합을 하지 않는다.
6. PR과 push에서 GitHub API로 현재 이슈, 승인자, 댓글 및 해시를 다시 확인한다. 이슈 또는 승인 내용이 바뀌었거나 검토자가 명단에서 빠지면 해당 사례는 재검토가 필요하다. 검토 명단과 검증 코드의 변경도 PR에서 확인한다.

```sh
uv run --locked python -m harness draft --issue 42 --case case.json > pending.json
uv run --locked python -m harness approve pending.json --comment 123456
uv run --locked python -m harness check --online
```

GitHub 조회에는 로그인된 gh가 필요하다. 로컬에서는 저장소 변수와 같은 명단을 환경변수로 지정한다. CI는 저장소 변수만 사용한다. 승인된 이슈 한 건에 테스트 한 건을 저장한다. 수정 시 기존 파일을 덮어쓰지 않으므로 별도 검토 후 교체한다. 새 사례 추가에는 Python 테스트 작성이 필요 없다.

## 오프라인 재현

```sh
uv run --locked python -m harness check
uv run --locked python -m unittest tests.test_harness
```

오프라인 실행은 저장한 기록을 검사한다. GitHub 승인자의 신원과 댓글의 현재 상태는 --online으로만 재확인한다. 기본값은 저장된 영향 결과이며 CI는 복원한 DB에서 재생한 결과를 --impact replay.json으로 전달한다. 새로운 모델 호출은 하지 않는다.

| 점검 | 초기 결과 |
|---|---|
| 프로젝트 기준 사례 | 복합 조건 10건, 영향 분류 3건 |
| 독립 계산 | 5개 사례에서 2,137개 입력에 대해 [Python 계산식](oracle.py), 기준 명세 및 생성 명세의 전후 판정을 대조 |
| 형식검증 | 동일 도메인에서 두 명세의 전후 판정을 각각 Z3로 비교 |
| 변이 검사 | 생성 명세의 부등호 19개를 각각 뒤집어 경계 반례 19개 검출 |
| 모델 기록 재생 | 연령 문장 16건씩 대조. Astra JSON은 기준 일치 16건, Apple 구조화 Catala는 일치 8건·의미 오류 6건·무효 2건 |

실제 개정 사례의 기대를 먼저 기록하고 후보 탐지를 채점하는 방법은 [개정 사례 평가](EVALUATION.md)에 있다. 그 평가에서 승인된 반례는 `{"case":"amendment",...}` 형식으로 위 승인 절차를 거친다.

경계 입력은 각 변수의 최솟값·최댓값과 비교값 및 양옆 정수를 조합해 생성한다. 단위 테스트의 성공은 법적 판단의 정확도를 뜻하지 않는다. 모델별 수치는 저장된 실험의 재현 결과이며 같은 입력을 다시 추론한 수치가 아니다. 자세한 내용은 [모델 비교의 한계](../experiments/cross_model/README.md)를 참고한다.

[CI](https://github.com/serithemage/law-semantic-diff/actions/workflows/verify.yml)에서 regression-results를 다운로드하면 사례 수, 승인 재확인 여부, 입력·모델 기록·기준 명세의 해시와 불일치 입력을 확인할 수 있다. 수집 단계의 초안은 14일, CI 보고서는 30일 보관한다.
