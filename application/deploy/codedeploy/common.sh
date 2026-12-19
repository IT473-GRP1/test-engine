#!/usr/bin/env bash
# Shared settings for the CodeDeploy lifecycle hooks. Sourced, not executed.

# Node.js major version to build the front end with (official nodejs.org binaries).
# 26 is the current LTS ("Lithium"). Vite 8 needs Node >= 20.19 / 22.12.
export NODE_MAJOR="${NODE_MAJOR:-26}"

export RELEASE_DIR=/opt/foodfast/release   # where CodeDeploy places the repo (appspec `files:`)
export WEB_ROOT=/var/www/foodfast          # nginx document root
export NODE_PREFIX=/opt/node               # where Node is installed
export CERT_DIR=/etc/nginx/certs
export NGINX_CONF=/etc/nginx/conf.d/foodfast.conf

log() { echo "[foodfast-deploy] $*"; }
