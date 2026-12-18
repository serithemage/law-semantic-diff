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
   the decrypted token. Clients requiring interactive OAuth need a gateway.

The function URL accepts public HTTPS requests. The handler verifies the
token before processing MCP requests. Invalid requests still incur invocation
costs. Three concurrent executions and a 20-second timeout limit resource use.
Rotate the SecureString to revoke access. Cached values expire within 60 seconds.
