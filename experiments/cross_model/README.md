# GPT-6.3-Astra와 Apple 모델의 독립 명세 대조

[기존 16개 입력](../benchmark/README.md)에서 JSON 생성 모델만 교체했다. 원문은 각 입력으로 사용한 한국어 요약 또는 발췌를 뜻한다. 전체 법령과 부칙을 수집해 해석하는 실험은 아니다.

- [GPT-6.3-Astra](generate.py)는 Codex CLI 0.177.4에서 모델 ID를 gpt-6.3-astra로 지정했다. 입력마다 새 임시 디렉터리에서 읽기 전용 세션을 사용했다. 요청에는 지시문과 문장 하나만 넣었다. [JSON 응답](astra.jsonl)에 원문과 생성 스크립트의 SHA-256을 기록했다.
- Apple Foundation Models는 [이전의 구조화 Catala 응답](../dual/structured.jsonl)을 그대로 사용했다. 모델이 하한과 연산자를 선택하고 Swift가 코드를 작성했다. 이 응답의 Catala 실행 검사는 [기존 실행 기록](https://github.com/serithemage/law-semantic-diff/actions/runs/49072612531)을 참조한다.
- 두 명세가 모두 유효하면 Z3로 0~120세 정수 범위에서 전후를 각각 비교한다. [결과](report.json)의 reference.witness에서 left_only는 Astra에서만, right_only는 Apple에서만 참인 나이다. reference.json과 reference.catala는 각 명세와 기존 기준값의 차이다. 빈 객체는 차이가 없다는 뜻이다.
- [역검증](check.py)은 각 명세를 한국어로 변환한다. 예를 들어 개정 전 25세 이상, 개정 후 18세 초과로 복원한다. 복원문을 다시 파싱해 원래 명세가 보존됐는지 확인하고 입력에서 별도로 읽어낸 조건과 비교한다. 기준값이나 다른 모델의 결과는 이 과정에 사용하지 않는다.

## 역검증 판정

| 값 | 뜻 |
|---|---|
| match | 인식한 두 시점의 연령 조건이 모두 의미상 일치한다. |
| conflict | 연산자가 명확한 조건의 판정이 다르거나, 연산자가 생략된 구절의 숫자가 다르다. |
| review | 두 시점 구분이 불확실하거나 하한 포함 여부가 생략됐다. |
| invalid | 모델 응답을 명세로 읽을 수 없다. |

이 검사는 정규식으로 제한된 문형을 인식한다. 연령 외 요건, 다른 조문, 예외와 적용 시점은 판단하지 않는다. 정규식이 알아보지 못하는 한정 표현이 있으면 일치를 잘못 보고할 수 있다. 두 모델 모두 같은 해석 오류를 낼 수 있다. 기준값은 기존 실험에서 직접 정리한 값이며 전문가 검토를 거치지 않았다.

[기존 생성기 사본](original.py.txt)은 저장된 응답의 스크립트 해시 검사용이다. 새 실행에는 [현재 생성기](generate.py)를 사용한다.

## 재현

저장소 루트에서 저장 응답을 재채점한다. 모델 호출은 없다.

```sh
uv run --locked python -m experiments.cross_model.check --check
```

아래 명령은 입력 문장을 Codex를 통해 GPT-6.3-Astra에 전송한다. 첫 명령은 로컬 Apple Intelligence와 Swift도 필요하다. 두 번째 명령은 기존 16개 입력을 새로 생성한다. 세 번째는 새 응답과 기존 Apple 출력을 대조한다.

```sh
uv run --locked python -m experiments.cross_model.check --live examples/model/vote.txt
uv run --locked python -m experiments.cross_model.generate trial.jsonl
uv run --locked python -m experiments.cross_model.check trial.jsonl
```

단건 실행에서 종료 코드 0은 양쪽과 입력의 일치, 1은 불일치, 2는 명세 생성·파싱 실패, 3은 원문 검토 필요를 뜻한다. 기준값은 단건 실행에서 사용하지 않는다. --check는 저장된 분석 결과의 재현 여부를 검사한다.

## 측정 결과

| 출력 | 기준과 동등 | 기준과 다름 | 무효 | 원문 일치 | 원문 충돌 | 원문 검토 필요 |
|---|---:|---:|---:|---:|---:|---:|
| Astra JSON | 16 | 0 | 0 | 10 | 0 | 6 |
| Apple Catala | 8 | 6 | 2 | 4 | 4 | 6 |

두 명세 모두 유효한 입력은 14개였다. 8개는 두 명세와 기준이 모두 일치했고, 6개는 개정 후 하한 포함 여부가 달랐다. 예를 들어 candidate/long에서 18세는 Astra에서는 자격을 충족하고 Apple에서는 충족하지 않는다. 두 모델이 같은 오답을 낸 사례는 없었다. 별도 단위 테스트에서 두 모델에 같은 경계 오류를 주입했을 때 원문 대조가 이를 검출했다.

실제 불일치 6건 중 원문 대조만으로 4건을 검출했다. vote05/short와 adult/short에는 하한 포함 여부가 생략되어 검토를 요청했다. 이 두 건을 포함해 짧은 문구 6개는 Astra가 기준값을 맞혔어도 원문만으로 확인할 수 없었다.

Apple 모델의 이전 JSON 직접 생성 결과는 기준과 일치한 10개, 오류 2개, 무효 4개였다. 이번 Astra 결과는 동일한 소규모 입력에서 1회 측정했다. 모델별 실행 환경, 출력 형식, 프롬프트가 완전히 통제되지 않았으므로 일반적인 모델 성능 순위로 해석하지 않는다.
