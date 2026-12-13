# 실험과 명세 작성 가이드

각 실험 폴더에 코드, 입력, 결과와 실행 설명을 모았다. 명령은 저장소 루트에서 실행한다.
기존 루트의 개별 실험 스크립트는 `uv run --locked python -m experiments.<실험>.<모듈>`로 실행한다.

| 실험 | 실행 모듈 |
|---|---|
| [선거 연령 소급 검증](../examples/election/README.md) | `experiments.election` |
| [연령 하한 벤치마크](benchmark/README.md) | `experiments.benchmark.age`, `experiments.benchmark.formalize` |
| [Catala 비교](catala/README.md) | `experiments.catala.check` |
| [이중 생성](dual/README.md) | `experiments.dual.check`, `experiments.dual.live`, `experiments.dual.generate` |
| [모델 간 검증](cross_model/README.md) | `experiments.cross_model.check`, `experiments.cross_model.generate` |
| [복합 규칙](compound/README.md) | `experiments.compound.check`, `experiments.compound.generate`, `experiments.compound.mutations` |
| [변수 자동 추출](discovery/README.md) | `experiments.discovery.benchmark`, `experiments.discovery.check`, `experiments.discovery.generate` |
| [참조 추적](references/README.md) | `experiments.references.graph`, `experiments.references.check` |
| [의존성 분석](slicing/README.md) | `experiments.slicing.check`, `experiments.slicing.sources` |

## 개정 전후 판정 비교

같은 사람에게 개정 전후의 자격 요건을 적용해 결과가 바뀌는 사례를 찾는다.
Python 3.12 이상과 uv가 필요하다.

```sh
uv run --locked lawdiff.py examples/benefit.json
```

## 가상 지원금 개정안

만 나이 기준을 65세 이상에서 63세 이상으로 낮춘다. 동시에 연소득 기준을
5천만 원 미만에서 4,500만 원 미만으로 낮춘다. 두 조건을 모두 충족해야 한다.

| 실행에서 찾은 사례 | 개정 전 | 개정 후 |
|---|---|---|
| 만 63세, 연소득 0원 | 제외 | 지급 |
| 만 65세, 연소득 4,500만 원 | 지급 | 제외 |

두 번째 사례는 “기존 수급자가 모두 자격을 유지한다”라는 가정을 반박한다.
기존 수급자 보호가 개정 목표라면 다음 명령으로 검사한다. 이 예제에서는 종료 코드 1이 정상이다.

```sh
uv run --locked lawdiff.py examples/benefit.json --fail-on lost
```

## 명세 작성과 결과 해석

[예제](../examples/benefit.json)를 복사해 다음 세 항목을 작성한다.

- `domain`은 변수별 정수 범위다. 양 끝값을 포함한다. 예제의 나이는 0~120세, 연소득은 0~10억 원이다.
- `before`와 `after`는 각각 개정 전후의 자격 조건이다. 참이면 지급하고 거짓이면 제외한다.
- 비교식은 `["age", ">=", 65]` 형태다. 연산자는 <, <=, ==, !=, >=, > 중 하나다.
  `{"all": [조건, ...]}`, `{"any": [조건, ...]}`, `{"not": 조건}`으로 결합한다.

Z3가 공통 범위 안에서 두 식을 따로 검사한다.

| 키 | 검사식 |
|---|---|
| gained | 개정 후 충족 ∧ 개정 전 미충족 |
| lost | 개정 전 충족 ∧ 개정 후 미충족 |

각 결과는 조건을 만족하는 사례 한 건이다. 사례는 실행 환경에 따라 달라질 수 있다.
해가 없으면 null을 출력한다. 두 방향 모두 해가 없을 때만 equivalent가 true다.
종료 코드는 기본 0, 지정한 변경 감지 시 1, 입력 오류나 판정 실패 시 2다.
`--fail-on`은 lost, gained, change(양방향 중 하나)를 지원한다.

## 검증과 한계

```sh
uv run --locked python -m unittest -v
uv run --locked ruff check .
uv run --locked ruff format --check .
```

테스트는 6개 규칙의 순서쌍 36개에 대해 각 25개 입력을 Python으로 전수 계산한다.
변화의 유무와 Z3가 반환한 사례가 올바른 집합에 속하는지 검사한다.
가상 지원금 사례와 오류 처리, 종료 코드도 검사한다.

기본 예제는 사람이 작성한 명세를 사용한다. 원문 해석의 정확성, 시행일과 경과조치,
실제 영향 인구는 검증 범위 밖이다. 두 명세가 모두 지급 대상을 누락해도 서로 동등할 수 있다.

## 실제 개정 사례

[공직선거법 연령 요건 소급 검증](../examples/election/README.md)에서 2020년과 2022년 개정의 근거와 결과를 확인할 수 있다.

```sh
uv run --locked python -m experiments.election
```

## 참조와 예외

명세에 선택 항목 `rules`를 추가하면 `{"ref":"조항명"}`으로 다른 규칙을 참조한다.
누락되거나 순환하는 참조는 미사용 규칙에서도 오류다.
`{"base": A, "unless": B, "then": C}`는 B가 참이면 C만, 거짓이면 A만 적용한다.

