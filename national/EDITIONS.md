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

`infra/refresh.js`는 조회 서버와 분리된 수집 스택을 만든다. 초기 배포 시 규칙은 꺼져 있다. 고정 IP는 규칙이 꺼져 있어도 비용이 발생한다. 기존 조회용 이미지 배포는 수집 함수의 코드를 변경하지 않는다.

1. 위에서 설정한 `LAW_EDITION_BUCKET`을 사용한다. 서울 리전 SSM의 `/lawdiff/refresh/oc`에 인증키를 SecureString으로 준비한다.
2. `infra`에서 `npm ci`를 실행하고 아래 명령으로 배포한다. 출력의 `LawApiSourceIp`를 법제처에 추가한다. `AlertTopic`에 운영자 알림 수신처를 연결한다.

   ```sh
   npx cdk deploy -a 'node refresh.js' LawDiffRefresh --parameters EditionBucket="$LAW_EDITION_BUCKET"
   ```

3. 수동 점검 시 `lawdiff-refresh-egress`에 `{"action":"open"}`을 보내고 성공한 뒤 `lawdiff-refresh`를 실행한다. 함수 응답과 S3의 확인 시각을 대조한다. 성공 여부와 관계없이 종료 시 `lawdiff-refresh-egress`에 `{"action":"close"}`를 전달해 NAT 게이트웨이를 삭제한다.
4. 정상 동작을 확인한 뒤 같은 배포 명령에 `-c scheduled=true`를 추가한다. 이후 수집 스택을 배포할 때도 이 옵션을 유지한다.

한국 시간 02:50에 NAT 게이트웨이를 준비하고 03:00에 갱신을 시작한다. 매시 25분에 전용 게이트웨이가 남아 있으면 삭제한다. 15분 내에 갱신하지 못하면 마지막으로 게시한 판본을 유지한다. S3 트래픽은 게이트웨이 엔드포인트를 사용한다. CloudWatch에서 수집·네트워크 함수 오류를 확인하고, 30일 연속 운영 여부는 `current.json` 버전별 확인 시각으로 판단한다.
