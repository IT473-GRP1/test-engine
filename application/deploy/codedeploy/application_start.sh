#!/usr/bin/env bash
# CodeDeploy hook: ApplicationStart
set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

systemctl enable nginx
if systemctl is-active --quiet nginx; then
  log "Reloading nginx"
  systemctl reload nginx
else
  log "Starting nginx"
  systemctl start nginx
fi

# Future: when the FastAPI backend exists, install its dependencies in AfterInstall and
# restart it here, e.g.  systemctl restart foodfast-api
