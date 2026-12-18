# 대한민국 법령 의존성 그래프

[서비스 판본 갱신과 복구](EDITIONS.md) · 아래 수치와 재현 절차는 연구 고정판 기준이다.

2026년 12월 13일에 법제처 공동활용 API가 **현행**으로 반환한 중앙 법령 5,643건을 대상으로 한 조 단위 스냅샷이다. 헌법, 법률, 대통령령, 총리령·부령 및 규칙 등을 포함한다. 행정규칙, 자치법규, 판례, 조약, 별표 파일, 부칙과 연혁 전체는 분석 대상에서 제외했다. 따라서 명시적으로 연결되지 않은 규정에도 법률상 영향이 있을 수 있다.

## 범위

| 측정값 | 건수 |
|---|---:|
| 현행 목록과 연결한 법령 | 5,643 / 5,643 |
| 조문 및 무번호 본문 항목 | 206,634 |
| 명시적 인용에서 연결한 관계 | 401,951 |
| 정의 용어 사용 후보 | 89,173 |
| 위임 대상 후보 | 44,614 |
| 연결한 관계 합계 | 535,738 |
| 그중 법령 간 관계 | 310,542 |
| 서로 다른 법령 간 방향쌍 | 79,362 |
| 대상 미확정으로 분리한 관계 | 13,510 |

[유형별 집계](summary.json)에서 12,181건은 본문이 ‘삭제’로 시작하고 256건은 본문이 비어 있다. 번호 보존을 위해 해당 노드를 남겼다. 조 번호가 없는 본문 26건은 0으로 구분했다. 연결된 외향 관계가 있는 법령은 5,507건이다. 한 조문에서 동일한 대상·유형의 인용은 대표 문구로 축약한다. 서로 다른 관계 유형이나 정의 용어는 별도 집계하므로 관계 수는 고유 조문 쌍의 수와 다르다.

## 오프라인 사용

저장소 루트에서 다음을 실행한다. 이미 national.sqlite가 있다면 첫 명령을 생략한다. --download는 없는 파일만 [GitHub Releases](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13)에서 내려받는다. 네 파일이 national/snapshot에 있으면 오프라인으로 복원할 수 있다. 압축본은 약 55 MiB, 복원하면 약 344 MiB다. 기본 사용에는 인증키가 필요 없다.

```sh
uv run --locked python -m national.portable national.sqlite --download
uv run --locked python -m national.check national.sqlite
uv run --locked python -m national.explorer national.sqlite national.html
```

national.html을 브라우저에서 열고 법령명을 검색한다. 왼쪽은 선택한 법령을 참조하는 법령, 오른쪽은 선택한 법령이 참조하는 법령이다. 숫자를 누르면 조문 쌍과 유형을 볼 수 있다. 이 화면은 법령 간 연결만 표시한다. 같은 법령 안의 관계와 근거 문구는 아래 명령으로 조회한다.

```sh
uv run --locked python -m national.query 공직선거법 16 --depth 3
uv run --locked python -m national.query 지방자치법 10 --reverse --depth 2 --limit 50
uv run --locked python -m national.query 개인정보보호법 2 --reverse --inferred
```

기본은 명시적 참조만 추적한다. --inferred는 추론 후보를 추가한다. --reverse는 특정 조문을 바꿀 때 검토할 인용자 방향이다. 각 도착점에 최단 경로 하나만 반환한다. 같은 거리에서는 명시적 참조를 먼저 탐색한다. truncated가 참이면 결과 수를 늘려야 한다. 법령 전체를 가리키는 노드는 조 번호 대신 '*'를 쓴다. 법령명만 나온 인용을 모든 조항에 전파하지 않는다.

## 판정 수준

