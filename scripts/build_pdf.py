"""Build the shareable briefing PDF from the decision memo and evaluation pages."""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "outputs" / "screenshots"
OUT = ROOT / "memo" / "ireland-electricity-demand-briefing.pdf"

PAGE = landscape(A4)
WIDTH, HEIGHT = PAGE
MARGIN = 16 * mm

INK = (0.12, 0.16, 0.18)
MUTED = (0.35, 0.40, 0.42)
TEAL = (0.16, 0.38, 0.36)
RULE = (0.78, 0.80, 0.80)
CARD = (0.95, 0.96, 0.96)

PAGES = [
    ("overview-page.png", "Overview", "Test error, and the four methods on validation and on the later test period."),
    ("day-page.png", "Hardest test day", "23 October 2026. The forecast uses only information available before that local day."),
    ("error-page.png", "Where the error sits", "Afternoon hours miss by more. Cold previous days were not the worst band."),
    ("drivers-page.png", "Inputs and hard days", "Permutation importance on validation, and the test dates with the largest misses."),
    ("limits-page.png", "Limits", "National system demand, yesterday's weather, and the need for a peak margin."),
]


def register_fonts() -> tuple[str, str]:
    regular = Path(r"C:\Windows\Fonts\calibri.ttf")
    bold = Path(r"C:\Windows\Fonts\calibrib.ttf")
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("Body", str(regular)))
        pdfmetrics.registerFont(TTFont("Body-Bold", str(bold)))
        return "Body", "Body-Bold"
    return "Times-Roman", "Times-Bold"


FONT, FONT_BOLD = register_fonts()


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if pdfmetrics.stringWidth(trial, font, size) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_footer(c: canvas.Canvas, page: int, total: int) -> None:
    c.setFillColorRGB(*MUTED)
    c.setFont(FONT, 8)
    c.drawString(MARGIN, 8 * mm, "Ireland Electricity Demand Forecast  |  Anissa Tri Lahitani")
    c.drawRightString(WIDTH - MARGIN, 8 * mm, f"{page} / {total}")


def draw_heading(c: canvas.Canvas, title: str, subtitle: str) -> float:
    c.setFillColorRGB(*TEAL)
    c.rect(0, HEIGHT - 8 * mm, WIDTH, 8 * mm, fill=1, stroke=0)
    c.setFillColorRGB(*INK)
    c.setFont(FONT_BOLD, 18)
    c.drawString(MARGIN, HEIGHT - 22 * mm, title)
    c.setFillColorRGB(*MUTED)
    c.setFont(FONT, 10)
    c.drawString(MARGIN, HEIGHT - 28 * mm, subtitle)
    c.setStrokeColorRGB(*RULE)
    c.setLineWidth(0.4)
    c.line(MARGIN, HEIGHT - 31 * mm, WIDTH - MARGIN, HEIGHT - 31 * mm)
    return HEIGHT - 38 * mm


def draw_paragraph(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    size: float = 10,
    leading: float = 13.5,
) -> float:
    c.setFillColorRGB(*INK)
    c.setFont(FONT, size)
    for line in wrap(text, FONT, size, width):
        c.drawString(x, y, line)
        y -= leading
    return y


