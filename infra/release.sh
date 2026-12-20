#!/usr/bin/env bash
# Put an image on the MCP function and keep it only if the deployed endpoint
# passes the end-to-end check. Otherwise restore the image that was serving.
set -euo pipefail
image="$1"
name=lawdiff-mcp
check=${LAWDIFF_RELEASE_CHECK:-uv run --locked --extra mcp python -m infra.smoke}

serve() {
  aws lambda update-function-code --function-name "$name" --image-uri "$1" \
    --query LastUpdateStatus --output text
  aws lambda wait function-updated --function-name "$name"
}

# A tag such as live moves with every push. Only a digest names the old image.
previous=$(aws lambda get-function --function-name "$name" \
  --query Code.ResolvedImageUri --output text)
[[ "$previous" == *@sha256:* ]]
serve "$image"
if $check; then
  echo "Release verified: $image"
  exit 0
fi
echo "Release check failed. Restoring $previous" >&2
serve "$previous"
if $check; then
  echo "Restored image passes the check. The new image was rejected." >&2
else
  echo "Restored image also fails. Check the published edition and service state." >&2
fi
exit 1