- **명시**는 조 번호, 법령명이나 약칭, 법·영 등 참조 표지에서 연결한 결과다. 예외·준용·제재·요건·인용 분류는 가까운 문구에 따른 휴리스틱이다. 문장 범위, 준용의 재준용, 생략된 법령명과 같은 조·항, 개별 적용일, 범위 인용 등에서 오류가 생길 수 있다.
- **추론**은 같은 법령 안의 정의 문구와 용어 사용 또는 대통령령·부령 위임 문구와 명칭이 일치하는 하위 법령을 연결한다. 정확한 수임 조항을 입증하지 않는다. 근거를 찾지 못한 직접 참조는 edge.dst가 NULL이며 detail에 남긴다.
- **모델 검토**는 [GPT-6.3-Astra 표본](reviews/) 두 건이다. 공직선거법 제16조 → 제28조는 주민등록 연속성에 조건부 영향이 있다. 제16조 → 제3조는 ‘선거인명부’에 ‘선거인’이 들어간다는 이유만으로 의존성을 인정하기 어려웠다. 단어 경계 처리를 보완해 후자를 후보에서 제외했다. 모델의 인용문이 실제 본문에 존재하는지 검사한다. 두 건은 정확도 추정용 무작위 표본이 아니다.
- **형식검증**은 [별도로 작성한 명세](../experiments/slicing/README.md)에만 적용한다. 그래프만으로 특정 개정에 따라 권리나 의무가 바뀐다고 단정하지 않는다.

현재 스냅샷에서 공직선거법 제16조 → 제28조 → 제22조 → 지방자치법 제10조 경로를 확인했다. [이전 연혁 실험](../experiments/references/README.md)의 지방자치법 제7조와 구분한다. 법령 ID와 일련번호, 시행일을 함께 보관한다.

```sh
uv run --locked python -m national.review 001725:16 001725:28 national/reviews/16-28.json
```

새 조문 쌍은 새 결과 경로와 --live를 지정한다. 이때 두 조문을 Codex CLI로 GPT-6.3-Astra에 전송한다. 복원과 기본 테스트는 모델을 호출하지 않는다.

## 데이터 출처와 재수집

[법제처 공동활용](https://open.law.go.kr/LSO/openApi/guideResult.do)의 lawSearch에서 target=law, nw=3으로 전 페이지를 수집하고 총건수와 고유 ID 수를 검사했다. [legalize-kr 고정판](https://github.com/legalize-kr/legalize-kr/tree/325ccb98a77793892148cff3916654fc328e0219/kr)의 파일 5,793개 중 ID·일련번호·시행일이 맞고 본문 검사를 통과한 4,829개를 사용했다. 나머지 현행 법령 814개의 본문은 법제처 lawService의 target=eflaw에 MST와 efYd를 지정해 취득했다. 법령 ID 및 시행일이 일치하는지 확인했다. korean-law-mcp의 get_law_text로 공직선거법 제16·22·28조, 지방자치법 제10조, 개인정보 보호법 제2조, 정당법 제22조의 핵심 문구 6개를 대조했다.

다음은 로컬 재수집 예다. LAW_OC가 설정된 셸에서 실행한다. 수집기에는 공개 필드만 저장하고 curl의 표준입력으로 키를 전달한다. Git 파일보다 새 판본은 API 호출이 필요하다. 법제처 목록이 바뀌므로 기존 결과를 그대로 재현하려면 오프라인 압축본을 사용한다.

```sh
export LAW_OC
mkdir -p national-data
curl -fsSL https://codeload.github.com/legalize-kr/legalize-kr/tar.gz/325ccb98a77793892148cff3916654fc328e0219 -o national-data/laws.tgz
tar -xzf national-data/laws.tgz -C national-data --strip-components=1
uv run --locked python -m national.collect national-data/list.json
uv run --locked python -m national.sync national-data
uv run --locked python -m national.build national-data national-data/new.sqlite
```

SQLite에서 law는 법령 메타데이터, node는 조문과 법령 전체 노드, edge는 방향·관계·근거, interlaw는 법령 간 집계 뷰다. 키는 법령ID:조번호 형식이다. 각 압축 파일의 SHA-256은 [manifest](snapshot/sha256.json)에 있다.