def cover(c: canvas.Canvas, page: int, total: int) -> None:
    c.setFillColorRGB(*TEAL)
    c.rect(0, 0, 18 * mm, HEIGHT, fill=1, stroke=0)
    c.setFillColorRGB(*INK)
    c.setFont(FONT, 11)
    c.drawString(MARGIN + 8 * mm, HEIGHT - 28 * mm, "Data science briefing  |  January 2027")
    c.setFont(FONT_BOLD, 26)
    y = HEIGHT - 48 * mm
    for line in ["Ireland Electricity", "Demand Forecast"]:
        c.drawString(MARGIN + 8 * mm, y, line)
        y -= 12 * mm
    c.setFillColorRGB(*MUTED)
    c.setFont(FONT, 12)
    c.drawString(MARGIN + 8 * mm, y - 2 * mm, "Day-ahead hourly demand, September to November 2026 test")
    c.setFillColorRGB(*INK)
    c.setFont(FONT, 11)
    c.drawString(MARGIN + 8 * mm, 42 * mm, "Anissa Tri Lahitani")
    c.setFillColorRGB(*MUTED)
    c.setFont(FONT, 10)
    c.drawString(MARGIN + 8 * mm, 36 * mm, "MSc Data & Computational Science, University College Dublin")
    c.drawString(MARGIN + 8 * mm, 30 * mm, "Evaluation page, forecast card and a decision memo")

    cards = [
        ("106.01 MW", "Test MAE"),
        ("2.46%", "Test MAPE"),
        ("23.5%", "Better than last week"),
        ("130.81 MW", "Evening peak MAE"),
        ("64.8%", "Hours forecast too low"),
        ("271 MW", "Hardest day, 23 Oct 2026"),
    ]
    card_w = 42 * mm
    card_h = 28 * mm
    gap = 4 * mm
    start_x = WIDTH - MARGIN - (3 * card_w + 2 * gap)
    start_y = HEIGHT - 78 * mm
    for i, (value, label) in enumerate(cards):
        col = i % 3
        row = i // 3
        x = start_x + col * (card_w + gap)
        y = start_y - row * (card_h + gap)
        c.setFillColorRGB(*CARD)
        c.roundRect(x, y - card_h, card_w, card_h, 3, fill=1, stroke=0)
        c.setFillColorRGB(*TEAL)
        c.setFont(FONT_BOLD, 14)
        c.drawString(x + 4 * mm, y - 12 * mm, value)
        c.setFillColorRGB(*MUTED)
        c.setFont(FONT, 8)
        c.drawString(x + 4 * mm, y - 19 * mm, label)
    c.setFillColorRGB(*MUTED)
    c.setFont(FONT, 8)
    c.drawString(MARGIN + 8 * mm, 8 * mm, "Ireland Electricity Demand Forecast  |  Anissa Tri Lahitani")
    c.drawRightString(WIDTH - MARGIN, 8 * mm, f"{page} / {total}")
    c.showPage()


def findings(c: canvas.Canvas, page: int, total: int) -> None:
    y = draw_heading(
        c,
        "What the autumn test shows",
        "The method was chosen on July and August 2026. September to November was not used for that choice.",
    )
    width = WIDTH - 2 * MARGIN
    paragraphs = [
        "The question is how accurately tomorrow's hourly electricity demand in Ireland can be forecast, and when a planning team should review that forecast. The target is Republic of Ireland system demand from EirGrid, not the load of one campus.",
        "Four methods were compared: same hour yesterday, same hour last week, the average of those two, and histogram gradient boosting. Each hour of the next local day may use only earlier demand and yesterday's Dublin Airport weather. Tomorrow's actual temperature is not used.",
        "On the later test period, gradient boosting had MAE 106.01 MW and MAPE 2.46%. Same hour last week missed by 138.63 MW and 3.19%. The model reduced average error by 23.5% against last week. Test bias was -39.03 MW, so the forecast sat low more often than it sat high.",
        "The average error hides the hours that matter for capacity. From 13:00 to 17:00 the misses were largest. At 14:00 the average miss was 180.8 MW. During 17:00 to 19:00 the evening-peak MAE was 130.81 MW, the forecast was 58.6 MW low on average, and it sat below actual demand in 71.1% of those hours.",
        "Tuesday and Friday were the hardest weekdays, with MAE of 133.77 MW and 131.77 MW. Cold weather was not the main failure. Hours after a previous day at 4 C or colder missed by 101.12 MW, close to the overall test error. The hardest test day was 23 October 2026, with MAE 271.27 MW.",
        "In 2025, CSO metered data-centre electricity was 7,662 GWh, 23.2% of metered consumption. That is why national demand matters to large employers in Ireland. This model still forecasts the whole system.",
    ]
    for text in paragraphs:
        y = draw_paragraph(c, text, MARGIN, y, width)
        y -= 4 * mm
    draw_footer(c, page, total)
    c.showPage()


