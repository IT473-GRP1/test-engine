#!/usr/bin/env bash
# CodeDeploy hook: ValidateService
# A non-zero exit marks the deployment as failed (and triggers rollback if configured).
set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

URL="https://localhost/"

for attempt in 1 2 3 4 5 6; do
  # -k: the certificate is self-signed
  CODE="$(curl -sk -o /dev/null -w '%{http_code}' "$URL" || true)"
  if [[ "$CODE" == "200" ]]; then
    log "Front end is up (HTTP $CODE)"
    # Confirm the single-page-app fallback works for a client-side route
    SPA="$(curl -sk -o /dev/null -w '%{http_code}' "${URL}driver" || true)"
    [[ "$SPA" == "200" ]] || { log "SPA route /driver returned HTTP $SPA"; exit 1; }
    # Confirm HTTP redirects to HTTPS
    REDIR="$(curl -s -o /dev/null -w '%{http_code}' http://localhost/ || true)"
    [[ "$REDIR" == "301" ]] || { log "HTTP did not redirect to HTTPS (got $REDIR)"; exit 1; }
    exit 0
  fi
  log "Attempt $attempt: got HTTP ${CODE:-none}, retrying in 5s"
  sleep 5
done

log "Validation failed: $URL did not return 200"
exit 1
