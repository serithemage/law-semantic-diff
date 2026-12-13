# GPT-6.3-Astra 복합 명세 실험

한국어 규정과 변수 사전을 [프롬프트](prompt.txt)에 붙여 입력마다 한 번씩 GPT-6.3-Astra에 전달했다. 모델이 JSON DSL의 조건, 조항 이름과 참조, 예외 및 적용 순서를 직접 작성했다. 변수명·단위·허용 범위와 문법은 사람이 지정했다. [응답](runs/)에는 원문 그대로의 출력과 요청 해시를 저장했다. 빈 임시 디렉터리에서 Codex CLI 0.177.4를 읽기 전용으로 실행했다. 모델에 기준 명세나 이전 출력은 제공하지 않았다.

## 기준과 비교한 결과

| 입력 | 평가한 조건 | 기준 명세 | 전후 동등 | 경계 변경 검출 |
|---|---|---|---|---|
| [가상 급여](inputs/benefit.json) | 연령 완화와 소득 상한 축소 | [급여](../../examples/benefit.json) | 2/2 | 4/4 |
| [피선거권](inputs/candidacy.json) | 제16조 항별 연령 변경 | [연령](../../examples/election/candidacy_2022.json) | 2/2 | 3/3 |
| [지방선거](inputs/local.json) | 국적·주민등록 특례·별도 시행일 | [지방선거](../../examples/election/local_2022.json) | 2/2 | 4/4 |
| [가상 지원법](inputs/transition.json) | 소득법 참조와 90일간 종전 규정 유지 | [경과조치](../../examples/transition.json) | 2/2 | 5/5 |
| [가상 장려금](inputs/grant.json) | 정지 상태, 특례 승인, 부정 신청 제외의 우선순위 | [장려금](grant_reference.json) | 2/2 | 3/3 |

[공직선거법 사례의 출처와 해석 범위](../../examples/election/README.md)는 기존 실험을 따른다. 두 사례는 같은 개정을 서로 다른 범위로 요약한 입력이다. 나머지는 가상 규정이다. 전문 해석이나 임의의 법령에 대한 정확도를 추정할 수 없다.

### 판정 방법

[검증기](../../lawdiff/engine.py)는 생성본과 기준본의 이름을 각각 해석해 수식으로 만든다. 개정 전과 후를 분리하고 각 시점에서 한쪽만 참인 입력을 양방향으로 찾는다. 양방향 모두 해가 없으면 선언한 정수 범위에서 동등하다. 조항 이름이나 구조는 달라도 된다. 누락·순환 참조, 범위 변경, 판정 실패는 동등으로 처리하지 않는다.

출력의 errors는 모델과 기준 사이의 차이다. candidate_only는 생성본에서만, reference_only는 기준본에서만 자격을 충족하는 입력이다. amendment는 생성본 안에서 개정으로 인한 변화다. 예를 들어 가상 지원법은 시행 당일 연소득 4,500만 원인 신규 신청자의 자격이 사라진다. 기존 수급자는 89일까지 보호되고 90일부터 제외된다.

[경계 실험](mutations.py)은 생성본의 부등호 하나씩 포함 여부를 뒤집어 원래 생성본과 비교한다. 19건에서 모두 해당 경계값을 갖는 반례를 찾았다. 별도 테스트에서는 보호 기간을 하루 연장하거나 특례가 부정 신청 제외보다 우선하도록 바꿔 오류 검출을 확인했다. 이는 검증기에 주입한 오류이며 실제 모델 오류로 집계하지 않는다.

## 재현

저장소 루트에서 저장 응답을 검사하고 검증된 단일 명세를 새 파일로 내보낸다. 아래 명령은 모델을 호출하지 않는다.

```sh
uv run --locked python -m experiments.compound.check
uv run --locked python -m experiments.compound.mutations
uv run --locked python -m experiments.compound.check --case transition --export verified.json
uv run --locked lawdiff.py verified.json
```

새 입력은 [입력 예제](inputs/transition.json)처럼 domain, fields, source를 작성한다. 첫 명령은 입력 파일의 전체 내용을 GPT-6.3-Astra에 전송하며 로그인된 Codex CLI가 필요하다. 두 번째 명령에서 별도의 기준 명세와 비교한다.

```sh
uv run --locked python -m experiments.compound.generate experiments/compound/inputs/transition.json trial.json
uv run --locked python -m experiments.compound.check --custom experiments/compound/inputs/transition.json trial.json examples/transition.json
```

검증 종료 코드는 동등 0, 의미 불일치 1, 입력·검증 오류 2다. --export는 전후 모두 동등할 때만 새 파일을 쓴다. 기본 CI는 저장 응답을 재검사하며 새 추론을 하지 않는다.
