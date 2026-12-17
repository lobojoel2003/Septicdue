"""Mail-merge reminder letters and their printable PDF."""

import io
from datetime import date
from xml.sax.saxutils import escape

from django.db import transaction
from django.template import Context, Engine, TemplateDoesNotExist, TemplateSyntaxError
from django.utils import timezone
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from septicdue.compliance.models import Letter, LetterBatch, LetterTemplate, Stage
from septicdue.compliance.queue import QueueItem
from septicdue.core.models import Jurisdiction
from septicdue.core.utils import join_words, today
from septicdue.registry.tokens import status_url

# A sandboxed engine: built-in tags and filters only, no template loaders.
_ENGINE = Engine(autoescape=False, libraries={}, loaders=[])

INK = colors.HexColor("#14201b")
MUTED = colors.HexColor("#5b6660")
ACCENT = colors.HexColor("#2f6b4f")
RULE = colors.HexColor("#d9ddd5")


def format_date(value: date) -> str:
    return f"{value:%B} {value.day}, {value.year}"


def letter_context(item: QueueItem, on: date | None = None) -> dict:
    on = on or today()
    system = item.system
    prop = system.property
    owner = prop.owner
    items = []
    for req in sorted(item.requirements, key=lambda r: r.next_due_on):
        days = (req.next_due_on - on).days
        items.append(
            {
                "label": req.get_kind_display(),
                "phrase": req.phrase,
                "due_on": req.next_due_on,
                "due_on_text": format_date(req.next_due_on),
                "days_overdue": max(0, -days),
            }
        )
    first_due = items[0]["due_on"] if items else on
    return {
        "owner_name": owner.name if owner else "Property Owner",
        "property_address": prop.full_address,
        "parcel_id": prop.parcel_id,
        "permit_number": system.permit_number,
        "system_type": system.system_type.name,
        "items": items,
        "services": join_words([i["phrase"] for i in items]),
        "first_due": format_date(first_due),
        "days_overdue": max((i["days_overdue"] for i in items), default=0),
        "status_url": status_url(system.pk),
        "jurisdiction": Jurisdiction.load(),
        "letter_date": format_date(on),
    }


def validate_template_body(body: str) -> None:
    """Raise ``TemplateSyntaxError`` if a letter body will not render."""
    _ENGINE.from_string(body)


def render_text(source: str, context: dict) -> str:
    try:
        return _ENGINE.from_string(source).render(Context(context)).strip()
    except (TemplateSyntaxError, TemplateDoesNotExist) as exc:
        raise ValueError(f"Letter template error: {exc}") from exc


@transaction.atomic
def create_batch(items: list[QueueItem], user=None, on: date | None = None) -> LetterBatch | None:
    """Write one letter per queue item that has a template and a mailing address."""
    on = on or today()
    templates = {stage: LetterTemplate.for_stage(stage) for stage in Stage.values}
    batch = None
    for item in items:
        template = templates.get(item.stage)
        if template is None or not item.can_mail:
            continue
        if batch is None:
            batch = LetterBatch.objects.create(created_by=user)
        context = letter_context(item, on)
        owner = item.owner
        Letter.objects.create(
            batch=batch,
            system=item.system,
            template=template,
            stage=item.stage,
            heading=render_text(template.heading, context),
            body=render_text(template.body, context),
            recipient_name=owner.name,
            recipient_address="\n".join(owner.mailing_lines),
            items=[
                {
                    "label": i["label"],
                    "due_on": i["due_on"].isoformat(),
                    "days_overdue": i["days_overdue"],
                }
                for i in context["items"]
            ],
            status_url=context["status_url"],
        )
    return batch


# --- PDF --------------------------------------------------------------------

