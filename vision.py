"""Turns a product photo into a list of numbers (an "embedding").

Photos of the same part give similar numbers, so finding a product from a
photo means finding the saved photos whose numbers are closest. The model is
DINOv2-small (Meta, Apache 2.0 licence), run on the server's CPU with
onnxruntime. Adding photos teaches the system new parts straight away; there
is no separate training step.

The model file (88 MB) is downloaded on first use to MODEL_DIR (default
./models). To download it ahead of time:  python vision.py download
"""
import hashlib
import io
import os
import ssl
import sys
import threading
import urllib.request

import numpy as np
from PIL import Image, ImageOps

MODEL_URL = ("https://huggingface.co/onnx-community/dinov2-small/resolve/"
             "8b1f705a3a7f6f062f6bdd21986c1583d3ef105d/onnx/model.onnx")
MODEL_SHA256 = "f22797eabf810a75e41de68d378541ebea372122b25c4ce3ef25ff618250c20a"
MODEL_DIR = os.environ.get("MODEL_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "models"))
MODEL_PATH = os.path.join(MODEL_DIR, "dinov2-small.onnx")
DIM = 768          # 384 from the whole-image token + 384 averaged over image patches
SIZE = 224         # the model looks at a 224 x 224 square
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

_session = None
_lock = threading.Lock()


class PhotoError(Exception):
    """A problem with the photo itself, with a message for staff (Thai)."""


def download(path: str = MODEL_PATH) -> str:
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    digest = hashlib.sha256()
    try:  # python.org Python on Mac has no certificates of its own; use certifi's
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = None
    with urllib.request.urlopen(MODEL_URL, timeout=60, context=ctx) as res, open(tmp, "wb") as out:
        while chunk := res.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != MODEL_SHA256:
        os.remove(tmp)
        raise RuntimeError("Downloaded model file does not match the expected checksum")
    os.replace(tmp, path)
    return path


def _model():
    global _session
    if _session is None:
        with _lock:
            if _session is None:
                import onnxruntime as ort
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = int(os.environ.get("MODEL_THREADS", "2"))
                _session = ort.InferenceSession(download(), opts, providers=["CPUExecutionProvider"])
    return _session


def open_photo(data: bytes, max_side: int = 640) -> Image.Image:
    """Read an uploaded photo, turn it upright and shrink it."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception as err:
        raise PhotoError("เปิดรูปไม่ได้ ลองถ่ายใหม่อีกครั้ง") from err
    if min(img.size) < 64:
        raise PhotoError("รูปเล็กเกินไป ถ่ายให้ใกล้ขึ้น")
    img.thumbnail((max_side, max_side), Image.BICUBIC)
    return img


def jpeg(img: Image.Image, quality: int = 82) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def _pixels(img: Image.Image) -> np.ndarray:
    # Shortest side to 224, then the middle 224 x 224 square
    w, h = img.size
    s = SIZE / min(w, h)
    img = img.resize((max(SIZE, round(w * s)), max(SIZE, round(h * s))), Image.BICUBIC)
    w, h = img.size
    left, top = (w - SIZE) // 2, (h - SIZE) // 2
    img = img.crop((left, top, left + SIZE, top + SIZE))
    x = (np.asarray(img, dtype=np.float32) / 255.0 - MEAN) / STD
    return x.transpose(2, 0, 1)[None]


def _unit(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v, axis=-1, keepdims=True) + 1e-8)


def embed(img: Image.Image) -> list[float]:
    """The photo's embedding: 768 numbers, length 1 (for cosine distance)."""
    out = _model().run(None, {"pixel_values": _pixels(img)})[0][0]  # tokens x 384
    vec = np.concatenate([_unit(out[0]), _unit(out[1:].mean(axis=0))])
    return [round(float(x), 6) for x in _unit(vec)]


if __name__ == "__main__":
    if sys.argv[1:] == ["download"]:
        print("Model ready:", download())
    else:
        print(__doc__)
