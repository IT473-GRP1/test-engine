#!/usr/bin/env bash
# CodeDeploy hook: BeforeInstall
# Idempotent server preparation. Safe on a brand-new instance and on every later deploy.
set -euo pipefail
# shellcheck source=common.sh
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

log "Installing system packages (nginx, openssl, rsync, tar, xz)"
dnf install -y nginx openssl rsync tar xz

mkdir -p "$RELEASE_DIR" "$WEB_ROOT" "$CERT_DIR"

# Install Node.js from nodejs.org if the wanted major version is not already present.
# Using the official binary avoids depending on which Node versions dnf happens to package.
CURRENT_MAJOR=""
if [[ -x "$NODE_PREFIX/bin/node" ]]; then
  CURRENT_MAJOR="$("$NODE_PREFIX/bin/node" -p 'process.versions.node.split(".")[0]')"
fi

if [[ "$CURRENT_MAJOR" != "$NODE_MAJOR" ]]; then
  case "$(uname -m)" in
    x86_64)  NODE_ARCH=x64 ;;
    aarch64) NODE_ARCH=arm64 ;;
    *) log "Unsupported CPU architecture: $(uname -m)"; exit 1 ;;
  esac

  log "Installing Node.js v${NODE_MAJOR}.x (${NODE_ARCH})"
  BASE_URL="https://nodejs.org/dist/latest-v${NODE_MAJOR}.x"
  TMP="$(mktemp -d)"
  trap 'rm -rf "$TMP"' EXIT

  curl -fsSL "$BASE_URL/SHASUMS256.txt" -o "$TMP/SHASUMS256.txt"
  TARBALL="$(grep -oE "node-v[0-9.]+-linux-${NODE_ARCH}\.tar\.xz" "$TMP/SHASUMS256.txt" | head -1)"
  [[ -n "$TARBALL" ]] || { log "Could not find a Node tarball for v${NODE_MAJOR}"; exit 1; }

  curl -fsSL "$BASE_URL/$TARBALL" -o "$TMP/$TARBALL"
  (cd "$TMP" && grep " ${TARBALL}\$" SHASUMS256.txt | sha256sum -c -)

  rm -rf "$NODE_PREFIX"
  mkdir -p "$NODE_PREFIX"
  tar -xJf "$TMP/$TARBALL" -C "$NODE_PREFIX" --strip-components=1
  log "Node $("$NODE_PREFIX/bin/node" -v) / npm $("$NODE_PREFIX/bin/npm" -v) installed"
else
  log "Node.js $("$NODE_PREFIX/bin/node" -v) already installed"
fi
