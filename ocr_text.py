"""Local screenshot OCR for D2R item tooltips."""
from __future__ import annotations

import io
import logging
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import numpy as np
from PIL import Image, ImageOps


SUPPORTED_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff",
})
WHITESPACE = re.compile(r"[ \t\u00a0]+")


class OCRUnavailableError(RuntimeError):
    """Raised when the local OCR runtime cannot be loaded."""


@dataclass(frozen=True)
class OCRTextLine:
    text: str
    raw_text: str
    confidence: float
    box: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class OCRResult:
    lines: tuple[OCRTextLine, ...]
    width: int
    height: int
    scale: float
    elapsed_ms: int

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


_ENGINE = None
_ENGINE_LOCK = threading.Lock()


def _get_engine():
    global _ENGINE
    if _ENGINE is not None:
        return _ENGINE
    with _ENGINE_LOCK:
        if _ENGINE is not None:
            return _ENGINE
        try:
            from rapidocr import RapidOCR
        except ImportError as exc:
            raise OCRUnavailableError(
                "本地 OCR 组件未安装，请重新安装完整程序包。"
            ) from exc
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        _ENGINE = RapidOCR(params={
            "Global.log_level": "ERROR",
            "Global.text_score": 0.35,
            "Det.box_thresh": 0.35,
        })
        return _ENGINE


def load_image(source: bytes | bytearray | str | Path | BinaryIO | Image.Image):
    if isinstance(source, Image.Image):
        image = source.copy()
    elif isinstance(source, (bytes, bytearray)):
        image = Image.open(io.BytesIO(bytes(source)))
    elif isinstance(source, (str, Path)):
        image = Image.open(Path(source))
    else:
        image = Image.open(source)
    image = ImageOps.exif_transpose(image)
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (28, 28, 28, 255))
        image = Image.alpha_composite(background, rgba).convert("RGB")
    else:
        image = image.convert("RGB")
    return image


def prepare_image(
    image: Image.Image,
) -> tuple[Image.Image, float, int]:
    """Upscale small crops and normalize contrast without losing glyph shape."""
    width, height = image.size
    long_side = max(width, height)
    scale = 1.0
    if long_side < 1600:
        scale = min(2.0, 1600 / max(1, long_side))
    if long_side * scale > 3200:
        scale = 3200 / long_side
    if abs(scale - 1.0) > 0.05:
        image = image.resize(
            (
                max(1, round(width * scale)),
                max(1, round(height * scale)),
            ),
            Image.Resampling.LANCZOS,
        )

    gray = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=1)
    prepared = gray.convert("RGB")
    padding = max(12, round(18 * scale))
    canvas = Image.new(
        "RGB",
        (
            prepared.width + padding * 2,
            prepared.height + padding * 2,
        ),
        "white",
    )
    canvas.paste(prepared, (padding, padding))
    return canvas, scale, padding


def normalize_recognized_text(text: str) -> str:
    value = unicodedata.normalize("NFKC", text or "")
    value = value.replace("‘", "'").replace("’", "'")
    value = WHITESPACE.sub(" ", value)
    return value.strip()


def _box_top_left(box: tuple[tuple[float, float], ...]) -> tuple[float, float]:
    if not box:
        return (0.0, 0.0)
    return (
        min(point[0] for point in box),
        min(point[1] for point in box),
    )


def recognize_image(
    source: bytes | bytearray | str | Path | BinaryIO | Image.Image,
) -> OCRResult:
    image = load_image(source)
    original_width, original_height = image.size
    prepared, scale, padding = prepare_image(image)
    engine = _get_engine()
    output = engine(np.asarray(prepared))
    lines: list[OCRTextLine] = []
    boxes = output.boxes if output.boxes is not None else ()
    texts = output.txts or ()
    scores = output.scores or ()
    for raw_box, raw_text, score in zip(boxes, texts, scores):
        normalized = normalize_recognized_text(str(raw_text))
        if not normalized:
            continue
        mapped_box = tuple(
            (
                round((float(x) - padding) / scale, 2),
                round((float(y) - padding) / scale, 2),
            )
            for x, y in raw_box
        )
        lines.append(OCRTextLine(
            text=normalized,
            raw_text=str(raw_text),
            confidence=float(score),
            box=mapped_box,
        ))
    lines.sort(key=lambda line: (
        round(_box_top_left(line.box)[1] / 8),
        _box_top_left(line.box)[0],
    ))
    return OCRResult(
        lines=tuple(lines),
        width=original_width,
        height=original_height,
        scale=scale,
        elapsed_ms=round(
            float(getattr(output, "elapse", 0.0) or 0.0) * 1000
        ),
    )
