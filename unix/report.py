from io import BytesIO
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from system_readings import OS


def render(rows, date, ticket=None, sample=False):
    import reportlab

    fonts = Path(reportlab.__file__).parent / "fonts"
    for name, file in [("regular", "Vera.ttf"), ("bold", "VeraBd.ttf")]:
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(fonts / file)))
    buf = BytesIO()
    c = Canvas(buf, pagesize=(612, 792))
    c.setTitle("Coastal Diagnostics | Support summary")
    c.setAuthor("Duncan Berghorn")
    ink = "#10293A"
    muted = "#486478"
    teal = "#007265"

    def rect(x, y, w, h, color):
        c.setFillColor(HexColor(color))
        c.rect(x, y, w, h, fill=1, stroke=0)

    def text(x, y, s, size=10, color=ink, font="regular"):
        c.setFillColor(HexColor(color))
        c.setFont(font, size)
        c.drawString(x, y, str(s))

    def page(label):
        rect(0, 704, 612, 88, ink)
        rect(0, 700, 612, 4, "#29ceb3")
        text(
            39, 757, "COASTAL   /   DIAGNOSTICS      +      DUNCAN BERGHORN", 10, "#7bf2db", "bold"
        )
        text(38, 722, label, 23, "#ffffff", "bold")
        text(39, 675, "Captured   " + date, 10, muted)
        text(434, 675, "FICTIONAL SAMPLE" if sample else "PRIVATE   /   LOCAL", 9, teal, "bold")
        rect(38, 44, 536, 1, "#c1d7db")
        text(38, 25, "Coastal Diagnostics    /    " + OS + " support     •     v4.1.0", 9, muted)
        text(530, 25, "P.  %02d" % c.getPageNumber(), 9, muted, "bold")

    page("Diagnostic summary")
    for i, status in enumerate(["Review", "Unknown", "OK", "Info"]):
        x = 38 + 135 * i
        rect(x, 605, 130, 52, "#e9f5f4")
        text(x + 12, 622, sum(r["Status"] == status for r in rows), 19, teal, "bold")
        text(x + 45, 624, status, 10, ink, "bold")
    for x, v in zip([42, 204, 300, 375], ["CHECK", "READING", "STATUS", "REVIEW RULE"]):
        text(x, 578, v, 9, muted, "bold")
    for i, r in enumerate(rows):
        y = 552 - i * 28
        if i % 2 == 0:
            rect(38, y - 8, 536, 26, "#f0f5f7")
        text(42, y, r["Check"], 10, ink, "bold")
        text(
            204,
            y,
            r["Value"],
            min(9, 91 * 9 / max(1, pdfmetrics.stringWidth(r["Value"], "regular", 9))),
        )
        text(
            300,
            y,
            r["Status"],
            9,
            {"Review": "#9d4500", "OK": teal}.get(r["Status"], muted),
            "bold",
        )
        rule = r["Rule"].replace(
            "No server address reported across active adapters", "No DNS address on active adapters"
        )
        text(375, y, rule, min(9, 194 * 9 / max(1, pdfmetrics.stringWidth(rule, "regular", 9))))
    text(40, 112, "How to read this report", 11, teal, "bold")
    text(
        40,
        91,
        "Review the flagged checks with the user. An unavailable reading needs manual verification.",
        10,
    )
    text(
        40,
        74,
        "These measurements describe a single moment. Repeat the affected task before closing a ticket.",
        10,
    )
    c.showPage()
    page("Recommended follow-up")
    y = 640

    def paragraph(s, bold=False):
        nonlocal y
        font = "bold" if bold else "regular"
        for row in str(s).splitlines():
            line = ""
            for word in row.split():
                if pdfmetrics.stringWidth(line + word, font, 10) > 525 and line:
                    write(line, font)
                    line = ""
                for char in word:
                    if pdfmetrics.stringWidth(line + char, font, 10) > 525:
                        write(line, font)
                        line = ""
                    line += char
                line += " "
            if line:
                write(line, font)
        y -= 5

    def write(s, font):
        nonlocal y
        if y < 62:
            c.showPage()
            page("Follow-up continued")
            y = 640
        text(40, y, s, 10, teal if font == "bold" else ink, font)
        y -= 15

    from insights import detail_sections, summarize

    title, action = summarize(rows)
    paragraph(title, True)
    paragraph(action)
    issues = [r for r in rows if r["Status"] in ("Review", "Unknown")]
    if not issues:
        paragraph("No flagged readings. Verify the original task with the user.")
    for r in issues:
        if y < 170:
            c.showPage()
            page("Follow-up continued")
            y = 640
        paragraph(r["Check"] + "   /   " + r["Value"], True)
        paragraph(
            r["Action"]
            if r["Status"] == "Review"
            else "Confirm availability or check this reading manually."
        )
        paragraph("Verify  /  " + r["Verify"])
        y -= 12
    if ticket:
        if y < 180:
            c.showPage()
            page("Ticket details")
            y = 640
        paragraph(ticket[0], True)
        for note in ticket[1]:
            paragraph(note)
    if rows[0].get("Details"):
        c.showPage()
        page("Scan details")
        y = 640
        for name, lines, context in detail_sections(rows):
            if y < 130 + len(lines) * 19:
                c.showPage()
                page("Scan details continued")
                y = 640
            paragraph(name, True)
            for k, v in lines:
                paragraph(k + "    /    " + str(v))
            y -= 10
        paragraph(
            "The optional connection test is transient. No destination addresses or packet data are saved."
        )
    c.save()
    return buf.getvalue()
