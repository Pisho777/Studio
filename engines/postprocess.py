#!/usr/bin/env python3
"""
PISHO STUDIO — POST-PROCESSING ENGINE (OpenCV)
Disponibiliza exclusivamente:
- Distorção Fisheye aprovada (cv2.fisheye), preservando o PNG original e gerando derivado `_fisheye.png`
- Redimensionamento opcional (fit, crop, stretch)

Não reintroduz perspectiva 3D, rotação ou sombras artificiais.
Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from PIL import Image


def apply_fisheye(
    image: Image.Image,
    strength: float = 0.10,
    direction: str = "center",
) -> Image.Image:
    """
    Aplica distorção Fisheye aprovada usando cv2.fisheye sobre imagem PIL (RGB/RGBA).
    Retorna nova imagem sem modificar a original.
    """
    if strength <= 0.0:
        return image.copy()

    rgba = image.convert("RGBA")
    arr = np.array(rgba)
    h, w = arr.shape[:2]

    focal = float(max(w, h)) * 0.9
    cx, cy = w * 0.5, h * 0.5
    if direction == "top-left":
        cx, cy = w * 0.35, h * 0.35
    elif direction == "top-right":
        cx, cy = w * 0.65, h * 0.35
    elif direction == "bottom-left":
        cx, cy = w * 0.35, h * 0.65
    elif direction == "bottom-right":
        cx, cy = w * 0.65, h * 0.65

    K = np.array(
        [[focal, 0.0, cx], [0.0, focal, cy], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )
    D = np.array([[strength], [0.0], [0.0], [0.0]], dtype=np.float64)

    map1, map2 = cv2.fisheye.initUndistortRectifyMap(
        K, D, np.eye(3), K, (w, h), cv2.CV_32FC1
    )
    remapped = cv2.remap(
        arr, map1, map2,
        interpolation=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return Image.fromarray(remapped, mode="RGBA")


def save_with_optional_fisheye(
    image: Image.Image,
    output_path: Path,
    fisheye_enabled: bool = False,
    strength: float = 0.10,
    direction: str = "center",
    dpi: int = 300,
) -> Tuple[Path, Optional[Path]]:
    """
    Salva o PNG original e, se fisheye_enabled=True, gera também o arquivo derivado `_fisheye.png`.
    Retorna (original_path, fisheye_path_or_None).
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, dpi=(dpi, dpi))

    if not fisheye_enabled or strength <= 0.0:
        return output_path, None

    fisheye_img = apply_fisheye(image, strength=strength, direction=direction)
    fisheye_path = output_path.with_name(f"{output_path.stem}_fisheye{output_path.suffix}")
    fisheye_img.save(fisheye_path, dpi=(dpi, dpi))
    return output_path, fisheye_path


def resize_image(
    image: Image.Image,
    target_w: int,
    target_h: int,
    mode: str = "fit",
) -> Image.Image:
    """Redimensiona usando OpenCV nos modos aprovados: fit, crop ou stretch."""
    rgba = image.convert("RGBA")
    arr = np.array(rgba)
    orig_h, orig_w = arr.shape[:2]

    if mode == "stretch":
        resized = cv2.resize(arr, (target_w, target_h), interpolation=cv2.INTER_AREA)
        return Image.fromarray(resized, mode="RGBA")

    if mode == "crop":
        scale = max(target_w / orig_w, target_h / orig_h)
        cw = max(1, int(round(orig_w * scale)))
        ch = max(1, int(round(orig_h * scale)))
        scaled = cv2.resize(arr, (cw, ch), interpolation=cv2.INTER_AREA)
        y0 = max(0, (ch - target_h) // 2)
        x0 = max(0, (cw - target_w) // 2)
        cropped = scaled[y0 : y0 + target_h, x0 : x0 + target_w]
        return Image.fromarray(cropped, mode="RGBA")

    # fit
    scale = min(target_w / orig_w, target_h / orig_h)
    fw = max(1, int(round(orig_w * scale)))
    fh = max(1, int(round(orig_h * scale)))
    scaled = cv2.resize(arr, (fw, fh), interpolation=cv2.INTER_AREA)
    canvas = np.full((target_h, target_w, 4), (255, 255, 255, 255), dtype=np.uint8)
    y0 = (target_h - fh) // 2
    x0 = (target_w - fw) // 2
    canvas[y0 : y0 + fh, x0 : x0 + fw] = scaled
    return Image.fromarray(canvas, mode="RGBA")
