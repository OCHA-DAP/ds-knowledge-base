#!/usr/bin/env bash
# The outside partner's own key for the staff data MCP (KB_MCP_STAFF_PARTNER_TOKEN). Never printed.
#
#   mcp_server/deploy/partner_token.sh create   # a new random key (replaces the old one); app restarts
#   mcp_server/deploy/partner_token.sh copy     # put the current key on the clipboard (macOS)
#   mcp_server/deploy/partner_token.sh remove   # take the partner's access away; app restarts
set -euo pipefail

RG=IMB-CHD-DataScience-EastUS2
APP="${STAFF_DATA_APP:-chd-ds-kb-mcp-internal}"
NAME=KB_MCP_STAFF_PARTNER_TOKEN

case "${1:-}" in
  create) az webapp config appsettings set -g "$RG" -n "$APP" -o none --settings "$NAME=$(openssl rand -hex 32)"
          echo "partner key set on $APP" ;;
  copy)   k=$(az webapp config appsettings list -g "$RG" -n "$APP" --query "[?name=='$NAME'].value" -o tsv)
          [ -n "$k" ] || { echo "no partner key is set"; exit 1; }
          printf %s "$k" | pbcopy; echo "partner key copied to the clipboard (${#k} characters)" ;;
  remove) az webapp config appsettings delete -g "$RG" -n "$APP" -o none --setting-names "$NAME"
          echo "partner key removed from $APP" ;;
  *) grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
