# 같은 개정문에서 독립적으로 생성한 연령 명세 비교

[법률 4개의 입력 16개](../benchmark/README.md)를 사용했다. 모델 호출마다 별도 프로세스와 Apple Foundation Models 세션을 만들었다. 각 세션에는 한국어 문장과 출력 지시만 제공했다. 상대의 출력과 정답은 제공하지 않았다. 같은 모델을 쓰므로 두 출력의 오류가 서로 독립이라고 가정할 수 없다.

## 실제 실행 결과

JSON은 한 번 생성한 결과를 세 실험에 공통으로 사용했다. 총 64회 호출했다. 같은 입력의 재시도 결과로 실패를 교체하지 않았다.

| 생성 방식 | 기준과 동등 | 의미 오류 | 비교 불가 |
|---|---:|---:|---:|
| [JSON 직접 생성](responses.jsonl) | 10 | 2 | 4 |
| [Catala 직접 생성](responses.jsonl) | 0 | 0 | 16 |
| [Catala 정규식 제약](guided.jsonl) | 0 | 0 | 16 |
| [Catala 구조화 생성](structured.jsonl) | 8 | 6 | 2 |

직접 생성은 Python 등 허용하지 않은 구문을 반환했다. 정규식 제약 방식은 응답 거부 4건과 기타 프로세스 오류 12건이 있었다. 오류 원인은 세부 기록이 없어 확인하지 못했다. 구조화 방식에서는 모델이 각 버전의 비교 연산자와 정수를 선택하고 Swift가 Catala 정의 두 줄로 조립했다. 이 방식의 의미 오류 6건은 모두 개정 후의 ‘이상’을 ‘초과’로 바꾼 경우다.

**JSON과 구조화 Catala를 짝지으면** 16개 중 10개를 비교할 수 있었다. 4개는 서로 동등하고 기준과도 일치했다. 6개는 서로 달랐다. 나머지 6개는 JSON 형식 오류 4개, 구조화 응답 거부 2개다. 비교 불가를 일치로 처리하지 않았다.

- candidate/short에서 JSON은 18 → 25, Catala는 25 → 18로 생성됐다. 18세는 개정 전에는 JSON에서만, 개정 후에는 Catala에서만 자격을 충족한다. 기준은 Catala와 일치한다.
- vote05/short에서는 두 명세가 서로 달랐고 둘 다 틀렸다. 불일치 자체는 어느 쪽이 맞는지 알려주지 않는다.
- 두 명세가 같은 오답을 내는 경우도 테스트했다. 기준값이 없는 새 문장에서는 이 오류를 자동으로 발견하지 못한다.

[개별 결과](report.json)의 json과 catala 항목은 각각 기준값과의 차이다. 빈 객체는 일치를 뜻한다. witness는 두 명세 사이의 차이다. left_only는 왼쪽에서만, right_only는 오른쪽에서만 참인 나이다. 명세끼리 비교할 때는 JSON이 왼쪽이다. 기준과 비교할 때는 기준이 오른쪽이다.

## 검증 범위와 실행

허용 문법은 age 변수 하나, 0~120 정수 하한, > 또는 >= 연산자, 전후 판정 두 개다. 완전한 법령 텍스트의 다른 요건은 검증하지 않는다. 허용된 두 Catala 정의만 고정된 스코프에 넣는다. Z3로 전후 각각 차집합을 양방향으로 검사한다. --native 옵션은 Catala 인터프리터로 모든 나이를 실행해 파서 해석도 별도로 확인한다.

저장소 루트에서 실행한다. 새 입력 생성에는 Apple Intelligence가 활성화된 Mac과 Swift가 필요하다.

```sh
uv run --locked python -m experiments.dual.live examples/model/vote.txt
uv run --locked python -m experiments.dual.check --check
uv run --locked python -m experiments.dual.check --native --check
```

첫 명령은 새 입력 한 건을 두 세션에 보내며 기본값은 구조화 Catala다. 종료 코드 0은 동등, 1은 불일치, 2는 형식 또는 생성 실패다. 두 번째는 저장된 결과의 재현 여부를 검사한다. 세 번째는 Docker도 필요하다. 기본 CI는 재현 여부, 수동 워크플로는 실제 Catala 실행도 검사한다. --strict는 모든 실험의 모든 쌍이 기준과 일치해야 성공하므로 현재 기록에서는 실패한다.

새로 측정하려면 비어 있는 디렉터리를 사용한다. 아래 명령은 모델을 총 64번 호출한다.

```sh
mkdir new-trial
uv run --locked python -m experiments.dual.generate new-trial/responses.jsonl
uv run --locked python -m experiments.dual.generate --guided new-trial/guided.jsonl
uv run --locked python -m experiments.dual.generate --structured new-trial/structured.jsonl
uv run --locked python -m experiments.dual.check new-trial
```

## 실행 기록

[GitHub Actions](https://github.com/serithemage/law-semantic-diff/actions/runs/49072612531)에서 구조화 Catala 14개를 각각 121개 나이와 전후 두 시점에 실행했다. 3,388개 판정이 파서의 연산자·하한 해석과 모두 일치했다. 이 검사는 모델이 원문을 잘못 해석한 경우에도 통과할 수 있다.

추가로 가상의 30세 → 28세 문장을 단건 명령으로 실행했다. 구조화 Catala가 두 하한을 올바르게 생성했으나 JSON 배열 형식이 잘못되어 종료 코드 2로 중단했다. 이 별도 점검은 16개 입력의 통계에서 제외했다.
