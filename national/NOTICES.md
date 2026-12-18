# 변경 통지와 공개 개정안 비교

[4단계 진행 상황](https://github.com/serithemage/law-semantic-diff/issues/4) · [판본 비교 결과 읽기](EDITIONS.md#compare)

`national/notify.py`는 보관된 두 판본의 차이를 구독자별 통지 묶음으로 만들고, 공개된 개정안 문안을 현행 판본과 비교한다. 이 도구는 통지를 계산해 로컬 저장소에 기록할 뿐이다. 이메일, 메신저, SNS로 보내지 않고 LLM을 호출하지 않는다. 통지는 검토 후보이며 법적 영향을 단정하지 않는다.

## 구독과 통지 생성

판본 버킷 설정은 [운영자 점검](EDITIONS.md)과 같다. 저장소 루트에서 실행한다. `--store`를 생략하면 현재 폴더의 `notices.sqlite`를 쓴다.

```sh
uv run --locked python -m national.notify subscribe reviewer-01 전기사업법
uv run --locked python -m national.notify subscribe reviewer-02 공직선거법 제16조 제28조
uv run --locked python -m national.notify unsubscribe reviewer-02 공직선거법 제28조
uv run --locked --with boto3==1.45.3 python -m national.notify run --after 2026-12-18 --before 2026-12-13
uv run --locked python -m national.notify outbox --subscriber reviewer-01
```

- 조문을 지정하지 않으면 법령 전체를 구독한다. 법령 전체 구독은 같은 법령의 조문 구독을 포함한다. 구독자 이름은 임의의 식별자다. 개인정보 처리 방침이 정해지기 전에는 이메일 주소나 실명을 넣지 않는다.
- `run`은 활성 구독을 `--after` 판본까지 한 번 전진시킨다. 구독자와 법령마다 마지막으로 처리한 판본을 기억하고 그 판본부터 비교한다. `--before`는 처음 처리하는 구독에만 적용한다. `--before`가 없으면 첫 실행은 통지 없이 `--after` 판본을 시작점으로 기록한다(`skipped`의 `baseline`).
- `unsubscribe` 이후의 `run`은 해당 구독의 통지를 만들지 않는다. 이미 기록한 통지와 마지막 처리 판본은 지우지 않는다. 다시 구독하면 마지막 처리 판본부터 이어서 비교한다.
- 법령을 특정할 수 없거나 조문이 두 판본 모두에 없으면 `errors`에 표시하고 그 구독자·법령의 처리 판본을 전진시키지 않는다. 구독을 고친 뒤 다시 실행하면 놓친 구간부터 비교한다.

## 통지 읽기

`outbox`의 각 항목은 통지 하나와 그 통지를 만든 보고서의 메타데이터다.

- `notice.change`는 [판본 비교](EDITIONS.md#compare)의 분류와 같다. `before`, `after`에 변경 문구 또는 인용 경로가 있고 각 경로에 법령일련번호, 시행일, 원문 주소가 있다. 시행일이나 공포일만 달라지면 `dates` 통지가 생긴다.
- `notice.basis`가 `text`이면 문구 변경, `explicit`이면 명시적 인용의 변화, `inferred`이면 정의 용어나 위임 명칭으로 추론한 연결에만 의존하는 후보다. 보고서는 추론 후보를 `result.inferred_candidates`에 따로 담는다.
- `notice.related`는 변경된 조문을 인용하는 조문이다. `citing_explicit`과 `citing_inferred`로 나누며 조문당 최대 25건이다. `truncated`가 참이면 `national.query`로 전체를 조회한다. 삭제·이동·검토 대상은 변경 전 판본의 인용자도 함께 표시한다.
- `type`이 `correction`이면 같은 대상에 대해 이전에 보낸 통지가 있다는 뜻이다. `corrects`는 그 통지의 ID다. `relation`이 `reverted`이면 이전 통지 전의 상태로 돌아갔고 `revised`이면 다시 바뀌었다. 도구는 오류 정정과 새 개정을 구분하지 못한다. 두 경우 모두 이전 통지를 참조한다.
- `report`에는 보고서 ID, 도구 버전, 입력 명세(법령, 조문, 두 판본의 ID와 체크섬, 비교 옵션), 검토 상태가 있다.

## 중복 방지

통지 ID는 대상(조문 또는 인용 경로)과 변경 전후 상태의 해시다. 판본 날짜는 ID에 넣지 않는다. 따라서 같은 변경은 어느 판본 쌍에서 계산해도 ID가 같다.

원장(ledger)은 구독자에게 기록한 통지를 순서대로 보관한다. 대상의 현재 상태가 그 구독자에게 마지막으로 알린 상태와 같으면 기록하지 않는다. 다르면 이전 통지를 참조하는 정정 통지를 기록한다. 같은 판본 쌍을 다시 실행하거나, 이미 처리한 판본보다 오래된 판본을 지정하면 `already_processed`로 건너뛴다. 겹치는 판본 쌍을 지정해도 각 구독은 마지막 처리 판본부터 이어서 비교한다. 원장 기록과 처리 판본 갱신은 한 트랜잭션이다.

`deliver`를 `run` 없이 직접 호출하면 이 연속성이 보장되지 않는다. 예를 들어 이미 알린 변경이 넓은 판본 쌍 안에서 원래대로 돌아가면 두 판본 사이에 차이가 없어 통지가 생기지 않는다.

## 보고서 재현

보고서는 기록된 입력과 도구 버전에만 의존한다. 생성 시각은 넣지 않는다. 다른 검토자는 보고서 파일 하나로 같은 결과를 다시 만들 수 있다.

```sh
uv run --locked python -m national.notify export "$REPORT_ID" > report.json
uv run --locked python -m national.notify review "$REPORT_ID" reviewed --reviewer reviewer-03
uv run --locked --with boto3==1.45.3 python -m national.notify replay report.json | cmp - report.json
```

`replay`는 `inputs`에 기록된 판본을 체크섬으로 내려받아 다시 계산하고 결과를 출력한다. 출력이 입력 파일과 바이트 단위로 같지 않으면 종료 코드 1을 반환한다. 도구 버전이 다르면 계산하지 않고 중단한다. `review` 블록은 사람이 남긴 기록이므로 그대로 옮긴다. 계산 결과만 대조하려면 `result_sha256`을 본다. 검토 상태는 `unreviewed`, `in_review`, `reviewed`다. 2026-12-13 연구판은 체크섬 대신 로컬 `national.sqlite`를 사용하므로 [복원 절차](README.md)의 검사를 먼저 실행한다.

## 공개 개정안 비교

공개된 개정안 문안 또는 직접 작성한 가상 개정안을 현행 판본과 비교한다. 결과를 저장소에 기록하지 않고 통지하지 않는다.

```json
{
  "law": "공직선거법",
  "visibility": "public",
  "kind": "hypothetical",
  "articles": [
    {"number": "제15조", "text": "① 17세 이상의 국민은 대통령 및 국회의원의 선거권이 있다."},
    {"number": "제400조", "title": "신설", "text": "제15조를 준용한다."},
    {"number": "제279조", "delete": true}
  ]
}
```

```sh
uv run --locked python -m national.notify amendment amendment.json > amendment-report.json
uv run --locked python -m national.notify replay amendment-report.json | cmp - amendment-report.json
```

- `visibility`가 `public`이 아니면 거부한다. 비공개 초안은 지원하지 않는다. `kind`가 `published`이면 `source.url`에 공개 출처가 있어야 한다. 도구는 주소의 내용을 확인하지 않는다. 공개 여부는 입력한 사람이 보증한다.
- 기준 판본은 MCP의 `article_text`와 같은 방식으로 고른다. `--as-of`가 없으면 가장 최근 서비스 판본, 버킷 설정이 없으면 2026-12-13 연구판이다. MCP와 달리 서비스 판본을 읽지 못하면 연구판으로 대체하지 않고 중단한다. 보고서에 기록할 판본이 달라지기 때문이다.
- 출력의 `amendment.label`과 `amendment.hypothetical`이 가상 개정안임을 표시한다. `result.after.edition.not_in_force`는 개정안 쪽이 시행 중인 판본이 아님을 뜻한다.
- 조문을 지정한 문안으로 통째로 바꾼다. `title`을 생략하면 현행 제목을 유지한다. 공백 차이도 문구 변경으로 본다.
- 개정 전후 모두 [그래프 구축](build.py)과 같은 추출 규칙으로 이 법령의 인용을 다시 계산한 뒤 [판본 비교](changes.py)를 깊이 1로 실행한다. `amendment.graph_check.not_rebuilt`는 저장된 연결 중 다시 계산하지 못한 건수다. 0이 아니면 그 연결의 변화는 보고되지 않을 수 있다. 약칭 목록이 없는 연구판에서 약칭 인용이 이에 해당한다. 다른 법령이 신설 조문을 인용하는 연결과 2단계 경로는 계산하지 않는다.

## 저장소 교체

`SqliteStore`는 구독, 구독별 처리 판본, 원장, 보고서를 SQLite 파일 하나에 둔다. `run`과 `deliver`는 `scopes`, `cursor`, `advance`, `latest`, `record`, `save_report`, `outbox`, `transaction`만 호출한다. 배포 방식이 정해지면 같은 메서드를 가진 객체로 바꾼다. 전달 채널은 `outbox --since`로 원장 순번 이후의 항목을 읽고 자신이 보낸 마지막 순번을 따로 관리해야 한다.

MCP 도구는 아직 연결하지 않았다. 연결할 때는 `amendment`를 읽기 전용 도구로, `replay`를 보고서 검증 도구로 노출하고 구독 변경은 인증된 사용자에 한정한다.

## 사람이 결정할 사항

다음은 코드로 정하지 않았다. 결정 전에는 해당 기능을 켜지 않는다.

- **시범 사용자** — 누가 어떤 법령을 구독하는지, 검토 시간과 놓친 조문 수를 기존 절차와 어떻게 비교하는지.
- **비공개 초안** — 접근 권한, 저장 기간, 외부 모델 전송 여부. 결정 전까지 `visibility: public`만 받는다.
- **전달 채널과 주기** — 이메일·메신저 등 채널, 발송 주체, 실패 시 재전송, 추론 후보를 기본으로 보낼지 여부.
- **구독자 정보** — 식별자와 연락처의 보관 위치, 보관 기간, 구독 해제 후 원장 삭제 여부. 원장에는 현재 시각을 기록하지 않는다.
- **재구독 기준** — 다시 구독했을 때 마지막 처리 판본부터 이어서 알릴지, 재구독 시점부터 새로 시작할지. 현재는 이어서 알린다.
- **검토 상태의 권한** — 누가 `reviewed`로 바꿀 수 있는지, 보고서 작성자와 검토자를 분리할지.
- **운영 저장소** — 로컬 SQLite를 대체할 저장소와 백업. AWS 리소스는 추가하지 않았다.
