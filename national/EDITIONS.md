# 법령 판본 갱신과 복구

[1단계 진행 상황](https://github.com/serithemage/law-semantic-diff/issues/1) · [연구용 판본 복원](README.md)

## MCP 응답 확인

- `article_text`와 `trace_references`는 원격 서버에서 서비스 판본을 읽는다. `edition.version`은 판본 ID, `as_of`는 판본 기준일, `checked_at`은 현행 목록을 마지막으로 대조한 UTC 시각이다. 조회 대상 법령의 시행일은 `effective`, 공식 원문은 `url`에 있다.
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

목록이 같으면 확인 시각만 바뀐다. 변경이 있으면 해당 법령의 본문을 받아 전체 그래프를 재구성하고 법제처 목록을 다시 대조한다. 목록에서 법령이 사라지면 누락과 폐지를 구분하기 위해 중단한다. 법령 ID와 공식 폐지 근거를 검토한 뒤 기준 목록을 별도로 변경해야 한다.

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
2. `infra`에서 `npm ci`를 실행한다. 아래 첫 명령은 예약이 꺼진 상태로 배포한다. 두 번째 명령으로 한 번 수집하고 응답의 확인 시각을 S3와 대조한다.

   ```sh
   npx cdk deploy -a 'node refresh.js' LawDiffRefresh --parameters EditionBucket="$LAW_EDITION_BUCKET"
   aws lambda invoke --function-name lawdiff-refresh --cli-read-timeout 920 /tmp/lawdiff-refresh-result.json
   ```

3. 예약을 활성화하려면 배포 명령에 `-c scheduled=true`를 추가한다. 이후 배포할 때도 이 옵션을 유지한다. 조회 서버 이미지 갱신만으로는 수집 코드가 바뀌지 않는다.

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

- `before`와 `after`에 판본 ID, 법령일련번호, 공포일, 시행일과 원문 주소가 있다. `future`는 해당 법령의 시행일이 저장 기준일보다 늦음을 뜻한다. 현행 목록에 없는 시행 예정안이나 조문별 경과조치는 별도로 수집하지 않는다.
- `added`, `deleted`, `edited`는 저장된 조문을 비교한 결과다. 삭제 표지도 반영한다. 공백이나 개정 주석, 수집 방식의 차이도 문구 변경에 포함될 수 있다. 발췌문은 최대 600자이며 `offset`은 발췌 시작 위치다.
- 사라진 번호와 새 번호에서 제목과 본문이 정확히 한 번씩 일치하면 `moved`로 추정한다. 중복되거나 제목만 같으면 `review`와 후보 번호를 표시한다. 번호를 재사용하거나 제목과 본문이 모두 바뀐 경우에는 이동을 놓칠 수 있다.
- `link_added`, `link_removed`는 연결된 경로의 신설과 소실이다. 경로는 같고 분류만 달라지면 `link_reclassified`로 구분한다. 각 단계의 `evidence`에는 명시·추론 구분과 인용 근거가 있다. 대상 미확정 연결은 제외한다. 경로가 2만 개를 넘으면 범위를 줄여 다시 요청한다.
- `next_offset`이 있으면 해당 위치부터 조회한다. 한 번에 최대 25개 결과를 반환한다. 인용 경로의 개수는 법적 영향을 받는 조문 수가 아니다.

실제 판본 검사는 전기사업법, 공항시설법, 식물방역법 시행규칙과 신규 법령을 사용한다. 조문 이동 검토는 [2019년 지방자치법 제7조 발췌](../experiments/references/README.md)와 연구판 제10조를 사용한다. 2019년 전체 판본을 제공한다는 뜻은 아니다.
