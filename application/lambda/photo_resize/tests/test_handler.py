import io
import os
import sys

import boto3
import pytest
from moto import mock_aws
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import handler  # noqa: E402

BUCKET = "delivery-bucket"


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        handler._s3 = None
        client = boto3.client("s3")
        client.create_bucket(Bucket=BUCKET)
        yield client
    handler._s3 = None


def photo(size, mode="RGB", fmt="JPEG", orientation=None):
    img = Image.new(mode, size, (10, 120, 200) if mode == "RGB" else (10, 120, 200, 128))
    out = io.BytesIO()
    kwargs = {}
    if orientation:
        exif = Image.Exif()
        exif[0x0112] = orientation
        exif[0x8825] = {2: (33.0, 45.0, 0.0)}  # GPS info that must not survive
        kwargs["exif"] = exif
    img.save(out, fmt, **kwargs)
    return out.getvalue()


def opened(s3, key):
    return Image.open(io.BytesIO(s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()))


def test_direct_invoke_resizes_rotates_and_strips_metadata(s3):
    s3.put_object(Bucket=BUCKET, Key="tmp/proof-photos/FF-00001/a.jpg", Body=photo((4000, 3000), orientation=6))
    result = handler.handler({"bucket": BUCKET, "sourceKey": "tmp/proof-photos/FF-00001/a.jpg",
                              "destinationKey": "proof-photos/FF-00001/a.jpg", "maxPixels": 1280})
    assert result == {"resized": ["proof-photos/FF-00001/a.jpg"]}
    img = opened(s3, "proof-photos/FF-00001/a.jpg")
    assert img.format == "JPEG" and img.size == (960, 1280)  # rotated upright, longest side 1280
    assert not img.getexif()
    assert s3.list_objects_v2(Bucket=BUCKET, Prefix="tmp/")["KeyCount"] == 0


def test_transparent_png_from_s3_event(s3):
    s3.put_object(Bucket=BUCKET, Key="tmp/proof-photos/FF-00002/b.png", Body=photo((800, 600), "RGBA", "PNG"))
    event = {"Records": [{"s3": {"bucket": {"name": BUCKET}, "object": {"key": "tmp/proof-photos/FF-00002/b.png"}}},
                         {"s3": {"bucket": {"name": BUCKET}, "object": {"key": "proof-photos/other.jpg"}}}]}
    assert handler.handler(event) == {"resized": ["proof-photos/FF-00002/b.jpg"]}
    img = opened(s3, "proof-photos/FF-00002/b.jpg")
    assert img.mode == "RGB" and img.size == (800, 600)  # small images are not enlarged


def test_refuses_keys_outside_tmp(s3):
    with pytest.raises(ValueError):
        handler.handler({"bucket": BUCKET, "sourceKey": "proof-photos/x.jpg", "destinationKey": "proof-photos/y.jpg"})
    with pytest.raises(ValueError):
        handler.handler({"bucket": BUCKET, "sourceKey": "tmp/x.jpg", "destinationKey": "tmp/y.jpg"})


def test_rejects_non_images(s3):
    s3.put_object(Bucket=BUCKET, Key="tmp/proof-photos/bad.jpg", Body=b"not an image")
    with pytest.raises(Exception):
        handler.handler({"bucket": BUCKET, "sourceKey": "tmp/proof-photos/bad.jpg", "destinationKey": "proof-photos/bad.jpg"})
