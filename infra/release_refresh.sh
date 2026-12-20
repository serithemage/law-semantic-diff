#!/usr/bin/env bash
# Deploy the scheduled collector and keep it only if one real collection run
# publishes an edition that passes verification and that the MCP endpoint serves.
# Otherwise restore the function code that was running. Run from the repository
# root with operator credentials. The schedule keeps its current state.
set -euo pipefail
name=lawdiff-refresh
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

check() {
  LAW_EDITION_BUCKET=$(aws lambda get-function-configuration --function-name lawdiff-mcp \
    --query Environment.Variables.LAW_EDITION_BUCKET --output text)
  export LAW_EDITION_BUCKET
  error=$(aws lambda invoke --function-name "$name" --cli-read-timeout 920 \
    "$work/result.json" --query FunctionError --output text)
  [[ "$error" == None ]] || { echo "Collection run failed" >&2; return 1; }
  aws s3 cp "s3://$LAW_EDITION_BUCKET/current.json" "$work/current.json" --only-show-errors
  python3 - "$work/result.json" "$work/current.json" <<'PY' || return 1
import json, sys
result, current = (json.load(open(p)) for p in sys.argv[1:])
keys = ("version", "as_of", "checked_at", "sha256", "inventory")
if any(result[k] != current[k] for k in keys):
    sys.exit("The run did not publish the edition it reported")
print("OK collection run", result["version"], result["checked_at"])
PY
  # Download the published edition again and check its digest and contents.
  uv run --locked --with boto3==1.45.3 python -m national.refresh verify >/dev/null || return 1
  echo "OK published edition restored and verified"
  uv run --locked --extra mcp python -m infra.smoke
}

state=$(aws events list-rules --query "Rules[?starts_with(Name,'LawDiffRefresh-')].State | [0]" --output text)
scheduled=()
[[ "$state" == ENABLED ]] && scheduled=(-c scheduled=true)
bucket=$(aws lambda get-function-configuration --function-name lawdiff-mcp \
  --query Environment.Variables.LAW_EDITION_BUCKET --output text)
curl -fsS -o "$work/previous.zip" "$(aws lambda get-function --function-name "$name" \
  --query Code.Location --output text)"
(cd infra && npx cdk deploy -a 'node refresh.js' LawDiffRefresh --require-approval never \
  ${scheduled[@]+"${scheduled[@]}"} --parameters EditionBucket="$bucket")
if ${LAWDIFF_RELEASE_CHECK:-check}; then
  echo "Collector release verified. Schedule: $state"
  exit 0
fi
echo "Release check failed. Restoring the previous collector code" >&2
aws lambda update-function-code --function-name "$name" \
  --zip-file "fileb://$work/previous.zip" --query LastUpdateStatus --output text
aws lambda wait function-updated --function-name "$name"
echo "Previous code restored. The stack now differs from its template until the next deploy." >&2
echo "If the failed run published an edition, see rollback in national/EDITIONS.md." >&2
exit 1
