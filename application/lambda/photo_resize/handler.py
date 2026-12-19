"""Resize proof-of-delivery photos.

The API uploads the driver's original photo to ``tmp/proof-photos/<order>/<id>.jpg`` in the
Delivery bucket and invokes this function asynchronously with::

    {"bucket": "...", "sourceKey": "tmp/...", "destinationKey": "proof-photos/...jpg", "maxPixels": 1280}

S3 "ObjectCreated" event records for keys under ``tmp/proof-photos/`` are also accepted, so the
function can be wired to a bucket notification instead.

The photo is rotated upright from its EXIF orientation, shrunk so its longest side is at most
``maxPixels``, and saved as a JPEG with all metadata (including GPS) removed. The original is
deleted afterwards; the bucket's lifecycle rule on ``tmp/`` cleans up anything left behind.
"""

import io
import logging
import os
import urllib.parse

import boto3
from PIL import Image, ImageOps

log = logging.getLogger()
log.setLevel(logging.INFO)

SOURCE_PREFIX = "tmp/"
DEFAULT_MAX_PIXELS = int(os.environ.get("MAX_PIXELS", "1280"))
JPEG_QUALITY = int(os.environ.get("JPEG_QUALITY", "82"))
MAX_SOURCE_BYTES = 15 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 50_000_000  # refuse decompression bombs

_s3 = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def resize(data: bytes, max_pixels: int) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((max_pixels, max_pixels), Image.Resampling.LANCZOS)
        if img.mode != "RGB":
            background = Image.new("RGB", img.size, (255, 255, 255))
            rgba = img.convert("RGBA")
            background.paste(rgba, mask=rgba.getchannel("A"))
            img = background
        out = io.BytesIO()
        img.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)  # no exif= → metadata dropped
        return out.getvalue()


def jobs(event: dict):
    if "sourceKey" in event:
        yield event["bucket"], event["sourceKey"], event["destinationKey"], int(event.get("maxPixels") or DEFAULT_MAX_PIXELS)
        return
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        if not key.startswith(SOURCE_PREFIX):
            continue
        dest = key[len(SOURCE_PREFIX):].rsplit(".", 1)[0] + ".jpg"
        yield bucket, key, dest, DEFAULT_MAX_PIXELS


def handler(event, context=None):
    done = []
    for bucket, source, dest, max_pixels in jobs(event):
        if not source.startswith(SOURCE_PREFIX) or dest.startswith(SOURCE_PREFIX) or source == dest:
            raise ValueError(f"Refusing to process {source!r} -> {dest!r}")
        obj = s3().get_object(Bucket=bucket, Key=source)
        if obj["ContentLength"] > MAX_SOURCE_BYTES:
            raise ValueError(f"{source} is too large ({obj['ContentLength']} bytes)")
        body = resize(obj["Body"].read(), max(64, min(max_pixels, 4096)))
        s3().put_object(Bucket=bucket, Key=dest, Body=body, ContentType="image/jpeg",
                        CacheControl="private, max-age=31536000, immutable")
        s3().delete_object(Bucket=bucket, Key=source)
        log.info("Resized s3://%s/%s -> %s (%d bytes)", bucket, source, dest, len(body))
        done.append(dest)
    return {"resized": done}
