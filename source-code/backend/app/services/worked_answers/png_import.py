"""Validation for Admin-supplied AI worked-answer illustrations."""
import base64
import binascii
import hashlib
from io import BytesIO

from PIL import Image
from app.errors import DomainError

MAX_BYTES = 2 * 1024 * 1024
MAX_PIXELS = 4_000_000


def sanitize_png(encoded: str) -> bytes:
    try:
        source = base64.b64decode(encoded, validate=True)
        if len(source) > MAX_BYTES or not source.startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError
        with Image.open(BytesIO(source), formats=['PNG']) as image:
            if image.width * image.height > MAX_PIXELS or image.n_frames != 1:
                raise ValueError
            image.verify()
        with Image.open(BytesIO(source), formats=['PNG']) as image:
            clean = image.convert('RGBA')
            clean.info.clear()
            output = BytesIO()
            clean.save(output, format='PNG')
        if output.tell() > MAX_BYTES:
            raise ValueError
        return output.getvalue()
    except (ValueError, binascii.Error, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise DomainError('invalid_worked_answer_png', 'Provide a single valid PNG of up to 2 MiB and 4 million pixels.', 422) from exc


def object_key(answer_id, digest):
    return f'generated-answers/{answer_id}/import/{digest}.png'


def read_png(storage, answer_id, solution):
    digest = solution['pngSha256']
    image = storage.get(object_key(answer_id, digest), 'image/png').content
    if hashlib.sha256(image).hexdigest() != digest:
        raise DomainError('worked_answer_png_changed', 'Import the worked-answer image again.', 409)
    return image
