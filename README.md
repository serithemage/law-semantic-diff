# Law Semantic Diff

[소프트웨어 릴리스](https://github.com/serithemage/law-semantic-diff/releases/latest) · [장기 로드맵](ROADMAP.md) · [변경 이력](CHANGELOG.md) · [실험 결과 보기](https://serithemage.github.io/law-semantic-diff/) · [법령 연결 지도](https://serithemage.github.io/law-semantic-diff/map.html) · [후보 33건의 판정 근거](impact/report.md) · [데이터 다운로드](https://github.com/serithemage/law-semantic-diff/releases/tag/data-2026-12-13)

법령을 개정하면 어떤 조건에서 누구의 판정이 바뀔까? 이 연구용 프로토타입은 대한민국 법령의 참조 경로를 찾아 **같은 입력에서 개정 전후의 결과가 달라지는 사례**를 제시한다.

> **검증 범위** · Z3는 주어진 조건식과 입력 범위 안에서 판정의 차이를 찾는다. 실제 사건에 적용하기 전에 [프로젝트의 근본적인 한계](#프로젝트의-근본적인-한계)를 확인한다.

<a id="chatgpt와-claude에서-사용하기"></a>

## 비개발자를 위한 시작 안내 · Claude, ChatGPT(Codex), Gemini

**개발 경험이 없다면 아래 [재현하기](#재현하기) 명령 대신 이 섹션부터 읽어 주세요.** [앱별 안내와 복사 버튼](https://serithemage.github.io/law-semantic-diff/#clients)에서 질문과 조문 33건을 함께 복사하세요. 아래 파일용 요청문은 CSV를 첨부한 뒤 사용하세요.

MCP는 AI가 법령 조회·검증 도구를 불러 쓰게 하는 연결 방식입니다.

**로컬 실행에는 원격 서버나 로그인 키가 필요 없습니다.** 각자 컴퓨터에 MCP 서버와 법령 데이터베이스를 설치하세요. [로컬 설치 방법](docs/clients.md#setup)에 따라 Claude Desktop, Claude Code 또는 Codex에 등록하면 앱이 서버를 직접 실행합니다. 기본 연결 방식(STDIO)에서는 외부 포트를 열 필요가 없습니다.

**ChatGPT 일반 채팅은 로컬 MCP에 직접 연결할 수 없습니다.** 컴퓨터에서 Codex를 사용하세요. 로컬 설정에서는 법령 조회와 Z3 검증이 내 컴퓨터에서 실행되지만, 질문과 도구 실행 결과는 AI 서비스에 전송될 수 있습니다.

**ChatGPT 웹·Gemini**에서는 [개인 로그인 키로 OAuth 연결](docs/remote.md#oauth)을 설정하세요. ChatGPT의 맞춤 MCP 직접 연결은 웹 전용입니다.

**Claude 모바일에서 법령을 조회하려면** 운영자가 발급한 토큰으로 [원격 MCP를 등록](docs/remote.md#mobile)하세요. 웹에서 한 번 등록하면 같은 계정의 iPhone·Android 앱에서 사용할 수 있습니다. 개인 컴퓨터를 켜 둘 필요가 없습니다.

| 앱 | 컴퓨터에서 | 휴대폰에서 |
|---|---|---|
| Claude | [Cowork](docs/clients.md#desktop)에서 요청하고 로컬 실행이 필요하면 Code로 전환 | [웹에서 등록한 원격 커넥터 사용](docs/clients.md#claude-mobile) |
| ChatGPT | [Work 또는 Codex](docs/clients.md#chatgpt)에서 로컬 작업 폴더 선택 | [Work](docs/clients.md#chatgpt-mobile)에서 파일 분석 또는 Remote로 기존 Codex 작업 열기 |
| Gemini | [Mac의 Task](docs/clients.md#gemini)에서 결과 파일 분석 | [모바일 앱](docs/clients.md#gemini-mobile)에서 웹에서 연결한 앱 선택 또는 파일 첨부 |

**휴대폰만 있거나 설치 없이 시작하려면** [results.csv 내려받기](https://serithemage.github.io/law-semantic-diff/results.csv) → 새 대화의 ＋ 또는 클립 → 파일 첨부 → 첫 번째 요청문을 사용하세요. 파일만으로는 새 조문을 조회하거나 검증기를 실행할 수 없습니다. 한국에서 Gemini를 사용할 때도 이 방법을 권합니다.

<details>
<summary>모든 앱 · 첨부한 파일에 질문하기</summary>

```text
첨부한 results.csv가 보이지 않으면 파일을 요청해 줘.
파일을 읽을 수 있으면 status별 행 수를 세고, ‘판정 변화’ 중 review가 비어 있지 않은 행의 article, review, reason을 근거로 설명해 줘.
‘근거 부족’을 ‘영향 없음’으로 해석하지 말고, 실제 개정과 가상 실험을 구분해 줘.
```

</details>

<details>
<summary>Claude Desktop · Cowork에 설치 요청하기</summary>

```text
내 컴퓨터의 Claude Desktop에 Law Semantic Diff를 읽기 전용으로 연결해 줘.
먼저 이 작업이 내 컴퓨터에서 실행되고 명령 실행과 설정 변경이 가능한지 확인해 줘.
가능하면 https://github.com/serithemage/law-semantic-diff 의 v0.1.0을 전용 폴더에 준비해 줘.
https://github.com/serithemage/law-semantic-diff/blob/main/docs/clients.md#setup 의 직접 설정 절차에 따라 uv와 데이터베이스를 준비하고 national.mcp_check로 네 도구를 검사해 줘.
national.mcp_server --claude-config로 내 경로에 맞는 설정을 만들고, 변경 내용을 보여 준 뒤 내 승인 후에만 적용해 줘.
기존 Claude 설정은 먼저 백업하고 다른 서버는 보존해 줘. 기존 키나 설정 파일 전체를 대화에 출력하지 마.
외부에 서버를 열지 마. 권한이 없으면 중단하고 내가 누를 다음 버튼을 알려 줘.
검사 성공과 앱 연결 완료를 구분하고 재시작 후 확인 방법을 알려 줘.
```

</details>

<details>
<summary>ChatGPT 데스크톱 · Codex에 설치 요청하기</summary>

```text
이 컴퓨터의 ChatGPT 데스크톱 앱에서 Codex가 Law Semantic Diff 도구를 쓰도록 설정해 줘.
먼저 로컬 폴더와 명령 실행 권한을 확인하고, 클라우드 작업이라면 로컬 Codex로 전환하는 방법만 알려 줘.
https://github.com/serithemage/law-semantic-diff 의 v0.1.0을 전용 폴더에 준비해 줘.
https://github.com/serithemage/law-semantic-diff/blob/main/docs/clients.md#setup 의 직접 설정 절차대로 uv와 데이터베이스를 준비하고 national.mcp_check로 네 도구를 검사해 줘.
설정을 바꾸기 전에 변경 내용을 보여 주고 내 승인을 받아 줘. 기존 설정은 백업하고 다른 서버와 비밀값은 보존하되 출력하지 마.
Codex의 로컬 MCP에 law-semantic-diff를 STDIO 방식으로 등록해 줘.
명령은 uv의 절대 경로, 인수는 --directory 프로젝트절대경로 run --locked --extra mcp python -m national.mcp_server 순서야.
외부 서버는 열지 마. 직접 등록할 수 없다면 Settings → MCP servers → Add server에 넣을 값과 재시작 방법을 알려 줘.
```

</details>

<details>
<summary>Gemini · Task에 분석과 연결 가능 여부 확인 요청하기</summary>

```text
Law Semantic Diff의 실험 결과를 Gemini에서 사용하고 싶어.
먼저 첨부한 results.csv에서 공직선거법과 국민투표법이 연결된 사례를 찾아 쉽게 설명해 줘.
내 계정에서 확인할 수 있는 범위에서 맞춤 앱 연결 가능 여부도 알려 줘. 확인할 수 없으면 그렇게 말해 줘.
이미 승인된 Law Semantic Diff 도구가 있으면 experiment_results를 실행해 파일 집계와 대조해 줘.
도구가 없다면 파일 분석 결과만 표시해 줘. GitHub 주소를 MCP 서버로 등록하거나 외부 서버를 열지 마.
```

</details>

<details>
<summary>설치 후 · 실제 도구 호출 확인하기</summary>

```text
Law Semantic Diff의 experiment_results 도구를 실제로 호출해 줘.
후보 수와 판정 변화 건수를 알려 주고, 호출할 수 없으면 연결되지 않았다고 말해 줘.
```

</details>

연결이 성공하면 `experiment_results` 도구의 실행 표시와 함께 후보 33건, 판정 변화 6건이 나옵니다. 비밀번호나 비공개 사건 자료를 대화에 넣지 마세요. [설치와 문제 해결](docs/clients.md) · [원격 연결 안내](docs/remote.md)

## 누구에게 유용할까?

법령 개정으로 **누가 새로 혜택을 받고, 누가 기존 자격을 잃는지** 검토하거나 함께 확인할 조문을 찾는 사람에게 유용하다. 지금은 연구자가 실험을 재현하고 입법·정책 전문가가 검토할 사례를 선별하는 데 적합하다.

| 사용자 | 검토할 질문 |
|---|---|
| 국회의원·보좌진 | 한 조문의 연령 기준을 바꾸면 어느 법률의 자격 요건까지 달라질까? |
| 국회입법조사처·국회 법제실 | 개정 취지와 달리 기존 권리를 잃는 사례나 예외가 빠진 조문은 없을까? |
| 법제처·법제 담당자 | 상위법 개정 시 어떤 시행령과 시행규칙을 함께 살펴봐야 할까? |
| 중앙부처·지자체 정책 담당자 | 지원금 기준과 경과조치를 바꾸면 기존 수급자의 자격은 언제 달라질까? |
| 변호사·법무법인 | 핵심 조항을 직접 인용하거나 다른 조문을 거쳐 준용하는 규정은 무엇일까? |
| 기업 법무·컴플라이언스 조직 | 규제 변경에 따라 어떤 근거 조문과 내부 규정을 대조해야 할까? |
| 법학·AI·형식검증 연구자와 개발자 | 모델이 ‘이상’을 ‘초과’로 잘못 옮겼을 때 어떤 입력이 오류를 드러낼까? |
| 시민단체·언론 | 개정안의 영향을 받는 집단을 설명할 구체적인 사례와 근거는 무엇일까? |

[법령 연결 지도](https://serithemage.github.io/law-semantic-diff/map.html)에서 참조 관계를 따라가거나 [가상 지원금 예제](experiments/README.md#가상-지원금-개정안)로 자격 변화를 확인할 수 있다. 조세·복지·노동·금융·개인정보보호 분야의 적용 가능성은 추가 검증이 필요하다. 실제 영향 인구를 추산하거나 기업 내부 규정을 자동으로 대조하지는 않는다.

## 저장된 법령 판본 비교

[원격 MCP](docs/remote.md#compare)에서 `list_editions`로 날짜를 찾고 `compare_editions`로 같은 법령의 두 판본을 비교할 수 있습니다. 예를 들어 2026년 12월 13일과 18일의 전기사업법 제20조에서 문구와 인용 경로가 어떻게 달라졌는지 확인할 수 있습니다. 아래 가상 실험은 계속 12월 13일 판본을 사용합니다.

## 대표 실험

공직선거법 제15조 제1항 본문의 선거권 연령만 18세에서 17세로 낮춘다고 가정했다. 본문을 인용하는 국민투표법 제9조에 다른 요건을 충족한 17세 국민을 대입하면 연령 요건의 판정이 바뀐다.

| 후보 33건의 분류 | 건수 | 의미 |
|---|---:|---|
| 판정 변화 | 6 | Z3가 생성된 명세에서 반례를 찾았다. 이 중 2건은 중간 조문 해석이 필요하다. |
| 검토 필요 | 2 | 문맥에 따라 판정이 다르거나 해석이 필요하다. |
| 관련 근거 부족 | 25 | 모델이 해당 경로에서 관련성을 확인하지 못했다. |
| 명세상 동등 | 0 | 전후 판정이 같다고 증명된 후보는 없었다. |

실제 발의·시행을 전제하지 않은 가상 실험이다. 법률 전문가가 33건을 독립적으로 평가하지 않아 정확도와 재현율은 알 수 없다.

## 프로젝트의 근본적인 한계

**두 명세가 같은 예외를 빠뜨리면 Z3는 두 식이 동등하다고 올바르게 증명할 수 있다. 그래도 두 식 모두 실제 법령과 다를 수 있다.**

- **원문을 옮길 때 의미가 달라질 수 있다.** 사람이나 언어 모델이 ‘18세 이상’을 ‘18세 초과’로 옮기면 18세가 빠진다. [실제 모델 비교 사례](experiments/cross_model/README.md)처럼 인용문이 원문에 있어도 조건식이 정확한지 따로 검토해야 한다.
- **법률 해석과 사실인정에는 별도 판단이 필요하다.** ‘정당한 사유’나 ‘상당성’을 참·거짓으로 입력하면 검증기는 그 값을 전제로 삼는다. 판례와 입법 취지를 해석하거나 고의·과실, 증거의 신빙성을 판단하지 않는다.
- **탐색과 증명의 범위가 제한된다.** 대표 실험은 명시적 인용을 두 단계까지 따라 조문별 최단 경로 하나를 분석했다. 다른 경로, 판례, 부칙의 경과조치 등을 놓칠 수 있다. ‘근거 부족’은 영향이 없다는 증명이 아니다.
- **반례의 현실성은 확인해야 한다.** 허용한 변수 조합이 현실에서도 성립하는지는 별개다. 예를 들어 [지방선거 실험](experiments/discovery/README.md)에서는 주민등록 기간을 충족하면서 주민 여부는 거짓인 조합이 나왔다. 반례만으로 실제 피해자 수나 재판 결과를 예측할 수 없다.

결과는 검토할 조문과 질문을 선별하는 데 사용한다. 개인의 권리·의무나 자격을 판단할 때는 사건 당시의 [공식 법령](https://www.law.go.kr/), 부칙, 판례와 증거를 법률 전문가와 함께 확인해야 한다. 이 도구는 법률 자문을 대신할 수 없다.

## 프로젝트 구조

| 경로 | 역할 |
|---|---|
| [lawdiff/](lawdiff/) | 명세 해석, Z3 판정 비교, 의미 의존성 분석과 공통 입출력 |
| [national/](national/) | 전국 법령 수집, 데이터베이스 복원, 그래프 탐색과 개정 영향 분석 |
| [examples/](examples/) | 최소 실행 예제와 공직선거법 기준 명세 |
| [experiments/](experiments/README.md) | 실험별 코드, 입력, 프롬프트, 모델 응답과 결과 |
| [impact/](impact/) | 대표 가상 개정안과 후보 33건의 분석 기록 |
| [docs/](docs/clients.md) | Claude·ChatGPT·Gemini 앱별 사용 안내 |
| [harness/](harness/README.md) | 이슈 접수, 독립 검토, 경계값·변이·모델 회귀 검사 |
| [tests/](tests/) | 엔진, 실험, 그래프 및 배포 테스트 |
| [publication/](publication/) | GitHub Pages 보고서, 공유 이미지와 빌드 도구 |
| [.github/workflows/](.github/workflows/) | 데이터 복원, 실험 재현, 검증 및 Pages 배포 |

`national-data/`, `national.sqlite`, `national.html`, `_site/`는 로컬에서 생성하며 Git에서 제외한다.
저장소 루트에서 `uv run --locked python -m lawdiff` 또는 기존 `uv run --locked lawdiff.py`를 사용한다.

## 재현하기

Python 3.12 이상과 [uv](https://docs.astral.sh/uv/)를 사용한다. 저장된 모델 응답을 재생하므로 API 키가 필요 없다.

```sh
git clone --depth 1 https://github.com/serithemage/law-semantic-diff.git
cd law-semantic-diff
uv run --locked lawdiff.py examples/benefit.json
bash verify.sh
```

전국 그래프를 복원하려면 압축 파일 약 55 MiB와 데이터베이스 약 344 MiB를 위한 공간이 필요하다. 이미 복원한 경우 첫 줄은 건너뛴다.

```sh
uv run --locked python -m national.portable national.sqlite --download
uv run --locked python -m national.check national.sqlite
uv run --locked python -m national.impact impact/proposal.json --depth 2 --records impact/records --markdown
```

## 연구 자료

- [가상 개정안 입력과 영향 분석](impact/README.md)에서 판본 고정, 역방향 탐색, GPT-6.3-Astra 명세 생성, Z3 검증 과정을 설명한다.
- [전국 법령 그래프](national/README.md)는 2026년 12월 13일의 현행 중앙 법령 5,643건을 대상으로 한다. 연결 535,738건은 검토 후보다. 전체를 형식검증하지 않았다.
- [실험과 명세 가이드](experiments/README.md)에서 자체 DSL, Catala, 독립 모델 비교와 오류 사례를 살펴볼 수 있다.
- [웹 보고서 원고](publication/README.md)와 [기계 판독 결과](impact/results.json)를 제공한다.

## 기여와 이용 조건

**Law Semantic Diff는 아직 개발 중입니다. 기능 제안, 버그 리포트, 문서 개선과 코드 기여를 환영합니다.** 개발자가 아니어도 괜찮습니다. 잘못 연결된 조문이나 예상과 다른 판정을 발견했다면 법령명과 가상의 사례를 알려 주세요. 공개 이슈에는 개인정보나 비밀키를 올리지 마세요.

법령이나 명세의 오류를 발견하면 [법령 검토 양식](https://github.com/serithemage/law-semantic-diff/issues/new?template=01-legal-review.yml)에 상황을 설명해 주세요. 코드를 작성할 필요가 없습니다. 검토와 승인을 거친 사례는 [회귀 테스트](harness/README.md)로 재사용합니다.

[이슈 등록](https://github.com/serithemage/law-semantic-diff/issues/new/choose) · [기여 안내](CONTRIBUTING.md) · [보안 신고](SECURITY.md) · [출처와 이용 조건](NOTICE.md)

프로젝트 코드는 [Apache-2.0](LICENSE)을 적용한다. 법령 원문과 제3자 자료에는 각 출처의 이용 조건이 적용된다. 새로 추론할 때는 입력 문서가 모델 서비스에 전송될 수 있다.
