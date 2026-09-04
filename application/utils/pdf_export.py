"""PDF export utilities for analysis reports."""
from __future__ import annotations

import re
from io import BytesIO


def markdown_to_pdf(markdown_content: str, ticker: str, timestamp: str) -> bytes:
    """Convert markdown content to PDF bytes using ReportLab."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=72,
        leftMargin=72,
        topMargin=72,
        bottomMargin=72,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        fontSize=20,
        textColor=HexColor("#2DD4BF"),
        spaceAfter=12,
        alignment=1,
    )
    heading1_style = ParagraphStyle(
        "CustomHeading1",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=HexColor("#2DD4BF"),
        spaceAfter=12,
        spaceBefore=20,
    )
    heading2_style = ParagraphStyle(
        "CustomHeading2",
        parent=styles["Heading2"],
        fontSize=14,
        textColor=HexColor("#5EEAD4"),
        spaceAfter=10,
        spaceBefore=16,
    )
    heading3_style = ParagraphStyle(
        "CustomHeading3",
        parent=styles["Heading3"],
        fontSize=12,
        textColor=HexColor("#94A3B8"),
        spaceAfter=8,
        spaceBefore=12,
    )
    normal_style = ParagraphStyle(
        "CustomNormal",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )

    story = [
        Paragraph(f"<b>Analysis Report: {ticker}</b>", title_style),
        Spacer(1, 6),
        Paragraph(f"<i>Generated: {timestamp}</i>", normal_style),
        Spacer(1, 12),
    ]

    def markdown_to_paragraph(text: str, style):
        if not text.strip():
            return None
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
        text = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<i>\1</i>", text)
        text = re.sub(r"`([^`]+?)`", r'<font face="Courier">\1</font>', text)
        return Paragraph(text, style)

    for line in markdown_content.split("\n"):
        line = line.rstrip()
        if not line.strip():
            story.append(Spacer(1, 6))
            continue
        if line.startswith("# "):
            para = markdown_to_paragraph(line[2:].strip(), heading1_style)
        elif line.startswith("## "):
            para = markdown_to_paragraph(line[3:].strip(), heading2_style)
        elif line.startswith("### "):
            para = markdown_to_paragraph(line[4:].strip(), heading3_style)
        elif line.startswith("#### "):
            para = markdown_to_paragraph(f"<b>{line[5:].strip()}</b>", normal_style)
        elif line.strip() in ("---", "***"):
            story.append(Spacer(1, 12))
            continue
        elif line.startswith(("- ", "* ", "+ ")):
            para = markdown_to_paragraph(f"• {line[2:].strip()}", normal_style)
        elif re.match(r"^\d+\.\s+", line):
            para = markdown_to_paragraph(re.sub(r"^\d+\.\s+", "", line), normal_style)
        else:
            para = markdown_to_paragraph(line, normal_style)
        if para:
            story.append(para)

    doc.build(story)
    buffer.seek(0)
    pdf_data = buffer.getvalue()
    buffer.close()
    if not pdf_data.startswith(b"%PDF"):
        raise RuntimeError("Generated file is not a valid PDF")
    return pdf_data
