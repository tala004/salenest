"""Image uploads: real-type check, size limit, resize, strip metadata, random names."""
import os
import uuid

from flask import current_app
from PIL import Image as PILImage, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
# A small file can still unpack into a huge picture ("decompression bomb")
# that would eat the server's memory. 40 MP is far above any phone photo.
MAX_PIXELS = 40_000_000
PILImage.MAX_IMAGE_PIXELS = MAX_PIXELS
THUMB_PREFIX = "thumb_"


class ImageError(ValueError):
    """Raised with a translation key, e.g. 'err.image_type'."""


def _upload_dir():
    path = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(path, exist_ok=True)
    return path


def _file_size(storage):
    stream = storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    return size


def validate_upload(storage):
    """Check the real file content, not the extension. Raises ImageError."""
    if _file_size(storage) > current_app.config["MAX_IMAGE_BYTES"]:
        raise ImageError("err.image_size")
    try:
        with PILImage.open(storage.stream) as img:
            fmt = img.format
            if img.width * img.height > MAX_PIXELS:
                raise ImageError("err.image_size")
            img.verify()
    except ImageError:
        raise
    except PILImage.DecompressionBombError:
        raise ImageError("err.image_size")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageError("err.image_type")
    finally:
        storage.stream.seek(0)
    if fmt not in ALLOWED_FORMATS:
        raise ImageError("err.image_type")


def save_upload(storage):
    """Validate, resize and save as WEBP with no EXIF. Returns the stored filename."""
    validate_upload(storage)
    with PILImage.open(storage.stream) as img:
        img = ImageOps.exif_transpose(img)          # keep orientation, then drop EXIF
        img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
        return save_pil_image(img)


def save_avatar(storage, side=512):
    """Profile photo: same checks as product photos, centre-cropped to a square."""
    validate_upload(storage)
    with PILImage.open(storage.stream) as img:
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
        img = ImageOps.fit(img, (side, side), method=PILImage.LANCZOS)
        return save_pil_image(img)


def save_pil_image(img):
    folder = _upload_dir()
    name = f"{uuid.uuid4().hex}.webp"
    main = img.copy()
    main.thumbnail((current_app.config["IMAGE_MAX_SIDE"],) * 2)
    main.save(os.path.join(folder, name), "WEBP", quality=82, method=4)
    thumb = img.copy()
    thumb.thumbnail((current_app.config["THUMB_MAX_SIDE"],) * 2)
    thumb.save(os.path.join(folder, THUMB_PREFIX + name), "WEBP", quality=75, method=4)
    return name


def delete_files(filename):
    folder = current_app.config["UPLOAD_FOLDER"]
    for fname in (filename, THUMB_PREFIX + filename):
        try:
            os.remove(os.path.join(folder, fname))
        except FileNotFoundError:
            pass
