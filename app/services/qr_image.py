"""Sinh ảnh QR dạng SVG ở máy chủ (không phụ thuộc thư viện JS/CDN)."""
import re

import qrcode
from qrcode.constants import ERROR_CORRECT_M
from qrcode.image.svg import SvgPathImage

_SIZE_ATTRS = re.compile(r'\s(width|height)="[^"]*"')


def make_qr_svg(data: str) -> str:
    img = qrcode.make(
        data, image_factory=SvgPathImage, error_correction=ERROR_CORRECT_M, box_size=10, border=2
    )
    svg = img.to_string(encoding="unicode")
    # Bỏ kích thước cố định (mm) để SVG co giãn theo khung chứa.
    return _SIZE_ATTRS.sub("", svg, count=2).replace("<svg", '<svg width="100%" role="img"', 1)
