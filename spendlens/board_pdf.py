"""Write board_summary.pdf: one A4 page. The headline number, the four findings and the
keep, fix or stop calls. If the content would run past one page the text is set smaller
until it fits."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from spendlens.dashboard import DEMO_MARK, SERIES_TEXT, findings, headlines, mon, nzd, usd
from spendlens.results import Results

INK = colors.HexColor("#191919")
SECOND = colors.HexColor("#666666")
GRID = colors.HexColor("#e7e7e7")
BANNER = colors.HexColor("#fff4d6")
BANNER_INK = colors.HexColor("#5c4300")
CALL_COLOUR = {"STOP": colors.HexColor("#dc3c3d"), "FIX": colors.HexColor("#c98a00"), "KEEP": colors.HexColor("#0a7d1c")}


def _story(r: Results, scale: float, pseudonymised: bool):
    s = r.settings
    fx = r.fx
    base = 9.5 * scale

    def style(name, size, bold=False, colour=INK, space=3, leading=1.3):
        return ParagraphStyle(name, fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size,
                              leading=size * leading, textColor=colour, spaceAfter=space * scale)

    h1 = style("h1", 17 * scale, bold=True, space=2)
    sub = style("sub", base * 0.92, colour=SECOND, space=8)
    scope_line = style("scope", base * 0.92, colour=SECOND, space=1)
    label = style("label", base, colour=SECOND, space=0)
    hero = style("hero", 24 * scale, bold=True, space=2, leading=1.15)
    note = style("note", base * 0.92, colour=SECOND, space=0)
    body = style("body", base, space=4)
    h2 = style("h2", 12 * scale, bold=True, space=4)
    cell = style("cell", base * 0.95, space=0)

    hl = headlines(r)
    sc = r.scope
    width = A4[0] - 36 * mm - 12   # the frame keeps 6pt padding each side
    period = f"{r.rows['date'].min():%-d %B %Y} to {r.rows['date'].max():%-d %B %Y}"
    short_period = f"{r.rows['date'].min():%B} to {r.rows['date'].max():%B %Y}"
    f = findings(r)
    story = [
        Paragraph(f"AI spend review: {escape(s.company)}", h1),
        Paragraph(escape(f"{sc.company}{', ' + sc.description if sc.description else ''}, {sc.headcount:,} staff. "
                         f"{short_period}. {len(sc.tools)} tools in scope, covering {sc.covered_share:.0%} of staff."),
                  scope_line),
        Paragraph(escape(f"Not covered: {sc.not_covered_text}. The totals do not include these."), sub),
    ]
    heads = Table([[[Paragraph(escape(hl[f"{k}_label"]), label), Paragraph(escape(hl[f"{k}_value"]), hero),
                     Paragraph(escape(hl[f"{k}_note"]), note)] for k in ("seat", "usage")]],
                  colWidths=[width / 2, width / 2])
    heads.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 10)]))
    story += [
        heads,
        Spacer(1, 4 * scale),
        Paragraph(escape(f"{hl['basis']} Total AI spend over the period: {nzd(r.total_usd, fx)} ({usd(r.total_usd)})."), note),
        Spacer(1, 8 * scale),
        Paragraph("What the data shows", h2),
    ]
    for i, key in enumerate(("idle", "concentration", "overlap", "spike"), start=1):
        if key in f:
            story.append(Paragraph(f"<b>{i}.</b> {escape(f[key])}", body))
    story += [Spacer(1, 6 * scale), Paragraph("Keep, fix or stop", h2)]

    data = [[Paragraph("<b>Call</b>", cell), Paragraph("<b>Tool</b>", cell), Paragraph("<b>A month</b>", cell),
             Paragraph("<b>Why</b>", cell)]]
    for v in r.verdicts:
        colour = CALL_COLOUR[v.call].hexval()[2:]
        data.append([Paragraph(f'<font color="#{colour}"><b>{v.call}</b></font>', cell), Paragraph(escape(v.tool), cell),
                     Paragraph(nzd(v.monthly_cost_usd, fx), cell), Paragraph(escape(v.reason), cell)])
    t = Table(data, colWidths=[16 * mm, 38 * mm, 22 * mm, width - 76 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * scale), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * scale),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(t)

    story += [Spacer(1, 8 * scale), Paragraph("Next steps", h2)]
    steps = [[Paragraph(f"<b>{h}</b>", cell) for h in ("Call", "Tool", "Next step", "Owner role", "Target date")]]
    for v in r.verdicts:
        colour = CALL_COLOUR[v.call].hexval()[2:]
        steps.append([Paragraph(f'<font color="#{colour}"><b>{v.call}</b></font>', cell), Paragraph(escape(v.tool), cell),
                      Paragraph(escape(v.next_step), cell), Paragraph(escape(v.owner_role), cell), ""])
    st = Table(steps, colWidths=[16 * mm, 38 * mm, width - 130 * mm, 52 * mm, 24 * mm], repeatRows=1)
    st.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, GRID),
        ("BOX", (4, 1), (4, -1), 0.5, GRID), ("INNERGRID", (4, 1), (4, -1), 0.5, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * scale), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * scale),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(st)
    return story


def _decorate(r: Results):
    s = r.settings

    def draw(canvas, doc):
        w, h = A4
        canvas.saveState()
        if s.is_demo:
            canvas.setFillColor(BANNER)
            canvas.rect(0, h - 11 * mm, w, 11 * mm, stroke=0, fill=1)
            canvas.setFillColor(BANNER_INK)
            canvas.setFont("Helvetica-Bold", 10)
            canvas.drawCentredString(w / 2, h - 7 * mm, DEMO_MARK)
        canvas.setFillColor(SECOND)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(18 * mm, 12 * mm, s.rate_label)
        canvas.drawString(18 * mm, 8.5 * mm, "Worked out on this computer from export files. Nothing was sent anywhere. "
                                             "Teams only: named actions are in licence_actions.csv. Detail: dashboard.html.")
        if s.is_demo:
            canvas.setFont("Helvetica-Bold", 7.5)
            canvas.drawString(18 * mm, 15.5 * mm, DEMO_MARK + ".")
            canvas.setFont("Helvetica", 7.5)
            canvas.drawString(18 * mm, 5 * mm, SERIES_TEXT)
        canvas.restoreState()
    return draw


def render(r: Results, out_path: Path, pseudonymised: bool) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    draw = _decorate(r)
    scale = 1.0
    while True:
        doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                                topMargin=18 * mm, bottomMargin=18 * mm,
                                title=f"AI spend board summary: {r.settings.company}",
                                author="AI spend lens", subject=DEMO_MARK if r.settings.is_demo else "")
        pages = []
        doc.afterPage = lambda: pages.append(1)  # count pages as they are laid out
        doc.build(_story(r, scale, pseudonymised), onFirstPage=draw, onLaterPages=draw)
        if len(pages) <= 1 or scale < 0.6:
            return out_path
        scale -= 0.05
