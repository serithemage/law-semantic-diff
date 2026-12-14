# ChatGPT와 Claude에서 Law Semantic Diff 사용하기

| 하고 싶은 일 | 권장 방법 | 필요한 것 |
|---|---|---|
| 공개한 실험의 결과를 질문하기 | [결과 파일 첨부](#file) | 파일 첨부가 가능한 채팅 |
| 내 컴퓨터의 법령 그래프와 검증기 사용 | [Claude Desktop 로컬 연결](#desktop) | Git, Python 3.12 이상, uv |
| ChatGPT에서 도구 호출 | [ChatGPT 웹 연결](#chatgpt) | 사용자 지정 MCP 권한과 원격 연결 |
| Claude 웹에서 도구 호출 | [Claude 원격 연결](#claude) | 원격 커넥터 권한과 HTTPS 서버 |

<a id="file"></a>
## 1. 설치 없이 결과 파일로 질문하기

[결과 CSV](https://serithemage.github.io/law-semantic-diff/results.csv) 또는 [JSON](https://serithemage.github.io/law-semantic-diff/results.json)을 내려받아 ChatGPT나 Claude의 새 대화에 첨부한다. 다음 문장을 붙여 넣는다.

> 첨부한 33개 후보를 판정별로 집계해 줘. 판정이 바뀐 6건 중 중간 조문 해석이 필요한 사례를 따로 표시하고, ‘근거 부족’을 ‘영향 없음’으로 해석하지 마.

예상 결과는 판정 변화 6건, 검토 필요 2건, 근거 부족 25건이다. 파일에는 공개한 가상 실험의 결과만 들어 있다. 새 조문 조회나 Z3 실행에는 아래 도구 연결이 필요하다.

<a id="setup"></a>
## 2. MCP 서버 준비

MCP는 대화형 AI가 외부 도구를 호출하는 연결 규약이다. 이 저장소는 읽기 전용 서버 프로그램을 제공한다. **공용 MCP 주소는 운영하지 않는다.** GitHub 저장소나 Pages 주소는 서버 주소로 쓸 수 없다. 이미 관리자가 서버 주소를 제공했다면 클라이언트 연결 단계로 이동한다.

[Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/)와 Python 3.12 이상을 준비한다. 저장소가 있다면 해당 폴더에서 세 번째 줄부터 실행한다. 기존 national.sqlite가 있으면 복원 명령도 건너뛴다.

```sh
git clone --depth 1 https://github.com/serithemage/law-semantic-diff.git
cd law-semantic-diff
uv run --locked python -m national.portable national.sqlite --download
uv run --locked --extra mcp python -m national.mcp_check
```

압축 파일 약 55 MiB와 복원본 약 344 MiB가 필요하다. 마지막 명령은 아래 네 도구를 실제 호출하고 각각 OK를 출력한다. 이 구성에는 LAW_OC, OpenAI API 키, Claude API 키가 필요 없다. 대화 서비스의 이용 조건과 계정 권한은 별도다.

<a id="desktop"></a>
## 3. Claude Desktop에서 로컬 연결하기

1. 위 준비를 마친 컴퓨터에서 다음 명령으로 **이 컴퓨터의 절대 경로가 포함된 설정**을 출력한다.

   ```sh
   uv run --locked --extra mcp python -m national.mcp_server --claude-config
   ```

2. Claude Desktop의 **Settings → Developer → Edit Config**에서 설정 파일을 연다. 메뉴가 다르면 다음 위치의 `claude_desktop_config.json`을 확인한다.
   - macOS · `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows · `%APPDATA%\Claude\claude_desktop_config.json`
3. 새 파일에는 출력한 JSON 전체를 넣는다. 다른 서버가 이미 있다면 기존 `mcpServers` 안에 `law-semantic-diff` 항목만 추가한다. 다른 키와 서버 설정을 유지한다.
4. Claude Desktop을 완전히 종료하고 다시 연다. 새 대화에서 도구 목록과 [연결 확인 질문](#test)을 확인한다. Claude가 표준 입출력(stdio)으로 서버를 직접 시작하므로 터미널을 켜 둘 필요가 없다.

저장소 위치가 바뀌면 설정을 다시 생성한다. [MCP Python SDK의 Claude Desktop 안내](https://py.sdk.modelcontextprotocol.io/get-started/real-host/)

<a id="remote"></a>
## 4. 원격 연결 준비하기

서버 운영자가 데이터베이스를 준비한 호스트에서 다음 명령을 실행한다. 프로세스가 실행되는 동안에만 연결할 수 있다.

```sh
uv run --locked --extra mcp python -m national.mcp_server --http
```

같은 호스트의 다른 터미널에서 아래 명령으로 확인한다.

```sh
uv run --locked --extra mcp python -m national.mcp_check --http-port 8000
```

- 서버는 `http://127.0.0.1:8000/mcp`에서 Streamable HTTP로만 대기한다. 이 주소는 해당 컴퓨터 안에서만 통한다. 포트 충돌 시 서버에는 `--port 8765`, 검사에는 `--http-port 8765`를 사용한다.
- **내장 인증과 TLS가 없다.** 포트를 인터넷에 직접 개방하지 않는다. 관리자가 인증과 접근 제어를 갖춘 HTTPS 게이트웨이를 통해 /mcp 요청을 로컬 서버에 전달한다. 내부 요청의 Host는 로컬 주소와 포트에 맞춰야 한다. ChatGPT에서 지원하면 Secure MCP Tunnel을 이용할 수 있다.
- 클라이언트에는 관리자가 실제로 제공한 주소와 인증 방식을 사용한다. `https://example.org/mcp`는 형식 예시다. 토큰을 URL이나 채팅에 붙여 넣지 않는다.

<a id="chatgpt"></a>
## 5. ChatGPT 웹에서 연결하기

1. ChatGPT 웹에서 **Plugins → ＋ → Add custom MCP server**를 선택한다. Business는 관리자·소유자, Enterprise/Edu는 관리자·소유자 또는 권한을 받은 사용자가 설정할 수 있다. 메뉴가 없다면 계정 지원 여부와 조직 권한을 확인한다.
2. 이름은 `Law Semantic Diff`로 입력한다. **Connection**에 실제 HTTPS MCP 주소를 넣거나, 지원되는 **Tunnel**과 관리자가 준비한 연결을 선택한다. 로컬 stdio 설정 파일을 여기에 붙여 넣지 않는다.
3. 서버에 맞는 인증을 완료한 뒤 권한과 경고를 검토하고 **Create as a plugin**을 선택한다. 도구 목록을 확인하고 새 대화에서 해당 플러그인을 선택한다. 이전 화면에서는 **Settings → Apps → Create**에서 서버 정보 입력 후 **Scan Tools → Create**를 사용한다.

[OpenAI 설정 안내](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [서버 연결 및 인증](https://developers.openai.com/api/docs/guides/custom-mcp-server)

<a id="claude"></a>
## 6. Claude에서 원격 연결하기

1. 개인 계정에서는 **Customize → Connectors → ＋ Add → Add custom connector**를 선택한다. Team·Enterprise에서는 조직 소유자가 **Organization settings → Connectors**에 먼저 추가한다.
2. 실제 HTTPS 주소를 /mcp 경로까지 입력한 뒤 **Continue**를 선택한다. 이름과 인증 방식을 확인하고 **Add**를 누른다.
3. 연결을 승인하고 새 대화에서 도구를 활성화한다. 원격 커넥터 요청은 Anthropic 서버에서 시작하므로 내 컴퓨터의 localhost를 입력하면 연결되지 않는다.

[Anthropic 원격 커넥터 안내](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

<a id="test"></a>
## 7. 연결 확인 질문

각 질문 후 클라이언트의 도구 실행 표시에서 실제 호출과 인수를 확인한다. 모델이 기억만으로 답했다면 연결 확인을 마친 것으로 볼 수 없다.

| 도구 | 복사해서 사용할 질문 |
|---|---|
| `experiment_results` | Law Semantic Diff의 experiment_results를 호출해서 33건의 분류와 한계를 알려줘. |
| `article_text` | article_text로 공직선거법 제15조를 조회하고 시행일과 원문 링크를 표시해 줘. |
| `trace_references` | trace_references에서 law는 공직선거법, number는 문자열 15, reverse는 true로 설정해. 국민투표법 제9조와의 연결 근거를 찾아줘. |
| `compare_spec` | compare_spec으로 0~120세 정수 범위에서 18세 이상과 17세 이상을 비교해 줘. 새로 포함되는 나이를 알려줘. |

마지막 질문의 예상 결과는 `gained = {"age":17}`, `lost = null`이다. 조문 조회는 **2026년 12월 13일 기준 저장본**을 사용한다. 참조 경로는 검토 후보이며 모델이 작성한 조건식에서 원문과 예외가 누락될 수 있다. 도구는 새 개정안의 전체 자동 분석, 실시간 법령 갱신, 파일 쓰기나 셸 실행을 제공하지 않는다. 자세한 개정안 분석은 [별도 실행 안내](../impact/README.md)를 따른다.

로컬 서버에서도 질문과 도구 응답은 사용하는 AI 서비스로 전달될 수 있다. 신원 정보, 미공개 사건 자료와 비밀키는 입력하지 않는다. 실행기와 테스트 클라이언트는 [소스 코드](../national/mcp_server.py)와 [점검 코드](../national/mcp_check.py)에서 확인할 수 있다.
