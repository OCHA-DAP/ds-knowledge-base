#!/usr/bin/env bash
# Set (or change) the three tokens that connect the staff chatbot's parts. Never printed; run again
# to change them all. Each app restarts.
#
#   STAFF_DATA_APP=<web app holding the staff data endpoint> mcp_server/deploy/staff_tokens.sh
#
#   token 1  chatbot → staff data MCP     KB_MCP_STAFF_TOKEN on the data app,     KB_CHAT_STAFF_DATA_MCP_TOKEN on the chatbot
#   token 2  Python box → staff data API  KB_MCP_STAFF_API_TOKEN on the data app, KB_MCP_PY_DATA_TOKEN on the Python box
#   token 3  chatbot → Python box         KB_MCP_STATIC_TOKEN on the Python box,  KB_CHAT_STAFF_PY_TOKEN on the chatbot
#
# The data app must already hold the DB READ credentials (DSCI_AZ_DB_{PROD,DEV}_*, hosts = the
# private endpoint addresses) and reach them. The chatbot's own password and Claude login for the
# tier are set separately (ds-kb-chatbot: deploy/azure-webapp.sh secrets-staff).
set -euo pipefail

RG=IMB-CHD-DataScience-EastUS2
DATA_APP="${STAFF_DATA_APP:?set STAFF_DATA_APP (the web app that serves /staff)}"
PY_APP=chd-ds-demos PY_SLOT=staff-py
CHAT_APP=chd-ds-kb-chat

t1=$(openssl rand -hex 32); t2=$(openssl rand -hex 32); t3=$(openssl rand -hex 32)
# the real hostnames: a slot's carries a random suffix, so never build one from the names
data_host=$(az webapp show -g "$RG" -n "$DATA_APP" --query defaultHostName -o tsv)
py_host=$(az webapp show -g "$RG" -n "$PY_APP" --slot "$PY_SLOT" --query defaultHostName -o tsv)
test -n "$data_host" && test -n "$py_host" || { echo "could not read a hostname"; exit 1; }
data_url="https://$data_host/staff"
py_url="https://$py_host/mcp"

az webapp config appsettings set -g "$RG" -n "$DATA_APP" -o none --settings \
  KB_MCP_STAFF=1 KB_MCP_STAFF_TOKEN="$t1" KB_MCP_STAFF_API_TOKEN="$t2"
az webapp config appsettings set -g "$RG" -n "$PY_APP" --slot "$PY_SLOT" -o none --settings \
  KB_MCP_STATIC_TOKEN="$t3" KB_MCP_PY_DATA_URL="$data_url/api" KB_MCP_PY_DATA_TOKEN="$t2"
az webapp config appsettings set -g "$RG" -n "$CHAT_APP" -o none --settings \
  KB_CHAT_STAFF_DATA_MCP_URL="$data_url/mcp" KB_CHAT_STAFF_DATA_MCP_TOKEN="$t1" \
  KB_CHAT_STAFF_PY_URL="$py_url" KB_CHAT_STAFF_PY_TOKEN="$t3"
echo "staff tokens set on $DATA_APP, $PY_APP/$PY_SLOT and $CHAT_APP"
