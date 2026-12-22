# 비개발자를 위한 앱별 시작 안내

[질문과 조문 33건 함께 복사](https://serithemage.github.io/law-semantic-diff/#clients)를 선택하면 파일을 첨부하지 않아도 됩니다. 아래의 파일용 요청문은 CSV를 첨부한 뒤 사용하세요. 앱에서 작업을 맡기는 기능의 이름은 제품마다 다릅니다. 화면에는 **Claude Cowork**, **ChatGPT Work 또는 Codex**, **Gemini Task**로 표시됩니다. 앱에 따라 할 수 있는 일이 다릅니다.

[ChatGPT 웹과 Gemini 원격 연결](remote.md#oauth)에는 운영자가 발급한 개인 로그인 키가 필요합니다.

MCP는 대화 중 AI가 이 프로젝트의 법령 조회기나 검증기를 불러 쓰도록 연결하는 방식입니다. **공개 실험 결과에 질문할 때는 설치할 필요가 없습니다.**

**운영자에게 토큰을 받은 분**은 [Claude 원격 연결](remote.md#mobile)을 사용하세요. 원격 도구의 입력은 AWS 서버에 전달됩니다.

**로컬 실행**을 원하면 컴퓨터에 서버와 법령 데이터베이스를 설치하세요. GitHub에서 코드와 데이터를 내려받은 뒤 [직접 설정](#setup)을 따르세요. 앱이 서버를 실행하고 표준 입력과 출력(STDIO)으로 통신하므로 외부 포트를 열거나 서버 주소를 입력할 필요가 없습니다. 법령 조회와 Z3 검증은 로컬에서 실행됩니다. 질문과 도구 실행 결과는 AI 서비스에 전달될 수 있습니다.

| 사용 환경 | 로컬 MCP 직접 연결 |
|---|---|
| Claude Desktop | 가능. 앱의 개발자 설정에 등록하세요. |
| [Claude Code](https://code.claude.com/docs/en/mcp) | 가능. 로컬 STDIO 서버로 등록하세요. |
| [Codex](https://developers.openai.com/codex/mcp/) | 가능. 내 컴퓨터에서 실행하는 작업에 등록하세요. |
| [ChatGPT 일반 채팅](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) | 불가. 로컬 도구를 쓰려면 Codex를 선택하세요. |
| 휴대폰 단독 사용 | 불가. 아래에서 컴퓨터에 연결하는 방법이나 파일 첨부 방법을 확인하세요. |

| 사용 중인 앱 | 컴퓨터에서 시작 | 휴대폰에서 시작 |
|---|---|---|
| Claude | [Cowork로 설치 요청](#desktop) | [연결한 도구 사용](#claude-mobile) |
| ChatGPT | [Work 또는 Codex로 설치 요청](#chatgpt) | [Work에서 파일 분석 또는 원격 작업](#chatgpt-mobile) |
| Gemini | [Mac의 Task로 파일 분석](#gemini) | [파일 분석 또는 연결된 앱 사용](#gemini-mobile) |

**먼저 확인하세요.** 앱이 내 컴퓨터의 폴더를 볼 수 있다고 해서 프로그램 설치나 설정 변경까지 할 수 있다는 뜻은 아닙니다. 아래 요청문은 가능한 단계까지만 진행하도록 작성했습니다. 설치 화면이 나오면 대상 폴더와 변경 내용을 확인하고 필요한 권한만 승인하세요. API 키, 비밀번호, 고객 자료, 미공개 사건 기록은 입력하지 마세요.

<a id="file"></a>
## 휴대폰만 있거나 설치 없이 먼저 써 보고 싶다면

1. [실험 결과 파일 받기](https://serithemage.github.io/law-semantic-diff/results.csv)를 누르세요. 화면에 표가 열리면 공유 메뉴에서 파일로 저장하세요. 파일 이름은 **results.csv**입니다.
2. 앱에서 새 대화를 열고 **＋ 또는 클립 → 파일**을 선택하세요. iPhone에서는 파일 앱, Android에서는 다운로드 폴더를 확인하세요. 파일 첨부 메뉴가 없다면 [보고서](https://serithemage.github.io/law-semantic-diff/#results)에서 원하는 조문을 펼쳐 내용을 복사해도 됩니다.
3. 파일을 첨부한 뒤 다음 문장을 보내세요.

<!-- prompt:file -->
```text
첨부한 results.csv가 보이지 않으면 파일을 요청해 줘.
파일을 읽을 수 있으면 status별 행 수를 세고, ‘판정 변화’ 중 review가 비어 있지 않은 행의 article, review, reason을 근거로 설명해 줘.
‘근거 부족’을 ‘영향 없음’으로 해석하지 말고, 실제 개정과 가상 실험을 구분해 줘.
```

**확인할 답**은 판정 변화 6건, 검토 필요 2건, 근거 부족 25건입니다. 이 방법은 저장된 결과를 읽습니다. 새 조문 검색이나 Z3 실행은 아래의 도구 연결이 필요합니다.

<a id="claude"></a>
<a id="desktop"></a>
## Claude 데스크톱 · Cowork

1. Mac이나 Windows에서 Claude 앱을 열고 입력창 왼쪽 아래에서 **Cowork**를 선택하세요. 작업용으로 빈 폴더 하나를 만들고, 앱이 요청하면 그 폴더만 연결하세요.
2. 아래 요청문을 보내세요. Cowork 작업이 클라우드에서 실행되면 내 컴퓨터의 프로그램을 설치할 권한이 없을 수 있습니다. 그때는 같은 데스크톱 앱의 **Code**에서 로컬 폴더를 선택해 같은 요청을 보내거나 [직접 설정](#setup)을 참고하세요.
3. 설정 변경을 승인했다면 창만 닫지 말고 Claude를 완전히 종료한 다음 다시 여세요. 새 대화에서 **＋ → Connectors** 또는 도구 목록을 확인하고 [확인 질문](#test)을 보내세요.

<!-- prompt:claude -->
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

<a id="claude-mobile"></a>
### Claude 모바일 · iPhone과 Android

[Claude 웹에서 원격 커넥터를 등록](remote.md#mobile)한 뒤 같은 계정과 조직으로 앱에 로그인하세요. 새 대화에서 **＋ → Connectors**를 열고 Law Semantic Diff를 켠 뒤 [확인 질문](#test)을 보내세요. 컴퓨터를 꺼도 됩니다. 모바일에서 추가 메뉴가 보이지 않으면 웹에서 설정하세요. 토큰이 없으면 [파일 첨부](#file)를 사용하세요.

[Claude Cowork 기기별 기능](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile) · [커넥터 사용법](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)

<a id="chatgpt"></a>
## ChatGPT 데스크톱 · Work와 Codex

1. Mac이나 Windows에서 ChatGPT 앱을 여세요. **Work**에서 요청할 수 있지만, 내 컴퓨터에 설치하려면 메뉴에서 **Codex**를 선택하고 **로컬 컴퓨터**의 빈 작업 폴더를 여는 방법이 가장 직접적입니다. 클라우드 작업 공간에 설치하면 내 컴퓨터의 앱 설정은 바뀌지 않습니다.
2. 아래 요청문을 보내세요. 설치나 설정 변경 안내가 뜨면 내용을 확인하고 승인하세요.
3. 앱의 **Settings → MCP servers**에서 `law-semantic-diff`를 찾아 **Restart**를 선택하세요. Codex 입력창에서 `/mcp`로 연결 상태를 확인하고 [확인 질문](#test)을 보내세요. 이 설정은 ChatGPT 일반 채팅에 적용되지 않습니다.

<!-- prompt:chatgpt -->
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

<a id="chatgpt-mobile"></a>
### ChatGPT 모바일 · iPhone과 Android

ChatGPT의 맞춤 MCP 연결은 웹 전용입니다. 모바일 **Work**는 클라우드에서 실행됩니다. 휴대폰에서 새 로컬 MCP 서버를 직접 등록할 수 없습니다. **Remote** 탭이 있고 컴퓨터와 연결해 두었다면 해당 컴퓨터의 Codex 작업을 열어 [확인 질문](#test)을 보내세요. Remote가 없으면 [파일 첨부](#file)를 이용하세요.

[ChatGPT Work와 Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex) · [데스크톱 MCP 설정](https://developers.openai.com/codex/mcp/) · [원격 연결과 모바일 제한](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

<a id="gemini"></a>
## Gemini 데스크톱 · Mac의 Task

1. [실험 결과 파일](https://serithemage.github.io/law-semantic-diff/results.csv)을 내려받으세요.
2. Gemini Mac 앱에서 입력창 아래 **Task**를 선택하세요. results.csv만 첨부하거나 이 파일만 담은 폴더를 연결하세요. Task가 보이지 않거나 Windows에서 사용 중이라면 파일 첨부가 가능한 대화에서 시작하세요.
3. 아래 요청문을 보내세요. **Task에서 파일을 분석하는 것과 맞춤 MCP 앱을 등록하는 것은 별개입니다.**

<!-- prompt:gemini -->
```text
Law Semantic Diff의 실험 결과를 Gemini에서 사용하고 싶어.
먼저 첨부한 results.csv에서 공직선거법과 국민투표법이 연결된 사례를 찾아 쉽게 설명해 줘.
내 계정에서 확인할 수 있는 범위에서 맞춤 앱 연결 가능 여부도 알려 줘. 확인할 수 없으면 그렇게 말해 줘.
이미 승인된 Law Semantic Diff 도구가 있으면 experiment_results를 실행해 파일 집계와 대조해 줘.
도구가 없다면 파일 분석 결과만 표시해 줘. GitHub 주소를 MCP 서버로 등록하거나 외부 서버를 열지 마.
```

<a id="gemini-mobile"></a>
### Gemini 모바일 · iPhone과 Android

Gemini는 지원 계정으로 웹에서 맞춤 앱을 등록한 뒤 모바일 앱에서 **@**로 선택할 수 있습니다. [OAuth 연결 절차](remote.md#oauth)를 따르세요. 지원 계정이 없으면 [파일 첨부](#file)를 사용하세요.

[Gemini Mac 앱에서 작업 요청](https://support.google.com/gemini/answer/17208717?hl=en) · [Gemini 맞춤 앱 지원 조건](https://support.google.com/gemini/answer/17209137?hl=en)

<a id="test"></a>
## 연결 확인 질문

새 대화에서 다음 문장을 보내세요.

<!-- prompt:test -->
```text
Law Semantic Diff의 experiment_results 도구를 실제로 호출해 줘.
후보 수와 판정 변화 건수를 알려 주고, 호출할 수 없으면 연결되지 않았다고 말해 줘.
```

**성공 기준**은 도구 실행 표시에서 `experiment_results` 호출이 보이고, 응답에 후보 33건과 판정 변화 6건이 나오는 것입니다. 숫자만 맞으면 연결을 확인할 수 없습니다.

| 다른 질문 | 확인할 도구 |
|---|---|
| 공직선거법 제15조를 조회하고 시행일과 원문 링크를 보여 줘. | `article_text` |
| 공직선거법 제15조를 인용하는 국민투표법 제9조의 연결 근거를 찾아 줘. | `trace_references` |
| 0~120세 정수 범위에서 18세 이상과 17세 이상을 비교해 새로 포함되는 나이를 찾아 줘. | `compare_spec` |

<a id="setup"></a>
## 직접 설정 · 앱이 마지막 단계를 처리하지 못할 때

이미 **OK**가 네 줄 출력됐다면 4단계로 이동하세요. 컴퓨터에서 명령을 실행하기 어렵다면 이 부분만 담당자에게 전달해도 됩니다.

1. [v0.1.0 ZIP 파일](https://github.com/serithemage/law-semantic-diff/archive/refs/tags/v0.1.0.zip)을 받아 압축을 풀고 폴더를 계속 둘 위치로 옮기세요. 압축 파일과 데이터베이스에 약 400 MiB가 필요하며 실행 환경을 위한 여유 공간도 필요합니다.
2. [uv 설치 안내](https://docs.astral.sh/uv/getting-started/installation/)를 따라 uv를 설치하고 터미널을 다시 여세요. Mac에서는 Finder에서 폴더를 우클릭해 **서비스 → 폴더에서 새로운 터미널 열기**, Windows에서는 폴더 안 빈 곳을 우클릭해 **터미널에서 열기**를 선택하세요. `pyproject.toml`이 보이는 폴더에서 실행해야 합니다.
3. 아래 두 줄을 한 줄씩 붙여 넣고 Enter를 누르세요. 이미 `national.sqlite`가 있으면 첫 줄은 건너뛰세요. uv가 Python 3.12 이상과 필요한 도구를 준비합니다.

   ```sh
   uv run --locked python -m national.portable national.sqlite --download
   uv run --locked --extra mcp python -m national.mcp_check
   ```

   `OK article_text`, `OK trace_references`, `OK experiment_results`, `OK compare_spec`가 모두 나오면 준비가 끝났습니다. 앱에 등록하는 과정이 남아 있습니다.

4. 아래 명령으로 이 컴퓨터에서 사용할 설정을 출력하세요.

   ```sh
   uv run --locked --extra mcp python -m national.mcp_server --claude-config
   ```

   - **Claude Desktop**에서 Settings → Developer → Edit Config를 엽니다. 기존 파일을 먼저 복사해 보관하세요. 새 파일은 출력한 JSON 전체를 넣고, 설정이 이미 있다면 `mcpServers` 안에 `law-semantic-diff` 항목만 추가하세요. 저장 후 앱을 완전히 종료하고 다시 여세요. [설정 파일 위치와 예시](https://modelcontextprotocol.io/docs/develop/connect-local-servers)
   - **Claude Code**에서는 위 출력의 `command`와 `args`를 [로컬 STDIO 등록 절차](https://code.claude.com/docs/en/mcp)에 따라 등록하세요.
   - **Codex**에서 Settings → MCP servers → Add server → STDIO를 선택하세요. 이름은 `law-semantic-diff`입니다. 위 출력의 `command` 값을 명령으로, `args` 배열의 항목을 순서대로 인수로 입력하세요. 전체 JSON을 붙여 넣지 마세요. 저장 후 Restart를 선택하세요.

5. [연결 확인 질문](#test)을 실행하세요. 폴더를 옮겼다면 새 위치에서 4단계를 다시 진행하세요.

**흔한 문제** · uv를 찾지 못하면 터미널을 다시 열어 보세요. 메뉴가 보이지 않으면 앱 버전과 조직 권한을 확인하세요. 서버 주소를 요구하면 원격 설정 화면입니다. GitHub나 Pages 주소를 넣지 마세요. 로컬 설정은 위 4단계로 돌아가세요. 원격 서버는 [인증 안내](remote.md#mobile)를 확인하세요.

<a id="remote"></a>

법령 조회는 2026년 12월 13일 저장본을 사용합니다. 도구는 실시간 법령 갱신, 새 개정안 전체 자동 분석, 파일 쓰기나 셸 실행을 제공하지 않습니다. 로컬 실행에도 AI 서비스에 질문과 응답이 전달될 수 있습니다. [프로젝트의 한계](../README.md#프로젝트의-근본적인-한계)를 확인하세요.
