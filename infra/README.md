# Remote MCP deployment

Run operator commands from the repository root with `AWS_PROFILE=roboco` exported.
Use the Seoul region. Never put the MCP credential in a URL, issue, or workflow.

## Deploy a release

Run `gh workflow run deploy-mcp.yml --ref main`. Check the Deploy MCP run
in Actions. The job verifies the snapshot, builds a Linux x86 image, assumes
the publishing role using GitHub OIDC, and updates Lambda by digest.
The role trusts only the immutable repository subject on main.
It cannot read the SSM token or deploy CDK stacks.

After deployment, run `uv run --locked --extra mcp python -m infra.smoke`.
This checks anonymous rejection and exercises all four tools.

## Provision infrastructure

The account needs a bootstrapped CDK environment and a single GitHub OIDC
provider. This stack creates that provider. Import an existing provider instead
if one already exists. Create a random 256-bit SecureString at
`/lawdiff/mcp/token` in Parameter Store before serving requests.

1. Run `cd infra && npm ci`.
2. Run `npx cdk deploy -a 'node app.js' LawDiffDelivery`.
3. Set the repository variable `LAWDIFF_PUBLISH_ROLE` to the Publisher output.
4. Start Deploy MCP. Once ECR receives the first live image, run
   `npx cdk deploy -a 'node app.js' LawDiffService` within five minutes.
5. Append `mcp` to the Endpoint output. Configure a Streamable HTTP client
   with an Authorization header containing `Bearer` followed by a space and
   the decrypted token. For interactive OAuth, follow the instructions below.

The function URL accepts public HTTPS requests. The handler verifies the
token before processing MCP requests. Invalid requests still incur invocation
costs. Three concurrent executions and a 20-second timeout limit resource use.
Rotate the SecureString to revoke access. Cached values expire within 60 seconds.

## Approve and revoke individual users

Use `python3 -m infra.access issue NAME` with a unique lowercase identifier.
The command writes a random login key to the SecureString
`/lawdiff/oauth/NAME` and enables its hash for one year. Give the key only
to the intended user through a private channel. Never send it to an AI chat.
Use `python3 -m infra.access revoke NAME` to disable the login and existing
access and refresh tokens. Do not edit the SecureString directly.

ChatGPT and Gemini use dynamic registration, S256 PKCE and explicit consent.
Access tokens expire after an hour. Refresh tokens rotate on use and expire
after 30 days of inactivity. Use `uv run --locked --extra mcp --extra mcp-lambda python -m infra.oauth_check`
for offline protocol tests. Claude retains its independent shared Bearer credential.

## ChatGPT mobile experiment

Run `(cd infra/plugin && zip ../law-semantic-diff.zip plugin.json mcp.json)`.
The ZIP contains only a server address and portable plugin metadata. It relies on
OAuth discovery. Where available, import it through Plugins → Add ZIP file on
ChatGPT web. Connect, then check the same workspace on mobile. Verify actual
tool execution. Mobile support for this plugin remains unconfirmed.

This personal test package is not a public submission. The
[public plugin process](https://developers.openai.com/plugins/deploy/submission)
also requires OpenAI authentication metadata, domain verification, reviewer
access and test cases. Never include credentials in a plugin package.
