# 원격 MCP 연결

[로컬 설치](clients.md#setup)를 선택하면 이 문서의 원격 연결 절차와 인증 정보가 필요 없습니다.

<a id="oauth"></a>
## ChatGPT 웹과 Gemini에서 연결하기

운영자가 발급한 **개인 로그인 키**가 필요합니다. Claude용 토큰과 다릅니다. 두 서비스의 서버 주소는 같습니다.

```text
https://6f6w6ylg2yapimyeolsctshce40rjfef.lambda-url.ap-northeast-2.on.aws/mcp
```

- **ChatGPT 웹**에서는 권한이 있는 계정으로 **Plugins → ＋ → Add custom MCP server**를 여세요. Connection에 서버 주소를 넣고 OAuth를 선택하세요. 등록 방식이 나오면 자동 등록(DCR)을 선택하세요. 경고를 검토하고 동의하면 **Create as a plugin**을 누르세요. 이전 화면은 **Settings → Apps → Create**에서 등록한 뒤 **Scan Tools**로 확인하세요. [계정 및 권한 안내](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
- **Gemini**에서는 지원 계정의 웹 브라우저에서 **Settings → Connected Apps → Custom apps → Add a custom app**을 열고 주소를 입력하세요. **Next**를 누르세요. [Google 지원 요건](https://support.google.com/gemini/answer/17209137?hl=en)
1. 사용하는 앱에서 인증 화면이 열리면 주소 표시줄의 호스트가 위 서버와 일치하는지 확인하세요. 직접 시작한 요청만 승인하세요. 로그인 키는 서버의 비밀번호 칸에만 입력하세요. 대화, URL, OAuth 클라이언트 보안 비밀 칸에 넣지 마세요.
2. 새 대화에서 [확인 질문](clients.md#test)을 보내세요. 도구 입력이 AWS 서울 리전으로 전송되므로 개인정보나 비공개 자료를 입력하지 마세요.

### 휴대폰에서 사용하기

- **Gemini**는 웹에서 연결한 뒤 같은 계정의 앱에서 **@**로 맞춤 앱을 선택합니다.
- **ChatGPT**는 맞춤 MCP 직접 연결을 웹에서만 지원합니다. [플러그인](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)은 모바일에서도 찾을 수 있지만 도구 지원은 환경에 따라 다릅니다. 웹에서 개인 ZIP을 추가할 수 있다면 [테스트 패키지 소스](../infra/plugin)를 사용해 같은 계정의 모바일에서 도구 실행 표시를 확인하세요. 웹에서 등록해도 모바일 사용이 보장되지는 않습니다.
- 서버 측 OAuth 흐름은 각 서비스의 콜백 형식을 모사해 시험했습니다. 실제 ChatGPT·Gemini 계정에서의 연결은 검증하지 않았습니다. 연결이 어렵다면 [파일 첨부](clients.md#file)를 사용하세요.

<a id="mobile"></a>
## Claude 웹에서 등록하고 휴대폰에서 사용하기

운영자가 발급한 토큰이 필요합니다. 주소만 입력하면 인증에 실패합니다. 토큰이 없다면 [파일 첨부](clients.md#file)로 공개 결과를 확인하세요.

1. Claude 웹의 **Connectors → + Add → Add custom connector**를 여세요. Team·Enterprise에서는 조직 소유자가 먼저 등록합니다.
2. 아래 주소 전체를 서버 URL에 붙여 넣고 **Continue**를 누르세요. 이름은 **Law Semantic Diff**로 지정하세요.

   ```text
   https://6f6w6ylg2yapimyeolsctshce40rjfef.lambda-url.ap-northeast-2.on.aws/mcp
   ```

3. **Sign-in method → API key**에서 토큰 값만 입력하세요. **Send as → Authorization: Bearer**를 선택하면 Claude가 접두사를 붙입니다. **Add**를 누르세요.
4. iPhone 또는 Android에서 같은 계정과 조직으로 로그인하세요. 새 대화의 **＋ → Connectors**에서 도구를 켜세요.
5. “experiment_results 도구를 실행해서 후보 수와 판정 변화 건수를 알려 줘.”라고 요청하세요. 도구 실행 표시와 후보 33건, 판정 변화 6건을 확인하세요.

토큰은 인증 칸에만 입력하세요. URL이나 대화에 넣지 마세요. 도구 입력은 AWS 서울 리전으로 전달됩니다. 개인정보나 비공개 사건 자료는 입력하지 마세요.

배포 서버에서 MCP 클라이언트로 인증과 기존 도구 4개를 확인했습니다. 휴대폰 절차는 [Claude 인증 설정](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp)과 [모바일 안내](https://support.claude.com/en/articles/11176164-use-connectors-to-extend-claude-s-capabilities)를 따릅니다. 실제 휴대폰 앱에서는 검증하지 않았습니다.

<a id="compare"></a>
## 두 날짜의 법령 비교

원격 서버에서 도구 6개가 보이는지 확인하세요. 기존 연결에서 새 도구가 보이지 않으면 도구 목록을 새로 고치세요. 로컬 연구판에는 비교용 S3 접근이 필요하지 않으며 기본 도구 4개만 표시됩니다.

다음 요청을 새 대화에서 실행하세요.

> list_editions로 보관 날짜를 확인하고 compare_editions로 2026-12-13과 2026-12-18의 전기사업법 제20조를 비교해 줘. 공포일과 시행일을 따로 적고, 문구 차이와 추가된 인용 경로를 원문 링크와 함께 보여 줘. 법적 효과는 단정하지 마.

- 보관한 날짜만 선택할 수 있습니다. 조회일과 법령 시행일은 다릅니다.
- `article_text`의 `as_of`에 같은 날짜를 넣으면 당시의 저장 본문을 확인할 수 있습니다. 긴 본문은 `next_offset`부터 이어서 읽으세요.
- `article_text`의 `article_effective`는 조문별 시행일이고 `upcoming`은 아직 시행되지 않은 문구입니다. 수집한 근거가 없으면 `unknown`으로 표시합니다. 읽는 법과 한계는 [조문별 시행일과 시행 예정 조문](../national/EDITIONS.md#article-dates)에 있습니다.
- `compare_editions`에서 `reverse=true`는 해당 조문을 인용하는 경로를 찾습니다. 조문 번호를 지정하면 `depth=2`를 사용할 수 있습니다. 추론 경로는 `inferred=true`로 요청하세요.
- [결과 해석과 한계](../national/EDITIONS.md#compare)를 확인하세요.

## 연결이 안 될 때

| 증상 | 확인할 사항 |
|---|---|
| 등록 메뉴가 없음 | 웹에서 계정과 조직의 맞춤 앱 권한을 확인하세요. 휴대폰에서는 앱에 따라 등록할 수 없습니다. |
| 인증이 실패함 | 주소 맨 끝의 `/mcp`를 확인하세요. ChatGPT와 Gemini에는 개인 로그인 키를, Claude의 API key에는 토큰 값만 사용하세요. |
| 답변은 있지만 도구 호출 기록이 없음 | 새 대화에서 앱을 선택하고 [연결 확인 질문](clients.md#test)을 보내세요. 숫자만으로는 성공을 판단할 수 없습니다. |

연결을 해제하려면 앱의 연결 목록에서 Law Semantic Diff를 선택해 연결을 끊으세요. 키가 노출됐다면 운영자에게 [접근 권한 폐기](../infra/README.md)를 요청하세요.

## 조직에서 별도 서버 운영하기

아래 절차는 자체 서버와 인증 게이트웨이를 관리하는 운영자용입니다. [AWS 배포 안내](../infra/README.md)도 참고하세요.

### 서버 준비

Git, Python 3.12 이상, uv를 준비합니다. 기존 저장소와 데이터베이스가 있으면 복원 단계는 건너뜁니다.

```sh
git clone --depth 1 --branch v0.1.0 https://github.com/serithemage/law-semantic-diff.git
cd law-semantic-diff
uv run --locked python -m national.portable national.sqlite --download
uv run --locked --extra mcp python -m national.mcp_check
```

<a id="remote"></a>
### 원격 연결 준비하기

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
## ChatGPT 웹에서 연결하기

1. ChatGPT 웹에서 **Plugins → ＋ → Add custom MCP server**를 선택한다. Business는 관리자·소유자, Enterprise/Edu는 관리자·소유자 또는 권한을 받은 사용자가 설정할 수 있다. 메뉴가 없다면 계정 지원 여부와 조직 권한을 확인한다.
2. 이름은 `Law Semantic Diff`로 입력한다. **Connection**에 실제 HTTPS MCP 주소를 넣거나, 지원되는 **Tunnel**과 관리자가 준비한 연결을 선택한다. 로컬 stdio 설정 파일을 여기에 붙여 넣지 않는다.
3. 서버에 맞는 인증을 완료한 뒤 권한과 경고를 검토하고 **Create as a plugin**을 선택한다. 도구 목록을 확인하고 새 대화에서 해당 플러그인을 선택한다. 이전 화면에서는 **Settings → Apps → Create**에서 서버 정보 입력 후 **Scan Tools → Create**를 사용한다.

[OpenAI 설정 안내](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) · [서버 연결 및 인증](https://developers.openai.com/api/docs/guides/custom-mcp-server)

<a id="claude"></a>
## Claude에서 원격 연결하기

1. 개인 계정에서는 **Customize → Connectors → ＋ Add → Add custom connector**를 선택한다. Team·Enterprise에서는 조직 소유자가 **Organization settings → Connectors**에 먼저 추가한다.
2. 실제 HTTPS 주소를 /mcp 경로까지 입력한 뒤 **Continue**를 선택한다. 이름과 인증 방식을 확인하고 **Add**를 누른다.
3. 연결을 승인하고 새 대화에서 도구를 활성화한다. 원격 커넥터 요청은 Anthropic 서버에서 시작하므로 내 컴퓨터의 localhost를 입력하면 연결되지 않는다.

[Anthropic 원격 커넥터 안내](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)


## Gemini 맞춤 앱

[Google의 지원 요건](https://support.google.com/gemini/answer/17209137?hl=en)을 먼저 확인하세요. 지원 대상 개인 계정에서만 Gemini 웹의 Settings → Connected Apps → Custom apps에서 새 앱을 추가할 수 있습니다. 서버 URL을 넣고 Next를 선택해 인증을 마칩니다. 연결한 계정의 모바일 앱에서 @로 앱을 선택해 확인하세요. Mac의 Task가 이 연결을 대신하지 않습니다.
