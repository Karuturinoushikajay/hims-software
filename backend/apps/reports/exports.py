"""CSV and PDF export helpers for report results."""

from __future__ import annotations

from io import BytesIO, StringIO

from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas


def to_csv(result: dict) -> str:
    buf = StringIO()
    columns = result.get("columns") or []
    buf.write(",".join(_csv_cell(c) for c in columns) + "\n")
    for row in result.get("rows") or []:
        buf.write(",".join(_csv_cell(cell) for cell in row) + "\n")
    return buf.getvalue()


def _csv_cell(value) -> str:
    text = "" if value is None else str(value)
    if any(ch in text for ch in [",", '"', "\n"]):
        return '"' + text.replace('"', '""') + '"'
    return text


def to_pdf(result: dict, *, title: str) -> bytes:
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=landscape(A4))
    width, height = landscape(A4)
    y = height - 40
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y, title)
    y -= 18
    c.setFont("Helvetica", 8)
    meta = result.get("meta") or {}
    if meta:
        c.drawString(40, y, " | ".join(f"{k}={v}" for k, v in list(meta.items())[:6]))
        y -= 16
    columns = result.get("columns") or []
    c.setFont("Helvetica-Bold", 8)
    c.drawString(40, y, " | ".join(str(col) for col in columns))
    y -= 14
    c.setFont("Helvetica", 7)
    for row in result.get("rows") or []:
        if y < 40:
            c.showPage()
            y = height - 40
            c.setFont("Helvetica", 7)
        c.drawString(40, y, " | ".join(str(cell) for cell in row)[:180])
        y -= 11
    c.showPage()
    c.save()
    return buffer.getvalue()