def memo(c: canvas.Canvas, page: int, total: int) -> None:
    y = draw_heading(
        c,
        "Decision memo",
        "To an energy planning reviewer. From Anissa Tri Lahitani.",
    )
    width = WIDTH - 2 * MARGIN
    c.setFillColorRGB(*TEAL)
    c.setFont(FONT_BOLD, 11)
    c.drawString(MARGIN, y, "Question")
    y -= 6 * mm
    y = draw_paragraph(
        c,
        "How accurately can tomorrow's hourly electricity demand in Ireland be forecast, and when should a planning team review that forecast?",
        MARGIN,
        y,
        width,
    )
    y -= 5 * mm
    c.setFillColorRGB(*TEAL)
    c.setFont(FONT_BOLD, 11)
    c.drawString(MARGIN, y, "Decision")
    y -= 6 * mm
    points = [
        "Use the gradient boosting forecast for tomorrow's hourly demand shape. Do not use the raw forecast as a capacity ceiling.",
        "On the test period the model sat below actual demand in 64.8% of hours. A planning margin is still required.",
        "Review Tuesday and Friday forecasts, and keep a margin above the forecast when the decision is about the afternoon and evening peak.",
        "Treat a lower error than last week as a planning gain. It does not remove the need to review the hardest days.",
    ]
    for point in points:
        y = draw_paragraph(c, f"-  {point}", MARGIN, y, width)
        y -= 2.5 * mm
    y -= 3 * mm
    c.setFillColorRGB(*TEAL)
    c.setFont(FONT_BOLD, 11)
    c.drawString(MARGIN, y, "Limits")
    y -= 6 * mm
    limits = [
        "The series is national system demand. It does not separate data centres, households, or industry.",
        "The forecast uses yesterday's observed Dublin Airport weather. A live desk would use a weather forecast for tomorrow.",
        "EirGrid wind and solar generation were not included, because those dashboard feeds were unavailable during download.",
        "December 2026 is left out because the Dublin Airport hourly file ends on 1 December 2026.",
        "This is a portfolio exercise. It is not an operational forecast for EirGrid or for a data-centre campus.",
    ]
    for item in limits:
        y = draw_paragraph(c, f"-  {item}", MARGIN, y, width)
        y -= 2.5 * mm
    y -= 3 * mm
    c.setFillColorRGB(*TEAL)
    c.setFont(FONT_BOLD, 11)
    c.drawString(MARGIN, y, "Source")
    y -= 6 * mm
    y = draw_paragraph(
        c,
        "EirGrid Smart Grid Dashboard, Republic of Ireland system demand. Met Eireann hourly observations, Dublin Airport. CSO MEC02 for annual data-centre context. Supported by EirGrid Group Data.",
        MARGIN,
        y,
        width,
    )
    draw_footer(c, page, total)
    c.showPage()


def report_page(c: canvas.Canvas, image_name: str, title: str, caption: str, page: int, total: int) -> None:
    path = SHOTS / image_name
    if not path.exists():
        raise FileNotFoundError(path)
    y = draw_heading(c, title, caption)
    image = ImageReader(str(path))
    iw, ih = image.getSize()
    max_w = WIDTH - 2 * MARGIN
    max_h = y - 16 * mm
    scale = min(max_w / iw, max_h / ih)
    draw_w = iw * scale
    draw_h = ih * scale
    x = (WIDTH - draw_w) / 2
    c.drawImage(image, x, 14 * mm, width=draw_w, height=draw_h, preserveAspectRatio=True, mask="auto")
    draw_footer(c, page, total)
    c.showPage()


def main() -> None:
    missing = [name for name, _, _ in PAGES if not (SHOTS / name).exists()]
    if missing:
        raise SystemExit(f"Missing report page images: {', '.join(missing)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    total = 3 + len(PAGES)
    c = canvas.Canvas(str(OUT), pagesize=PAGE)
    c.setTitle("Ireland Electricity Demand Forecast")
    c.setAuthor("Anissa Tri Lahitani")
    c.setSubject("Briefing on the day-ahead Ireland electricity demand forecast")
    cover(c, 1, total)
    findings(c, 2, total)
    memo(c, 3, total)
    for index, (name, title, caption) in enumerate(PAGES, start=4):
        report_page(c, name, title, caption, index, total)
    c.save()
    print(OUT)


if __name__ == "__main__":
    main()
