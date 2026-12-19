#!/usr/bin/env bash
# Builds photo-resize.zip for the photo-resize Lambda function (cs-testapp-lambda.yaml):
# handler.py plus Pillow wheels for the Lambda runtime (Linux x86_64, Python 3.14).
#
#   ./build.sh                        # writes dist/photo-resize-<hash>.zip
#   ./build.sh s3://my-bucket/lambda  # also uploads it and prints the stack parameters
#
# Uses uv from backend/.tools (run backend/scripts/setup-dev.sh first) or any uv on PATH.
set -euo pipefail
cd "$(dirname "$0")"
UV="../../backend/.tools/bootstrap/bin/uv"
[[ -x "$UV" ]] || UV="$(command -v uv || true)"
[[ -n "$UV" ]] || { echo "uv not found. Run backend/scripts/setup-dev.sh first." >&2; exit 1; }

RUNTIME_PYTHON=3.14
rm -rf build && mkdir -p build/pkg dist
"$UV" pip install --quiet --target build/pkg --only-binary :all: \
  --python-platform x86_64-manylinux_2_28 --python-version "$RUNTIME_PYTHON" -r requirements.txt
cp handler.py build/pkg/

# Content hash in the name: a new key makes CloudFormation update the function code.
HASH="$(cd build/pkg && find . -type f -not -path '*/__pycache__/*' | LC_ALL=C sort | xargs shasum -a 256 | shasum -a 256 | cut -c1-12)"
ZIP="dist/photo-resize-$HASH.zip"
rm -f dist/photo-resize-*.zip
python3 - "$ZIP" <<'PY'
import os, sys, zipfile
out = sys.argv[1]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for root, dirs, files in os.walk("build/pkg"):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in sorted(files):
            path = os.path.join(root, name)
            info = zipfile.ZipInfo(os.path.relpath(path, "build/pkg"), date_time=(2020, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(path, "rb") as f:
                z.writestr(info, f.read())
PY
rm -rf build
echo "Built $ZIP ($(du -h "$ZIP" | cut -f1))"

if [[ $# -ge 1 ]]; then
  DEST="${1%/}"
  aws s3 cp "$ZIP" "$DEST/$(basename "$ZIP")" --region us-east-2 --only-show-errors
  BUCKET="${DEST#s3://}"; BUCKET="${BUCKET%%/*}"
  PREFIX="${DEST#s3://$BUCKET}"; PREFIX="${PREFIX#/}"
  echo "Uploaded. Stack parameters:"
  echo "  CodeS3Bucket=$BUCKET"
  echo "  CodeS3Key=${PREFIX:+$PREFIX/}$(basename "$ZIP")"
fi
