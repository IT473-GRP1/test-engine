"""Proof-of-delivery photos.

On AWS (PHOTO_BUCKET and PHOTO_RESIZE_FUNCTION set):
  1. The API checks the upload is a real JPEG/PNG/WebP image under the size limit.
  2. The original goes to s3://<Delivery bucket>/tmp/proof-photos/<order>/<id>.<ext>.
     The bucket's lifecycle rule deletes tmp/ objects after a few days.
  3. The photo-resize Lambda function is invoked asynchronously. It writes a resized
     JPEG (max 1280 px, metadata such as GPS removed) to proof-photos/<order>/<id>.jpg.
  4. Viewers get a short-lived presigned URL to the resized photo once it exists.

Locally (no bucket configured) photos are kept in PHOTO_LOCAL_DIR and returned as data
URLs, without resizing.
"""

import base64
import io
import json
import logging
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from app.aws import client
from app.config import get_settings
from app.errors import ApiError, bad_request
from app.models import DeliveryPhoto, Order, User

ALLOWED = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}
RESIZE_MAX_PX = 1280
log = logging.getLogger(__name__)
PROCESSING_TIMEOUT = timedelta(minutes=15)
PRESIGN_SECONDS = 300


def _local_dir() -> Path:
    return Path(os.environ.get("PHOTO_LOCAL_DIR", ".tools/photos"))


def inspect_image(data: bytes) -> tuple[str, str]:
    """Return (content type, extension) for a valid image, or raise a 400."""
    if not data:
        raise bad_request("The photo is empty.")
    if len(data) > get_settings().max_photo_bytes:
        raise ApiError(413, f"The photo is too large. The limit is {get_settings().max_photo_bytes // (1024 * 1024)} MB.")
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise bad_request("The photo must be a JPEG, PNG or WebP image.") from None
    if fmt not in ALLOWED:
        raise bad_request("The photo must be a JPEG, PNG or WebP image.")
    return ALLOWED[fmt]


def save(db: Session, order: Order, user: User, data: bytes) -> DeliveryPhoto:
    content_type, ext = inspect_image(data)
    s = get_settings()
    photo_id = uuid.uuid4().hex
    original_key = f"tmp/proof-photos/{order.order_number}/{photo_id}.{ext}"
    resized_key = f"proof-photos/{order.order_number}/{photo_id}.jpg"
    photo = DeliveryPhoto(
        order_id=order.id, uploaded_by=user.id, original_key=original_key, resized_key=resized_key,
        content_type=content_type, size_bytes=len(data), status="processing", created_at=datetime.now(UTC),
    )

    if s.photo_bucket:
        if not s.photo_resize_function:
            raise ApiError(503, "Photo processing isn't configured.")
        try:
            client("s3").put_object(Bucket=s.photo_bucket, Key=original_key, Body=data, ContentType=content_type)
            client("lambda").invoke(
                FunctionName=s.photo_resize_function,
                InvocationType="Event",
                Payload=json.dumps(
                    {"bucket": s.photo_bucket, "sourceKey": original_key, "destinationKey": resized_key, "maxPixels": RESIZE_MAX_PX}
                ).encode(),
            )
        except (ClientError, BotoCoreError):
            # An uploaded original without a resize job just expires with the rest of tmp/.
            log.exception("Photo upload for %s failed", order.order_number)
            raise ApiError(503, "The photo couldn't be saved right now. Please try again.") from None
    else:
        target = _local_dir() / resized_key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        photo.status, photo.processed_at, photo.content_type = "ready", datetime.now(UTC), content_type

    db.add(photo)
    return photo


def refresh_status(photo: DeliveryPhoto) -> None:
    """Mark a photo ready once the Lambda has written the resized copy (or failed if it never does)."""
    s = get_settings()
    if photo.status != "processing" or not s.photo_bucket:
        return
    try:
        client("s3").head_object(Bucket=s.photo_bucket, Key=photo.resized_key)
    except ClientError as exc:
        if exc.response["Error"]["Code"] not in ("404", "NoSuchKey", "NotFound"):
            raise
        if datetime.now(UTC) - photo.created_at > PROCESSING_TIMEOUT:
            photo.status = "failed"
        return
    photo.status, photo.processed_at, photo.content_type = "ready", datetime.now(UTC), "image/jpeg"


def view_url(photo: DeliveryPhoto) -> str | None:
    if photo.status != "ready":
        return None
    s = get_settings()
    if s.photo_bucket:
        return client("s3").generate_presigned_url(
            "get_object", Params={"Bucket": s.photo_bucket, "Key": photo.resized_key}, ExpiresIn=PRESIGN_SECONDS
        )
    path = _local_dir() / photo.resized_key
    if not path.exists():
        return None
    return f"data:{photo.content_type};base64,{base64.b64encode(path.read_bytes()).decode()}"


def describe(photo: DeliveryPhoto) -> dict:
    refresh_status(photo)
    return {
        "id": photo.id,
        "status": photo.status,
        "uploadedAt": photo.created_at,
        "url": view_url(photo),
    }