STYLES = {
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, textColor=INK),
    "heading": ParagraphStyle(
        "heading",
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=INK,
        spaceAfter=10,
    ),
    "small": ParagraphStyle(
        "small", fontName="Helvetica", fontSize=8.5, leading=11, textColor=MUTED
    ),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9.5, leading=12, textColor=INK),
    "cell_head": ParagraphStyle(
        "cell_head", fontName="Helvetica-Bold", fontSize=8.5, leading=11, textColor=MUTED
    ),
    "cell_alert": ParagraphStyle(
        "cell_alert",
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12,
        textColor=colors.HexColor("#b42318"),
    ),
    "right": ParagraphStyle(
        "right", fontName="Helvetica", fontSize=9, leading=12, textColor=MUTED, alignment=TA_RIGHT
    ),
}

PAGE_W, PAGE_H = LETTER
MARGIN = 0.85 * inch
# Recipient block sits where a #10 window envelope shows it.
ADDRESS_X = 0.9 * inch
ADDRESS_TOP = PAGE_H - 2.05 * inch
FIRST_PAGE_BODY_TOP = PAGE_H - 3.45 * inch


class _BeginLetter(Flowable):
    """Zero-size marker telling page callbacks which letter is being drawn."""

    def __init__(self, letter: Letter):
        super().__init__()
        self.letter = letter

    def wrap(self, *args):
        return (0, 0)

    def draw(self):
        doc = self.canv._doctemplate
        doc.current_letter = self.letter
        doc.letter_page = 1


def _draw_letterhead(canvas, jurisdiction: Jurisdiction, letter: Letter) -> None:
    canvas.saveState()
    canvas.setFillColor(ACCENT)
    canvas.rect(0, PAGE_H - 0.22 * inch, PAGE_W, 0.22 * inch, stroke=0, fill=1)
    y = PAGE_H - 0.75 * inch
    canvas.setFillColor(INK)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(MARGIN, y, jurisdiction.full_name)
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(MUTED)
    lines = [jurisdiction.program_name, *jurisdiction.address_lines]
    contact = " · ".join(p for p in (jurisdiction.phone, jurisdiction.email) if p)
    if contact:
        lines.append(contact)
    for i, line in enumerate(lines):
        canvas.drawString(MARGIN, y - 13 - i * 11, line)
    canvas.setFont("Helvetica", 9)
    canvas.drawRightString(PAGE_W - MARGIN, y, format_date(timezone.localdate(letter.created_at)))
    canvas.drawRightString(PAGE_W - MARGIN, y - 13, f"Permit {letter.system.permit_number}")
    canvas.drawRightString(PAGE_W - MARGIN, y - 24, f"Parcel {letter.system.property.parcel_id}")

    canvas.setFillColor(INK)
    canvas.setFont("Helvetica", 10.5)
    address = [letter.recipient_name, *letter.recipient_address.splitlines()]
    for i, line in enumerate(address):
        canvas.drawString(ADDRESS_X, ADDRESS_TOP - i * 13, line)
    canvas.restoreState()


def _draw_continuation(canvas, letter: Letter, page: int) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, PAGE_H - 0.6 * inch, f"{letter.recipient_name} · {letter.heading}")
    canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 0.6 * inch, f"Page {page}")
    canvas.restoreState()


def _draw_footer(canvas, jurisdiction: Jurisdiction) -> None:
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.line(MARGIN, 0.7 * inch, PAGE_W - MARGIN, 0.7 * inch)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(
        MARGIN, 0.52 * inch, f"{jurisdiction.full_name} · {jurisdiction.program_name}"
    )
    canvas.restoreState()


def _qr(url: str, size: float = 0.95 * inch) -> Drawing:
    widget = QrCodeWidget(url, barLevel="M")
    x1, y1, x2, y2 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x2 - x1), 0, 0, size / (y2 - y1), 0, 0])
    drawing.add(widget)
    return drawing


def _paragraphs(text: str) -> list[Paragraph]:
    blocks = [b.strip() for b in text.replace("\r\n", "\n").split("\n\n")]
    return [Paragraph(escape(b).replace("\n", "<br/>"), STYLES["body"]) for b in blocks if b]


