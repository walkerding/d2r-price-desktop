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
    recovered: bool = False
    color_name: str = "unknown"
    color_rgb: tuple[int, int, int] | None = None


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


def _box_bounds(
    box: tuple[tuple[float, float], ...],
) -> tuple[float, float, float, float]:
    xs = [point[0] for point in box]
    ys = [point[1] for point in box]
    return min(xs), min(ys), max(xs), max(ys)


def _line_color(
    image: Image.Image,
    box: tuple[tuple[float, float], ...],
) -> tuple[str, tuple[int, int, int] | None]:
    try:
        import cv2
        import numpy as np
    except ImportError:
        return "unknown", None
    left, top, right, bottom = _box_bounds(box)
    crop = image.crop((
        max(0, int(left)),
        max(0, int(top)),
        min(image.width, int(right) + 1),
        min(image.height, int(bottom) + 1),
    ))
    if crop.width < 2 or crop.height < 2:
        return "unknown", None
    rgb = np.asarray(crop)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    saturation = hsv[:, :, 1].astype(np.float32) / 255
    value = hsv[:, :, 2].astype(np.float32) / 255
    mask = (saturation >= 0.28) & (value >= 0.28)
    if not np.any(mask):
        return "neutral", None
    hue = hsv[:, :, 0][mask].astype(np.int32)
    weights = (saturation[mask] * value[mask]) ** 2
    histogram = np.bincount(hue // 5, weights=weights, minlength=36)
    peak = int(np.argmax(histogram)) * 5 + 2
    representative = tuple(
        int(value) for value in np.median(rgb[mask], axis=0)
    )
    if 90 <= peak <= 140:
        return "blue", representative
    if 35 <= peak <= 89:
        return "green", representative
    if 18 <= peak < 35:
        return "yellow", representative
    if 5 <= peak < 18:
        return "orange", representative
    if peak < 5 or peak > 165:
        return "red", representative
    return "other", representative


def _line_candidates(image: Image.Image) -> list[tuple[int, int, int, int]]:
    """Find likely text bands missed by the full-image detector."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return []
    rgb = np.asarray(image)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    binary = cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        31,
        -10,
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 3))
    merged = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    contours, _hierarchy = cv2.findContours(
        merged,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE,
    )
    candidates = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if (
            30 <= width <= image.width * 0.95
            and 11 <= height <= 60
            and width / max(1, height) >= 1.5
        ):
            candidates.append((x, y, width, height))
    return sorted(candidates, key=lambda item: (item[1], item[0]))


def _overlaps_existing_line(
    candidate: tuple[int, int, int, int],
    lines: list[OCRTextLine],
) -> bool:
    x, y, width, height = candidate
    for line in lines:
        left, top, right, bottom = _box_bounds(line.box)
        overlap_y = max(
            0.0,
            min(y + height, bottom) - max(y, top),
        )
        overlap_x = max(
            0.0,
            min(x + width, right) - max(x, left),
        )
        if (
            overlap_y >= min(height, bottom - top) * 0.45
            and overlap_x >= min(width, right - left) * 0.2
        ):
            return True
    return False


def _recover_missed_lines(
    image: Image.Image,
    engine,
    lines: list[OCRTextLine],
) -> None:
    for x, y, width, height in _line_candidates(image):
        if _overlaps_existing_line((x, y, width, height), lines):
            continue
        # Keep this crop tight. Adding background around a short outlined
        # game-font title makes the recognizer treat it as decoration.
        crop = image.crop((
            x,
            y,
            min(image.width, x + width),
            min(image.height, y + height),
        ))
        enhanced = ImageOps.autocontrast(
            ImageOps.grayscale(crop),
            cutoff=1,
        ).convert("RGB")
        scale = max(1.0, min(4.0, 56 / max(1, enhanced.height)))
        enhanced = enhanced.resize(
            (
                max(1, round(enhanced.width * scale)),
                max(1, round(enhanced.height * scale)),
            ),
            Image.Resampling.LANCZOS,
        )
        output = engine(np.asarray(enhanced), use_det=False)
        recovered_texts = output.txts or ()
        recovered_scores = output.scores or ()
        for raw_text, score in zip(recovered_texts, recovered_scores):
            normalized = normalize_recognized_text(str(raw_text))
            if len(normalized) < 2 or float(score) < 0.58:
                continue
            if any(
                normalized == existing.text
                for existing in lines
            ):
                continue
            recovered_box = (
                (float(x), float(y)),
                (float(x + width), float(y)),
                (float(x + width), float(y + height)),
                (float(x), float(y + height)),
            )
            color_name, color_rgb = _line_color(image, recovered_box)
            lines.append(OCRTextLine(
                text=normalized,
                raw_text=str(raw_text),
                confidence=float(score),
                box=recovered_box,
                recovered=True,
                color_name=color_name,
                color_rgb=color_rgb,
            ))
            break


def recognize_image(
    source: bytes | bytearray | str | Path | BinaryIO | Image.Image,
) -> OCRResult:
    image = load_image(source)
    original_width, original_height = image.size
    prepared, scale, padding = prepare_image(image)
    engine = _get_engine()
    output = engine(np.asarray(prepared), use_det=True)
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
        color_name, color_rgb = _line_color(image, mapped_box)
        lines.append(OCRTextLine(
            text=normalized,
            raw_text=str(raw_text),
            confidence=float(score),
            box=mapped_box,
            color_name=color_name,
            color_rgb=color_rgb,
        ))
    _recover_missed_lines(image, engine, lines)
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
