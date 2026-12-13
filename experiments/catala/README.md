# 명세 언어 결정 기록

## 결정

현재 목표는 자격 판정이 바뀌는 입력을 찾는 것이다. **JSON DSL을 기준 명세로 유지하고 Z3로 전후 차이를 검증한다.** 법률 문구와 예외를 함께 검토해야 하는 대표 사례는 Catala로 한 번 더 작성해 대조한다. 두 구현의 독립성을 위해 JSON에서 Catala 규칙을 자동 생성하지 않는다.

이 선택은 현행 DSL이 지원하는 정수 비교와 명시적 예외에 한정한다. 의무·금지 충돌이나 기관 간 교환이 실제 요구가 되면 아래 결정을 다시 검토한다.

## 같은 사례에 적용한 비교

가상 지원법은 연소득 상한을 5천만 원 미만에서 4,500만 원 미만으로 내린다. 시행 전과 기존 수급자의 시행 후 첫 90일에는 종전 기준이 적용된다. 기존 수급자 중 연소득이 4,500만 원인 사람은 89일에는 자격을 유지하고 90일에는 잃는다.

| 후보 | 위 사례의 표현 | 검증에 필요한 작업 | 선택 |
|---|---|---|---|
| JSON DSL + Z3 | 종전·개정 기준을 참조하고 부칙 조건에 따라 하나를 선택 | 허용 범위 내 신규·상실 식의 만족 여부와 반례를 계산 | 기준 명세와 검증기 |
| [Catala](https://book.catala-lang.org/en/5-4-definitions-exceptions.html) | 새 기준에 이름을 붙이고 부칙을 예외로 선언 | 입력별 전후 판정을 실행한다. 이번 구현에서 전체 영역 탐색은 Z3가 담당한다 | 독립 실행 명세 |
| [LegalRuleML 1.0](https://docs.oasis-open.org/legalruleml/legalruleml-core-spec/v1.0/legalruleml-core-spec-v1.0.html) | 일반 규정과 부칙을 별도 규칙으로 식별하고 근거 조문, 적용 기간, 우선관계를 XML로 교환 | 해석 방식과 실행 엔진을 정하고 규칙 변환의 의미 보존을 검사해야 한다 | 교환 수요가 생길 때 재검토 |
| [Defeasible Deontic Logic](https://www.governatori.net/papers/2013/jpl2013permission.pdf) | 상충하는 결론에 대해 예외 규칙의 우선관계를 둔다. 지급 의무까지 다루려면 그 의무를 정한 조항이 필요하다 | 사용할 논리 체계와 충돌 처리 방식을 선정하고 추론 결과를 전후로 비교해야 한다 | 의무·허용·금지 검증 시 재검토 |

마지막 두 후보는 문헌으로 비교했다. 자격 미충족만으로 지급 금지를 도출하지 않는다. 예외가 충돌하면 현행 JSON의 중첩 순서만으로 법적 우선순위를 결정할 수 없다.

## 재현 방법

저장소 루트에서 Docker와 uv로 실행한다. [실행 코드](check.py)는 Catala 1.3.2의 고정 이미지(linux/amd64, 압축 약 922 MB)를 사용한다. GitHub Actions의 Verify amendments를 수동 실행해도 된다.

```sh
uv run --locked python -m experiments.catala.check
```

[Catala 명세](rules.catala_en)에는 자격 규칙만 작성했다. Python이 경계 입력으로 테스트를 만들고 각 결과를 Z3에서 같은 입력으로 고정한 종전·개정 식과 대조한다. Catala 실행 오류, 출력 누락, 불일치가 발생하면 중단한다.

- [가상 부칙](../../examples/transition.json)은 소득 4개, 기존 여부 2개, 시행일 기준 일수 4개의 조합이다.
- [지방선거](../../examples/election/local_2022.json)는 [공직선거법 제16조 제3항](https://www.law.go.kr/lsLinkCommonInfo.do?lsJoLnkSeq=1030718725)과 [제18790호 부칙](https://www.law.go.kr/lsRvsDocListP.do?lsId=001725)을 일부 모델링했다. 연령 4개, 시행 전후 2개, 주민등록 일수 2개, 이진 조건 3개의 조합이다. 플래그를 독립적으로 변화시키므로 실제로 불가능한 조합도 포함될 수 있다.

두 명세가 같은 법 해석 오류를 공유할 수 있다. 경계 입력 비교는 모든 정수 입력에 대한 동등성 증명이나 법률 전문가의 검토를 대신하지 않는다.

## 실행 결과

[GitHub Actions 실행 기록](https://github.com/serithemage/law-semantic-diff/actions/runs/49071692464)에서 Catala 1.3.2와 Z3의 판정 320건이 모두 일치했다.

| 모델 | 입력 조합 | 전후 판정 일치 |
|---|---:|---:|
| 가상 지원법 | 32 | 64/64 |
| 공직선거법 | 128 | 256/256 |
