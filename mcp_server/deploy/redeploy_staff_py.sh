#!/usr/bin/env bash
# The staff chatbot's Python box (TEST): slot `staff-py` on chd-ds-demos, running this repo's MCP
# server with KB_MCP_PY_STAFF=1 (mcp_server/staff/pybox.py). Run BY A HUMAN from the repo root:
#
#   mcp_server/deploy/redeploy_staff_py.sh create    # the slot (no settings copied) + base settings
#   mcp_server/deploy/redeploy_staff_py.sh deploy    # zip HEAD's public tree + push (Oryx builds it)
#
# The box must hold NOTHING of ours but three tokens (its own MCP bearer, the data API token, and
# the data API's address): the server refuses to start with DB, blob or usage credentials in its
# settings. The tokens are set by mcp_server/deploy/staff_tokens.sh, never here.
set -euo pipefail

RG=IMB-CHD-DataScience-EastUS2
APP=chd-ds-demos
SLOT=staff-py

cd "$(git rev-parse --show-toplevel)"
test -d mcp_server || { echo "run from the ds-knowledge-base repo"; exit 1; }

cmd_create() {
  az webapp deployment slot create -n "$APP" -g "$RG" --slot "$SLOT" -o none   # no --configuration-source
  az webapp config set -n "$APP" -g "$RG" --slot "$SLOT" --linux-fx-version "PYTHON|3.11" \
    --startup-file "python -m mcp_server.server" --always-on true -o none
  az webapp config appsettings set -n "$APP" -g "$RG" --slot "$SLOT" -o none --settings \
    SCM_DO_BUILD_DURING_DEPLOYMENT=true KB_MCP_TRANSPORT=http KB_MCP_AUTH=token \
    KB_MCP_ENABLE_PYTHON=1 KB_MCP_PY_STAFF=1 KB_MCP_AA_PREFIX=off KB_SELF_REFRESH=0
  # nothing of the parent's may be on this slot: it must start empty of credentials
  local names; names=$(az webapp config appsettings list -n "$APP" -g "$RG" --slot "$SLOT" --query "[].name" -o tsv)
  if grep -qE '^(DSCI_AZ_|AZURE_|KB_USAGE_DB)' <<<"$names"; then echo "credentials on the slot: remove them"; exit 1; fi
  echo "created https://$(az webapp show -n "$APP" -g "$RG" --slot "$SLOT" --query defaultHostName -o tsv) — now run staff_tokens.sh, then deploy"
}

cmd_deploy() {
  local TMP; TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
  git archive --format=tar HEAD | tar -x -C "$TMP"
  # the public tree only: never the internal corpus
  for d in drive style-reference mcp; do test ! -e "$TMP/$d" || { echo "$d/ in the tree: refusing"; exit 1; }; done
  cat mcp_server/requirements.txt mcp_server/staff/requirements-pybox.txt > "$TMP/requirements.txt"
  (cd "$TMP" && zip -qr app.zip . -x "*.pyc" -x "__pycache__/*")
  echo "deploying $(du -h "$TMP/app.zip" | cut -f1) to $APP/$SLOT …"
  az webapp deploy -n "$APP" -g "$RG" --slot "$SLOT" --src-path "$TMP/app.zip" --type zip
  echo "verify: curl -s -o /dev/null -w '%{http_code}' -X POST https://$(az webapp show -n "$APP" -g "$RG" --slot "$SLOT" --query defaultHostName -o tsv)/mcp   # 401 without the bearer"
}

case "${1:-}" in
  create) cmd_create ;;
  deploy) cmd_deploy ;;
  *) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
