from __future__ import annotations

import io
import logging
import threading

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .questions import split_questions

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 30_000_000
MAX_PDF_PAGES = 20
_engine = None
_line_engine = None
_engine_lock = threading.Lock()


class OcrError(Exception):
    pass


def _get_engine():
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                try:
                    from rapidocr_onnxruntime import RapidOCR
                except ImportError as exc:
                    raise OcrError("OCR 依赖未安装，请先执行 pip install -r requirements.txt") from exc
                _engine = RapidOCR()
    return _engine


def _get_line_engine():
    global _line_engine
    if _line_engine is None:
        with _engine_lock:
            if _line_engine is None:
                try:
                    from rapidocr_onnxruntime import RapidOCR
                except ImportError as exc:
                    raise OcrError("OCR 依赖未安装，请先执行 pip install -r requirements.txt") from exc
                _line_engine = RapidOCR(
                    use_text_det=False,
                    use_angle_cls=False,
                    text_score=0.45,
                )
    return _line_engine


def recognize_elements(image_bytes: bytes) -> list[dict]:
    if not image_bytes:
        raise OcrError("请选择需要识别的图片")
    try:
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        with Image.open(io.BytesIO(image_bytes)) as source:
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise OcrError("无法读取图片，请使用清晰的 PNG、JPEG 或 WebP 图片") from exc
    try:
        result, _ = _get_engine()(np.asarray(image))
    except OcrError:
        raise
    except Exception as exc:
        logging.exception("OCR failed")
        raise OcrError("识别失败，请换用更清晰、方向正确的图片") from exc
    elements = []
    for box, text, confidence in result or []:
        if not str(text).strip():
            continue
        elements.append({
            "text": str(text).strip(),
            "x": min(point[0] for point in box),
            "y": min(point[1] for point in box),
            "x2": max(point[0] for point in box),
            "y2": max(point[1] for point in box),
            "confidence": float(confidence),
        })
    return elements


def recognize_light_text_lines(image: np.ndarray) -> list[str]:
    if image.size == 0:
        return []
    light_text = np.all(image > 175, axis=2)
    active_rows = np.where(light_text.sum(axis=1) >= 2)[0]
    bands = []
    for y in active_rows:
        if not bands or y > bands[-1][-1] + 3:
            bands.append([int(y)])
        else:
            bands[-1].append(int(y))
    lines = []
    engine = _get_line_engine()
    for band in bands:
        y1 = max(0, band[0] - 4)
        y2 = min(image.shape[0], band[-1] + 5)
        xs = np.where(light_text[y1:y2].any(axis=0))[0]
        if not len(xs):
            continue
        x1 = max(0, int(xs[0]) - 4)
        x2 = min(image.shape[1], int(xs[-1]) + 5)
        if y2 - y1 < 8 or x2 - x1 < 3:
            continue
        result, _ = engine(image[y1:y2, x1:x2])
        if result and str(result[0][1]).strip():
            lines.append(str(result[0][1]).strip())
    return lines


def recognize_text(image_bytes: bytes) -> str:
    return "\n".join(element["text"] for element in recognize_elements(image_bytes))


def _read_pdf(file_bytes: bytes) -> tuple[list[str], list[str]]:
    try:
        import pymupdf
    except ImportError as exc:
        raise OcrError("PDF 依赖未安装，请先执行 pip install -r requirements.txt") from exc
    try:
        document = pymupdf.open(stream=file_bytes, filetype="pdf")
    except (ValueError, RuntimeError) as exc:
        raise OcrError("无法读取 PDF，文件可能损坏或格式无效") from exc
    pages: list[str] = []
    warnings: list[str] = []
    with document:
        if document.needs_pass:
            raise OcrError("暂不支持需要密码的 PDF")
        if len(document) > MAX_PDF_PAGES:
            warnings.append(f"PDF 共 {len(document)} 页，本次仅处理前 {MAX_PDF_PAGES} 页。")
        for index in range(min(len(document), MAX_PDF_PAGES)):
            page = document[index]
            text = page.get_text("text").strip()
            if len(text) < 10:
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
                text = recognize_text(pixmap.tobytes("png"))
            if not text:
                warnings.append(f"第 {index + 1} 页未识别到文字。")
            pages.append(text)
    return pages, warnings


def recognize_document(file_bytes: bytes, media_type: str) -> dict:
    if not file_bytes:
        raise OcrError("请选择需要识别的文件")
    if len(file_bytes) > MAX_FILE_BYTES:
        raise OcrError("文件不能超过 20 MB")
    warnings: list[str] = []
    if media_type in {"image/png", "image/jpeg", "image/webp"}:
        pages = [recognize_text(file_bytes)]
    elif media_type == "application/pdf":
        pages, warnings = _read_pdf(file_bytes)
    else:
        raise OcrError("仅支持 PNG、JPEG、WebP 图片和 PDF 文件")
    if not any(page.strip() for page in pages):
        raise OcrError("未识别到文字，请换用更清晰的文件或手动输入")
    questions, split_warnings = split_questions(pages)
    return {
        "text": "\n".join(pages).strip(),
        "questions": questions,
        "warnings": warnings + split_warnings,
    }
