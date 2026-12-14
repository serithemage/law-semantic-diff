# 변경 이력

소프트웨어는 `vX.Y.Z`, 법령 데이터는 `data-YYYY-MM-DD` 태그로 구분합니다. 날짜는 한국 시간 기준입니다.

## 미출시

- [법령 검토 하네스](harness/README.md)를 추가했습니다. GitHub 이슈에서 검토용 초안을 만들고 승인된 사례의 회귀 검사, 경계 입력 대조, 변이 검사와 모델 재생 결과를 CI에 기록합니다.

- 비개발자용 Claude·ChatGPT(Codex)·Gemini 데스크톱 및 모바일 안내를 추가했습니다. [웹 보고서](https://serithemage.github.io/law-semantic-diff/#clients)에서 작업 요청문을 복사할 수 있습니다.

- 법령 검토, 실행 오류, 기능·연구 제안, 사용 질문을 위한 [GitHub 이슈 양식](https://github.com/serithemage/law-semantic-diff/issues/new/choose)과 비공개 보안 신고 링크를 추가했습니다.

## [v0.1.0](https://github.com/serithemage/law-semantic-diff/releases/tag/v0.1.0) · 2026-12-14

첫 소프트웨어 릴리스입니다. 가상 개정안을 입력해 영향 후보를 찾고, 명세의 판정 차이를 검증하는 과정을 재현할 수 있습니다.

### 추가

- JSON DSL과 Z3로 개정 전후의 자격 조건을 대조합니다. 규칙 참조, 예외, 경과조치, 신규 자격과 자격 상실 반례를 지원합니다.
- [전국 법령 그래프](national/README.md)에서 조문을 양방향으로 탐색합니다. [가상 개정 실험](impact/report.md)에서 분석한 후보 33건의 판정과 조건별 반례를 공개합니다.
- [GitHub Pages](https://serithemage.github.io/law-semantic-diff/)에 연령·국적 조건 비교, 판정별 필터, 법령 지도와 CSV·JSON 다운로드를 제공합니다.
- [ChatGPT·Claude 연결 가이드](docs/clients.md)와 읽기 전용 MCP 도구 4개를 제공합니다. 조문 조회, 참조 추적, 저장된 실험 결과 조회, 사용자 조건식 비교를 지원합니다.
- 모델 명세 독립 생성, 한국어 역검증, Catala 교차 검증 등 [실험별 실행 절차](experiments/README.md)를 정리했습니다.

### 실행 환경과 제한

- Python 3.12 이상과 uv를 사용합니다. MCP는 선택 의존성입니다. 기존 `lawdiff.py` 명령도 사용할 수 있습니다.
- 전국 그래프를 사용하는 기능은 [별도 데이터](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13)가 필요합니다. `uv run --locked python -m national.portable national.sqlite --download`로 가져와 복원할 수 있습니다.
- 공용 MCP 서버는 운영하지 않습니다. ChatGPT 웹과 Claude 원격 연결에는 별도의 연결 환경이 필요합니다.
- 판정은 모델과 입력 범위에 한정됩니다. [근본적인 한계](https://serithemage.github.io/law-semantic-diff/#limitations)를 먼저 확인하세요.

## [data-2026-12-13](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13) · 2026-12-13

- 법제처 현행 목록의 중앙 법령 5,643건에서 조문 및 무번호 본문 항목 206,634개를 수집했습니다.
- 명시적 참조 401,951건과 추론 후보 133,787건을 연결했습니다. 대상 미확정 참조 13,510건은 별도로 기록했습니다.
- 법령, 조문, 연결, 메타데이터를 압축 파일 4개로 배포하고 SHA-256 해시를 제공합니다. [출처와 이용 조건](NOTICE.md)을 확인하세요.
