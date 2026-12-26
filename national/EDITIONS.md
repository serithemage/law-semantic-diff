# 법령 판본 갱신과 복구

[1단계 진행 상황](https://github.com/serithemage/law-semantic-diff/issues/1) · [연구용 판본 복원](README.md)

## MCP 응답 확인

- `article_text`와 `trace_references`는 원격 서버에서 서비스 판본을 읽는다. `edition.version`은 판본 ID, `as_of`는 판본 기준일, `checked_at`은 현행 목록을 마지막으로 대조한 UTC 시각이다. 조회 대상 법령의 시행일은 `effective`, 공식 원문은 `url`에 있다.
- `article_text`의 `body`는 현행 목록에서 수집한 본문이고 `listing`은 `현행`이다. `effective`는 법령 전체의 시행일, `article_effective`는 그 조문의 시행일, `upcoming`은 같은 조문의 시행 예정 문구다. 세 값의 뜻과 한계는 [조문별 시행일과 시행 예정 조문](#article-dates)에 있다.
- 아직 대조하지 않았거나 마지막 확인 후 48시간이 지나면 `stale`이 참이고 경고가 표시된다. 현행 여부를 공식 원문에서 다시 확인한다.
- 서비스 판본을 읽을 수 없으면 내장된 2026-12-13 연구판에 `fallback: true`를 표시한다. `experiment_results`는 서비스 판본과 무관하게 같은 연구판의 실험 결과를 반환한다. `compare_spec`은 요청에 포함된 조건식만 사용한다.

## 운영자 점검

서울 리전의 별도 비공개 S3 버킷에 판본을 보관한다. 로그의 365일 만료 규칙은 적용하지 않는다. 저장소 루트에서 다음과 같이 설정한다.

```sh
export AWS_PROFILE=roboco AWS_REGION=ap-northeast-2
export LAW_EDITION_BUCKET=$(aws cloudformation describe-stacks --stack-name LawDiffService \
  --query 'Stacks[0].Outputs[?OutputKey==`LawEditionBucket`].OutputValue | [0]' --output text)
uv run --locked --with boto3==1.45.3 python -m national.refresh verify
```

초기 구성 시에만 검증한 연구판 `national.sqlite`와 수집 당시의 `national-data/list.json`을 준비하고 `verify` 대신 `bootstrap`을 실행한다. 기존 포인터는 덮어쓰지 않는다.

## 현행 목록 대조

법제처에 등록된 실행 환경에서만 수집한다. 운영자가 `LAW_OC`를 갱신 프로세스에 제공한다. 키는 저장소, 로그, 명령 인수에 넣지 않는다.

```sh
uv run --locked --with boto3==1.45.3 python -m national.refresh refresh
```

목록이 같으면 확인 시각만 바뀐다. 변경이 있으면 해당 법령의 본문을 받아 전체 그래프를 재구성하고 법제처 목록을 다시 대조한다. 목록에서 법령이 사라지면 누락과 폐지를 구분하기 위해 중단한다. 운영자는 법제처에서 그 법령이 폐지되었거나 유효기간이 끝났는지 확인한다. 확인되면 법령 ID와 공식 근거를 [`national/retired.py`](retired.py)에 추가하고 수집 Lambda를 다시 배포한다. 다음 수집은 그 법령을 뺀 판본을 만든다. 이 파일에 없는 법령이 사라지면 수집은 계속 중단된다. 이전 판본은 보관되므로 빠진 법령의 문구는 `as_of`로 계속 읽을 수 있다.

현행 목록을 받은 뒤 법제처의 시행 예정 목록도 받는다. 시행 예정 목록이 직전 판본과 다르거나 본문을 받지 못한 시행 예정 판본이 남아 있으면, 현행 목록이 같아도 판본을 새로 만든다. 한 번의 실행에서 새로 받는 시행 예정 본문은 최대 200건이다. 나머지는 `pending`으로 기록하고 다음 실행에서 이어 받는다. 이 상한은 15분 제한이 있는 일일 수집이 처음 실행될 때 전체 목록(2026-12-18 기준 832건)을 한 번에 받지 않게 하려는 것이다.

시행 예정 목록 요청이 실패해도 현행 법령 갱신은 계속한다. 이때 직전 판본의 시행 예정 자료와 그 수집 시각을 그대로 옮기고 로그에 `Upcoming inventory held`와 예외 종류를 남긴다. 개별 본문 요청이 실패하면 그 판본만 `failed`로 기록하고 다음에 판본을 만들 때 다시 시도한다. 목록 요청이 처음 실패한 시각은 `current.json`의 `upcoming_held_since`에 남고 목록을 다시 받으면 지워진다. 실패가 48시간 이상 이어지면 현행 법령을 게시한 뒤 함수가 오류로 끝나 운영 경보가 울린다. 이때에도 서비스 판본과 확인 시각은 정상적으로 갱신된 상태다. 개별 본문 요청의 실패는 함수 오류로 집계되지 않으므로 로그의 `upcoming review`와 `held_versions`로 확인한다.

`editions/`와 `inventories/`에 저장한 두 파일을 다시 읽어 SHA-256과 무결성을 검사한다. 마지막에만 `current.json`을 조건부로 교체한다. 동시에 다른 작업이 판본을 바꾸면 최신 상태에서 다시 시작한다. 실패한 수집은 확인 시각을 갱신하지 않는다.

## 이전 판본 복구

먼저 포인터 이력을 확인한다. 마지막으로 정상 작동한 판본의 **current.json 버전 ID**를 사용한다. 데이터베이스의 체크섬과는 다르다.

```sh
aws s3api list-object-versions --bucket "$LAW_EDITION_BUCKET" --prefix current.json \
  --query 'Versions[].[LastModified,VersionId,IsLatest]'
uv run --locked --with boto3==1.45.3 python -m national.refresh rollback --version-id "$VERSION_ID"
uv run --locked --extra mcp python -m infra.smoke
```

복구 과정은 대상 판본을 다시 검증한 후 포인터만 변경한다. 원래 확인 시각을 유지한다. 자동 수집은 법제처 인증이 가능한 실행 환경과 실패 알림을 확인한 후 활성화한다.

## AWS Lambda 일일 수집

서울 리전의 `LawDiffRefresh` 스택은 조회 서버와 독립적으로 동작한다. 수집 전용 Lambda가 기본 인터넷 연결로 법제처에 요청한다. 인증 설정은 변동 출발지 IP를 허용해야 한다. 별도 VPC, 고정 IP, NAT 게이트웨이는 사용하지 않는다.

1. 위에서 설정한 `LAW_EDITION_BUCKET`을 사용한다. 서울 리전의 SSM SecureString `/lawdiff/refresh/oc`에 법제처 인증키를 준비한다.
2. `infra`에서 `npm ci`를 실행한다. 처음 만들 때만 아래 명령으로 예약이 꺼진 상태의 스택을 배포한다. 예약을 켜려면 `-c scheduled=true`를 추가한다.

   ```sh
   npx cdk deploy -a 'node refresh.js' LawDiffRefresh --parameters EditionBucket="$LAW_EDITION_BUCKET"
   ```

3. 수집 코드를 바꾼 뒤에는 저장소 루트에서 `bash infra/release_refresh.sh`로 배포한다. 조회 서버 이미지 갱신만으로는 수집 코드가 바뀌지 않는다. 이 명령은 다음 순서로 동작하며, 모든 검사를 통과해야 성공으로 끝난다.

   - 실행 중인 함수 코드를 내려받아 둔다. 예약 규칙의 현재 상태(켜짐 또는 꺼짐)를 읽어 그대로 유지한 채 스택을 배포한다.
   - 함수를 한 번 호출해 실제로 수집한다. 호출이 오류 없이 끝나고, 응답의 판본 ID·확인 시각·체크섬이 S3의 `current.json`과 같아야 한다.
   - 게시된 판본을 다시 내려받아 SHA-256과 내용을 검사한다(`national.refresh verify`).
   - 운영 조회 서버가 그 판본을 제공하는지 `infra.smoke`로 확인한다. 판본에 시행 예정 조문이 있으면 `upcoming.sample`에 적힌 조문을 실제로 읽는다.
   - 하나라도 실패하면 내려받아 둔 이전 코드를 함수에 다시 올리고 실패로 끝난다. 이때 스택의 템플릿과 실제 함수 코드가 달라지므로 원인을 고친 뒤 다시 배포한다. 실패한 실행이 판본을 게시했다면 아래 복구 절차로 `current.json`을 되돌린다.

   이 호출은 수동 실행이므로 30일 연속 예약 실행 기록에는 넣지 않는다.

EventBridge가 한국 시간 매일 오전 3시(UTC 18시)에 실행한다. 갱신 실패 시 마지막으로 게시한 판본을 유지한다. CloudWatch에서 함수 오류를 확인하고 알림을 받으려면 스택 출력의 `AlertTopic`에 수신처를 연결한다. 30일 연속 운영 여부는 `current.json` 버전별 확인 시각으로 판단한다.

<a id="compare"></a>
## 판본 비교 결과 읽기

2026-12-13 연구판부터 보관한다. 목록은 판본을 생성한 날을 표시한다. 데이터 변경 없이 확인만 한 날은 추가하지 않는다. 같은 날 두 번 게시하면 마지막 판본을 사용한다. 임의의 날짜로 보간하지 않는다.

운영자는 위의 버킷 설정과 연구판 복원 후 다음 명령을 실행할 수 있다.

```sh
uv run --locked --with boto3==1.45.3 python -m national.changes
uv run --locked --with boto3==1.45.3 python -m national.changes --law 전기사업법 --before 2026-12-13 --after 2026-12-18 --number 20
uv run --locked --with boto3==1.45.3 python -m infra.edition_check
```

- `before`와 `after`에 판본 ID, 법령일련번호, 공포일, 시행일과 원문 주소가 있다. `future`는 해당 법령의 시행일이 저장 기준일보다 늦음을 뜻한다. 같은 자리의 `upcoming`은 그 법령의 시행 예정 판본과 조문이다. 조문을 지정하면 그 조문만 표시한다. 시행 예정 조문은 `added`, `edited` 같은 비교 결과와 인용 경로에 넣지 않는다.
- 조문 변경 항목의 `before`, `after`에는 `article_effective`가 있다. 읽는 법은 [조문별 시행일과 시행 예정 조문](#article-dates)과 같다.
- `added`, `deleted`, `edited`는 저장된 조문을 비교한 결과다. 삭제 표지도 반영한다. 공백이나 개정 주석, 수집 방식의 차이도 문구 변경에 포함될 수 있다. 발췌문은 최대 600자이며 `offset`은 발췌 시작 위치다.
- 사라진 번호와 새 번호에서 제목과 본문이 정확히 한 번씩 일치하면 `moved`로 추정한다. 중복되거나 제목만 같으면 `review`와 후보 번호를 표시한다. 번호를 재사용하거나 제목과 본문이 모두 바뀐 경우에는 이동을 놓칠 수 있다.
- `link_added`, `link_removed`는 연결된 경로의 신설과 소실이다. 경로는 같고 분류만 달라지면 `link_reclassified`로 구분한다. 각 단계의 `evidence`에는 명시·추론 구분과 인용 근거가 있다. 대상 미확정 연결은 제외한다. 경로가 2만 개를 넘으면 범위를 줄여 다시 요청한다.
- `next_offset`이 있으면 해당 위치부터 조회한다. 한 번에 최대 25개 결과를 반환한다. 인용 경로의 개수는 법적 영향을 받는 조문 수가 아니다.

실제 판본 검사는 전기사업법, 공항시설법, 식물방역법 시행규칙과 신규 법령을 사용한다. 조문 이동 검토는 [2019년 지방자치법 제7조 발췌](../experiments/references/README.md)와 연구판 제10조를 사용한다. 2019년 전체 판본을 제공한다는 뜻은 아니다.

<a id="article-dates"></a>
## 조문별 시행일과 시행 예정 조문

응답에는 서로 다른 날짜 세 가지가 있다. `promulgated`는 공포일이다. `effective`는 법령 판본 전체의 시행일이다. `article_effective`는 한 조문의 시행일이며 `date`, `status`, `future`, `basis`로 구성된다.

`article_effective.status`가 `known`인 경우는 하나뿐이다. 법제처 본문 응답(`lawService`, `target=eflaw`)이 그 조문에 `조문변경여부` `Y`를 표시했고 `조문시행일자`가 유효한 날짜일 때다. 2026-12-18에 가축전염병 예방법의 세 판본으로 확인한 바로는, 이 응답의 `조문시행일자`는 모든 조문에서 판본 시행일과 같은 값이다. 그 시행일에 실제로 바뀌는 조문은 `조문변경여부`로만 구분된다. 그래서 표시가 없는 조문에 판본 시행일을 조문 시행일로 붙이지 않는다. `future`는 `date`가 판본 기준일보다 늦다는 뜻이다.

`status`가 `unknown`이면 `date`와 `future`는 비어 있고 `basis`에 이유가 있다. 이유는 세 가지다. 첫째, 수집 기록이 없다. 2026-12-13과 2026-12-18 판본 전체, 그리고 그 뒤 판본에서도 본문이 바뀌지 않아 다시 받지 않은 법령이 여기에 해당한다. 법령은 현행 목록에서 일련번호나 시행일이 바뀌어 본문을 다시 받을 때 기록이 생긴다. 둘째, 법제처 응답이 그 조문을 해당 시행일에 바뀌는 조문으로 표시하지 않았다. 이 문구가 언제부터 시행됐는지는 수집하지 않는다. 셋째, 시행일이 9999년으로 표시되어 있다. 2026-12-18 시행 예정 목록에 이런 판본이 14건 있었고 확정된 날짜로 취급하지 않는다.

`upcoming`은 법제처 시행 예정 목록(`lawSearch`, `target=eflaw`, `nw=2`)에서 온다. `versions`는 그 법령의 시행 예정 판본이고 `articles`는 각 판본에서 바뀌는 것으로 표시된 조문이다. 표시가 `N`인 조문은 보관하지 않는다. 표시가 없는 조문은 보관하되 시행일을 `unknown`으로 둔다. 하나의 공포가 여러 날짜에 나뉘어 시행될 수 있으므로 판본은 `법령ID-법령일련번호-시행일자` 형식의 `version`으로 구분한다. `article_text`에 이 값을 `upcoming_version`으로 주면 시행 예정 문구 전체를 읽을 수 있고 응답의 `listing`은 `시행예정`이 된다. 현행 본문에 없고 시행 예정 판본에만 있는 조문을 `upcoming_version` 없이 조회하면 오류 문구에 해당 `version`이 표시된다.

`upcoming.status`는 `collected`, `partial`, `unknown` 중 하나다. `partial`은 `held_versions`에 적힌 판본의 본문을 아직 받지 못했다는 뜻이며 그 판본의 조문은 목록에 없다. `unknown`은 그 판본을 만들 때 시행 예정 자료를 수집하지 않았다는 뜻이다. 2026-12-13, 2026-12-18 판본과 내장 연구판이 `unknown`이다. `collected_at`은 시행 예정 목록을 받은 시각이며 `edition.checked_at`보다 오래될 수 있다.

다음 한계가 있다.

- 시행 예정 조문은 현행 본문, 인용 그래프, 판본 간 비교 결과에 들어가지 않는다. 시행 예정 문구가 만드는 인용 관계는 추적하지 않는다.
- 부칙의 적용례와 경과조치는 수집하지 않는다. 표시된 날짜에 어떤 사안부터 적용되는지는 공식 원문의 부칙에서 확인한다.
- 조문 단위로만 기록한다. 한 조문 안에서 항이나 호만 먼저 시행되는 경우를 구분하지 않는다.
- 법제처 목록이 시행예정으로 분류했지만 시행일이 이미 지난 판본이 있다. 2026-12-18 목록에 9건 있었다. 이런 판본은 받은 그대로 보관하고 `future`를 거짓으로 표시한다.
- `조문변경여부`의 의미는 위에 적은 한 법령의 세 판본에서 관찰한 결과다. 법제처가 정의를 문서로 제공한 것은 아니므로 `known`도 공식 원문으로 확인해야 한다.

SQLite에서 조문별 기록은 `article_date`, 시행 예정 판본과 조문은 `upcoming_law`, `upcoming_node`에 있다. 기존 `law`, `node`, `edge`의 구조와 내용은 바뀌지 않는다. 이 세 테이블이 없는 판본은 위의 `unknown`으로 읽는다.
