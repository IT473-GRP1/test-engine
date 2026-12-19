#!/usr/bin/env bash
# Generates the long-lived, self-signed TLS certificate for Food Fast.
#
# Run this ONCE on your workstation (not on the server), then commit the output:
#   deploy/certs/foodfast.crt
#   deploy/certs/foodfast.key
# CodeDeploy ships these files with every release so every server presents the SAME
# certificate. Distribute foodfast.crt to any client/server that should trust it.
#
# Usage:
#   ./generate-self-signed-cert.sh [--force] [san1 san2 ...]
#
# Each SAN is a DNS name or an IPv4 address. Defaults:
#   foodfast.local  *.foodfast.local  localhost  127.0.0.1
#
# Examples:
#   ./generate-self-signed-cert.sh
#   ./generate-self-signed-cert.sh shop.example.internal 10.0.1.25 ec2-1-2-3-4.compute-1.amazonaws.com
#
# NOTE: browsers only accept the cert for names/IPs listed in its SAN, and will still show a
# warning unless the .crt is added to the client's trust store.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CERT_DIR="$(dirname "$HERE")/certs"
DAYS=3650   # 10 years - so it "never changes" for the life of the PoC

FORCE=0
if [[ "${1:-}" == "--force" ]]; then
  FORCE=1
  shift
fi

if [[ -e "$CERT_DIR/foodfast.crt" && $FORCE -ne 1 ]]; then
  echo "A certificate already exists at $CERT_DIR/foodfast.crt." >&2
  echo "Refusing to overwrite it: replacing it would change the cert on every server." >&2
  echo "Re-run with --force if you really want to regenerate." >&2
  exit 1
fi

SANS=("$@")
if [[ ${#SANS[@]} -eq 0 ]]; then
  SANS=(foodfast.local '*.foodfast.local' localhost 127.0.0.1)
fi

SAN_LIST=""
for s in "${SANS[@]}"; do
  if [[ "$s" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    entry="IP:${s}"
  else
    entry="DNS:${s}"
  fi
  SAN_LIST+="${SAN_LIST:+,}${entry}"
done

# The first SAN doubles as the Common Name
CN="${SANS[0]}"

mkdir -p "$CERT_DIR"

openssl req -x509 -nodes -newkey rsa:2048 -sha256 -days "$DAYS" \
  -keyout "$CERT_DIR/foodfast.key" \
  -out "$CERT_DIR/foodfast.crt" \
  -subj "/C=US/O=Food Fast/CN=${CN}" \
  -addext "subjectAltName=${SAN_LIST}" \
  -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature,keyEncipherment" \
  -addext "extendedKeyUsage=serverAuth"

chmod 600 "$CERT_DIR/foodfast.key"
chmod 644 "$CERT_DIR/foodfast.crt"

echo
echo "Created in $CERT_DIR:"
echo "  foodfast.crt  (public cert - distribute to clients/servers that should trust it)"
echo "  foodfast.key  (PRIVATE key - committed to the repo for this PoC; see README warning)"
echo
openssl x509 -in "$CERT_DIR/foodfast.crt" -noout -subject -enddate -ext subjectAltName
echo
echo "SHA-256 fingerprint:"
openssl x509 -in "$CERT_DIR/foodfast.crt" -noout -fingerprint -sha256