- [지방선거 사례](../examples/election/local_2022.json)는 [공직선거법 제16조 제3항](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1030718725)의 연령·국적·주민등록 요건을 모델링한다.
  종전 규정 유지 시나리오와 실제 개정 시나리오를 비교한다. days_from_effect는 2022년 1월 18일 기준 경과 일수다. 0부터 새 기준을 적용한다.
  special_return은 공무로 국외에 파견됐다가 선거일 전 60일보다 늦게 귀국한 경우다.
  이때는 일반적인 60일 기준 대신 명부작성기준일부터 선거일까지 연속 등록 여부(registered_since_roll)를 쓴다.
  플래그는 1이 참이다. 날짜와 플래그 간 사실관계는 입력자가 확인한다. 결격 사유와 구역 변경 등은 제외했다.
- [가상 법령 두 개](../examples/transition.json)는 지원법이 소득법을 참조하는 경우다.
  시행일을 0일로 잡으면 연소득 4,500만 원 이상 5천만 원 미만인 신규 신청자는 0일부터, 기존 대상자는 90일부터 제외된다.
  참조 대상은 한 명세 안에 직접 선언한다. 법령 데이터베이스를 자동 조회하지 않는다.

## 한국어 예문에서 명세 추출

[예문](../examples/model/vote.txt)은 조문을 요약한 두 문장이다. 개정 전후의 포괄적 하한(이상)만 다룬다.
macOS 26에서 Apple Intelligence 모델과 Swift를 사용할 수 있으면 다음을 실행한다.

```sh
uv run --locked python -m experiments.benchmark.formalize examples/model/vote.txt examples/election/vote_2020.json
```

모델은 예문에서 두 숫자를 추출한다. Python이 정수 범위와 키를 검사하고
각 하한을 비교식으로 만든다. Z3가 전후 각각을 사람이 작성한 기준과 대조한다.
다르면 반례와 함께 중단한다. 기준 자체의 오류나 문장의 법적 해석은 사람이 검토한다.
`--record 새파일.json`으로 검증한 응답과 입력 SHA-256을 저장한다.
`--replay 파일.json`은 입력 해시를 확인한 후 저장된 응답을 검증한다.
해시는 입력 변경 감지용이며 응답의 출처를 인증하지 않는다.

## 자동 검증

`bash verify.sh`는 GitHub Actions의 push 및 pull_request 검사와 같은 명령이다.
테스트에는 484개 연령 조합, 부칙 경계, 참조 오류, 잘못된 모델 출력이 포함된다.
Linux에서는 저장한 응답을 재생한다. Swift 코드와 실제 모델 추론은 Mac에서 별도로 확인한다.
선거 사례에서 자격 상실이 발생하거나 가상 경과조치에서 신규 자격이 발생하면 실패한다.
새 선거 명세는 examples/election 아래 JSON으로 추가한다. 그 밖의 정책은 verify.sh에 명시한다.

## 연령 하한 벤치마크

[법률 4개의 개정 사례와 실측 결과](benchmark/README.md)를 확인하려면 `uv run --locked python -m experiments.benchmark.age`를 실행한다.

## 명세 언어 선택

[후보 비교와 결정 근거](catala/README.md)에서 Catala, LegalRuleML, Defeasible Deontic Logic의 용도를 비교한다.
기준 명세는 JSON DSL로 관리하고 Z3로 검증한다.
Catala로 별도 작성한 두 사례를 대조하려면 Docker 환경에서 `uv run --locked python -m experiments.catala.check`를 실행한다.

## LLM이 생성한 두 명세의 의미 비교

[독립 생성 실험과 실패 사례](dual/README.md)를 참고한다. 기존 실험을 재현하려면 `uv run --locked python -m experiments.dual.check --check`를 실행한다.
Apple Intelligence를 지원하는 Mac에서는 `uv run --locked python -m experiments.dual.live examples/model/vote.txt`로 한 문장을 새로 검증할 수 있다.

## 모델 간 비교와 한국어 역검증

[GPT-6.3-Astra와 Apple 모델 비교](cross_model/README.md)에서 명세의 한국어 복원문과 입력 조건을 대조한다.
저장된 결과는 `uv run --locked python -m experiments.cross_model.check --check`로 검증한다. 새 입력을 처리하는 --live 옵션은 원문을 GPT-6.3-Astra에 전송한다.

## 복합 명세 생성

[GPT-6.3-Astra 복합 규정 실험](compound/README.md)은 연령·소득, 예외, 다른 규정 참조와 경과조치를 다룬다. 저장된 5개 응답을 검증하려면 `uv run --locked python -m experiments.compound.check`를 실행한다.

## 변수 사전 없는 명세 생성

[조문 발췌에서 변수·범위·참조를 추출한 실험](discovery/README.md)을 재현하려면 `uv run --locked python -m experiments.discovery.benchmark`를 실행한다. 저장된 GPT-6.3-Astra 응답을 사용한다.

## 참조 조문 재귀 수집

[공직선거법과 지방자치법의 참조 그래프](references/README.md)에서 수집 경로와 누락 범위를 확인한다.
`uv run --locked python -m experiments.references.check`는 저장된 두 GPT-6.3-Astra 명세를 대조한다.

## 의미 기반 의존성 분석

[조항별 영향과 법률 간 파급 사례](slicing/README.md)를 보려면 `uv run --locked python -m experiments.slicing.check`를 실행한다. 명세의 참조 경로, 규칙이 바뀌면 판정이 달라질 가능성, 특정 개정이 일으킨 실제 판정 차이를 구분한다.
