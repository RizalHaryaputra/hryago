import io
from typing import Literal

import segno


def build_qr_bytes(
    url: str,
    fmt: Literal["svg", "png"] = "svg",
    scale: int = 8,
) -> tuple[bytes, str]:
    qr = segno.make(url, error="m")
    buffer = io.BytesIO()
    clamped_scale = max(2, min(scale, 20))
    if fmt == "png":
        qr.save(buffer, kind="png", scale=clamped_scale, border=2, dark="#181715", light="#FFFFFF")
        return buffer.getvalue(), "image/png"
    qr.save(
        buffer,
        kind="svg",
        scale=clamped_scale,
        border=2,
        dark="#181715",
        light="#FFFFFF",
        xmldecl=False,
        svgclass="qr-code-svg",
    )
    return buffer.getvalue(), "image/svg+xml"