def _items_table(letter: Letter) -> Table | None:
    if not letter.items:
        return None
    rows = [
        [
            Paragraph("WHAT'S DUE", STYLES["cell_head"]),
            Paragraph("DUE DATE", STYLES["cell_head"]),
            Paragraph("STATUS", STYLES["cell_head"]),
        ]
    ]
    for item in letter.items:
        due = date.fromisoformat(item["due_on"])
        overdue = item["days_overdue"]
        status = (
            Paragraph(f"{overdue} days overdue", STYLES["cell_alert"])
            if overdue
            else Paragraph("Due soon", STYLES["cell"])
        )
        rows.append(
            [
                Paragraph(escape(item["label"]), STYLES["cell"]),
                Paragraph(format_date(due), STYLES["cell"]),
                status,
            ]
        )
    table = Table(rows, colWidths=[2.6 * inch, 1.9 * inch, 2.0 * inch], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, RULE),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f2f4ef")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def _letter_flowables(letter: Letter, jurisdiction: Jurisdiction) -> list:
    story: list = [
        _BeginLetter(letter),
        NextPageTemplate("later"),
        Paragraph(escape(letter.heading), STYLES["heading"]),
    ]
    table = _items_table(letter)
    if table is not None:
        story += [table, Spacer(1, 12)]
    for para in _paragraphs(letter.body):
        story += [para, Spacer(1, 7)]
    sign = ["Sincerely,", ""]
    if jurisdiction.signatory_name:
        sign.append(escape(jurisdiction.signatory_name))
    if jurisdiction.signatory_title:
        sign.append(escape(jurisdiction.signatory_title))
    sign.append(escape(jurisdiction.full_name))
    story.append(Spacer(1, 4))
    story.append(KeepTogether([Paragraph("<br/>".join(sign), STYLES["body"])]))
    if letter.status_url:
        story.append(Spacer(1, 16))
        caption = Paragraph(
            "<b>See your schedule online</b><br/>Scan the code with your phone's camera, or visit"
            f"<br/>{escape(letter.status_url)}",
            STYLES["small"],
        )
        qr_table = Table(
            [[_qr(letter.status_url), caption]],
            colWidths=[1.1 * inch, 5.2 * inch],
            hAlign="LEFT",
        )
        qr_table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(KeepTogether([qr_table]))
    story += [NextPageTemplate("first"), PageBreak()]
    return story


def render_pdf(letters) -> bytes:
    jurisdiction = Jurisdiction.load()
    letters = list(letters)
    buffer = io.BytesIO()
    doc = BaseDocTemplate(
        buffer,
        pagesize=LETTER,
        title="Septic maintenance letters",
        author=jurisdiction.full_name,
        subject=jurisdiction.program_name,
        creator="Septicdue",
    )
    doc.current_letter = None
    doc.letter_page = 0
    body_width = PAGE_W - 2 * MARGIN

    def on_first_end(canvas, d):
        if d.current_letter is not None:
            _draw_letterhead(canvas, jurisdiction, d.current_letter)
        _draw_footer(canvas, jurisdiction)

    def on_later_end(canvas, d):
        d.letter_page += 1
        if d.current_letter is not None:
            _draw_continuation(canvas, d.current_letter, d.letter_page)
        _draw_footer(canvas, jurisdiction)

    first = Frame(
        MARGIN,
        0.9 * inch,
        body_width,
        FIRST_PAGE_BODY_TOP - 0.9 * inch,
        id="first",
        leftPadding=0,
        rightPadding=0,
    )
    later = Frame(
        MARGIN,
        0.9 * inch,
        body_width,
        PAGE_H - 1.8 * inch,
        id="later",
        leftPadding=0,
        rightPadding=0,
    )
    doc.addPageTemplates(
        [
            PageTemplate(id="first", frames=[first], onPageEnd=on_first_end),
            PageTemplate(id="later", frames=[later], onPageEnd=on_later_end),
        ]
    )
    story: list = []
    for letter in letters:
        story += _letter_flowables(letter, jurisdiction)
    if story:
        story.pop()  # no blank page after the last letter
    else:
        story = [Paragraph("No letters in this batch.", STYLES["body"])]
    doc.build(story)
    return buffer.getvalue()
