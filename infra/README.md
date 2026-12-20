# Remote MCP deployment

Run operator commands from the repository root with `AWS_PROFILE=roboco` exported.
Use the Seoul region. Never put the MCP credential in a URL, issue, or workflow.

## Deploy a release

Run `gh workflow run deploy-mcp.yml --ref main`. Check the Deploy MCP run
in Actions. The job verifies the snapshot, builds a Linux x86 image, assumes
the publishing role using GitHub OIDC, and updates Lambda by digest.
The role trusts only the immutable repository subject on main.
It cannot deploy CDK stacks.

The run succeeds only if the deployed endpoint passes the end-to-end check.
`infra/release.sh` records the image that is serving, puts the new image on
the function and runs `uv run --locked --extra mcp python -m infra.smoke`.
If the check fails, the script restores the recorded image, runs the check
again to report whether the restored service is healthy, and fails the run.
The `live` tag in ECR moves only after the check passes. A later
`cdk deploy` therefore cannot bring back a rejected image.

The check calls the public endpoint as a client. It expects an anonymous request
to be rejected, exercises the four core tools and both archive tools, and
compares the answers with `current.json` in the edition bucket. The server must
serve exactly the published edition, not the built-in research fallback, and
the edition must not be stale. When the edition holds upcoming text, the check
reads the article named in `upcoming.sample` and looks for its version in
`compare_editions`. For this the publishing role can read the shared credential
at `/lawdiff/mcp/token` and `current.json`. The credential stays in process
memory and is never printed. Anyone who can change `main` can therefore reach
the credential, as they already could by deploying code to the function.

Run the same check by hand at any time with operator credentials.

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
costs. Three concurrent executions and a 40-second timeout limit resource use.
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

## MCP server logs

CloudWatch Logs retains the Lambda log group for seven days. A subscription
for all events sends gzip batches through Amazon Data Firehose to a private
S3 bucket in Seoul. The 60-second buffer is a delivery hint. Use the
`LawDiffService` stack output `McpLogBucket` to locate the archive.

- `live/YYYY/MM/DD/HH/` uses UTC delivery time. Each gzip stream contains
  CloudWatch JSON envelopes. Deduplicate by log group and event ID.
- `backfill/` contains events available before the subscription started.
- Check `errors/` and the delivery stream's CloudWatch logs for failures.

S3 Lifecycle expires objects 365 days after creation. Deletion is asynchronous.
The bucket remains if the stack is deleted. This policy does not enforce
immutable storage. Keep log contents private.

```sh
bucket=$(aws cloudformation describe-stacks --region ap-northeast-2 \
  --stack-name LawDiffService --output text \
  --query 'Stacks[0].Outputs[?OutputKey==`McpLogBucket`].OutputValue | [0]')
aws s3 ls "s3://$bucket/live/" --recursive
aws s3api get-bucket-lifecycle-configuration --bucket "$bucket"
```
