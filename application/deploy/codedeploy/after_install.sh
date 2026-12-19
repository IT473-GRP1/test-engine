#!/usr/bin/env bash
# CodeDeploy hook: AfterInstall
# Repo files are now in $RELEASE_DIR. Build the React app, then publish the build, the TLS
# certificate (shipped in the repo), and the nginx config.
set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

export PATH="$NODE_PREFIX/bin:$PATH"

# ---------- 1. Build the front end ----------
log "Building front end"
cd "$RELEASE_DIR/frontend"
# VITE_* values are read at build time. Put overrides (e.g. VITE_USE_MOCK_API=false once the
# backend is live) in /etc/foodfast/frontend.env on the server; it is optional.
if [[ -f /etc/foodfast/frontend.env ]]; then
  set -a
  # shellcheck disable=SC1091
  source /etc/foodfast/frontend.env
  set +a
fi
npm ci --no-audit --no-fund
npm run build

# ---------- 2. Publish static files ----------
log "Publishing build to $WEB_ROOT"
rsync -a --delete "$RELEASE_DIR/frontend/dist/" "$WEB_ROOT/"
chown -R nginx:nginx "$WEB_ROOT"

# ---------- 3. TLS certificate (same cert on every server) ----------
log "Installing TLS certificate from the repository"
install -d -m 755 "$CERT_DIR"
install -m 644 "$RELEASE_DIR/deploy/certs/foodfast.crt" "$CERT_DIR/foodfast.crt"
install -m 600 "$RELEASE_DIR/deploy/certs/foodfast.key" "$CERT_DIR/foodfast.key"

# ---------- 4. nginx configuration ----------
log "Installing nginx config"
install -m 644 "$RELEASE_DIR/deploy/nginx/foodfast.conf" "$NGINX_CONF"

# The stock Amazon Linux nginx.conf has its own default `server {}` on :80 that conflicts with
# ours (both claim default_server). Remove it once, keeping a backup.
if grep -qE '^\s*server\s*\{' /etc/nginx/nginx.conf; then
  log "Removing stock default server block from /etc/nginx/nginx.conf (backup: nginx.conf.orig)"
  cp -n /etc/nginx/nginx.conf /etc/nginx/nginx.conf.orig
  python3 - <<'PY'
import re
p = "/etc/nginx/nginx.conf"
s = open(p).read()
m = re.search(r'^\s*server\s*\{', s, re.M)
if m:
    depth, i = 0, m.start()
    while i < len(s):
        if s[i] == '{':
            depth += 1
        elif s[i] == '}':
            depth -= 1
            if depth == 0:
                s = s[:m.start()] + s[i + 1:]
                break
        i += 1
    open(p, "w").write(s)
PY
fi

log "Validating nginx configuration"
nginx -t
