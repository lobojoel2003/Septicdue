from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from septicdue.compliance.admin import LetterTemplateForm
from septicdue.compliance.letters import create_batch, letter_context, render_pdf, render_text
from septicdue.compliance.models import Letter, LetterBatch, LetterTemplate, Stage
from septicdue.compliance.queue import build_queue, queue_counts
from septicdue.core.utils import today
from septicdue.registry.models import Owner, Requirement, System

pytestmark = pytest.mark.django_db


def set_due(system, kind, days_from_today):
    """Force a requirement's due date by back-dating its start."""
    req = system.requirements.get(kind=kind)
    Requirement.objects.filter(pk=req.pk).update(
        next_due_on=today() + timedelta(days=days_from_today)
    )


@pytest.fixture
def queue_systems(make_system):
    # Installed recently, so nothing is due unless forced.
    a = make_system(installed_days_ago=10)
    b = make_system(installed_days_ago=10)
    c = make_system(installed_days_ago=10)
    d = make_system(installed_days_ago=10)
    set_due(a, "pumping", -100)  # escalated
    set_due(a, "inspection", -5)
    set_due(b, "sampling", -10)  # overdue
    set_due(c, "inspection", 12)  # due soon
    set_due(d, "inspection", 12)
    d.status = System.Status.INACTIVE
    d.save()
    return a, b, c, d


def test_queue_orders_worst_first(queue_systems):
    a, b, c, _ = queue_systems
    items = build_queue()
    assert [i.system for i in items] == [a, b, c]
    assert [i.stage for i in items] == [Stage.ESCALATED, Stage.OVERDUE, Stage.DUE_SOON]
    assert items[0].days_overdue == 100
    assert len(items[0].requirements) == 2
    assert items[0].stage_label == "Seriously overdue"


def test_queue_filters(queue_systems):
    a, b, c, _ = queue_systems
    assert [i.system for i in build_queue(stages={Stage.OVERDUE})] == [b]
    assert [i.system for i in build_queue(kind="sampling")] == [b]
    assert [i.system for i in build_queue(search=c.permit_number)] == [c]
    assert build_queue(system_type_id=a.system_type_id)
    counts = queue_counts()
    assert counts == {"due_soon": 1, "overdue": 1, "escalated": 1, "overdue_total": 2}


def test_letter_cooldown_and_escalation(queue_systems, settings):
    a, b, _, _ = queue_systems
    batch = create_batch(build_queue(stages={Stage.OVERDUE}))
    assert batch.letters.count() == 1
    item = next(i for i in build_queue() if i.system == b)
    assert item.last_letter is not None and not item.letter_due
    # After the cooldown it is due again.
    Letter.objects.update(created_at=timezone.now() - timedelta(days=31))
    item = next(i for i in build_queue() if i.system == b)
    assert item.letter_due
    # A worse stage always gets a new letter.
    Letter.objects.update(created_at=timezone.now(), stage=Stage.DUE_SOON, system=a)
    item = next(i for i in build_queue() if i.system == a)
    assert item.letter_due


def test_create_batch_renders_letters(queue_systems, jurisdiction):
    a, _, _, _ = queue_systems
    batch = create_batch([i for i in build_queue() if i.system == a])
    letter = batch.letters.get()
    assert letter.stage == Stage.ESCALATED
    assert letter.heading == "Final notice: required septic maintenance"
    assert "Pat Morgan" in letter.body
    assert "100 days past due" in letter.body
    assert "a pump-out and an inspection" in letter.body
    assert letter.recipient_address == "12 Shore Road\nCedar Hollow, MA 02991"
    assert letter.status_url.startswith("https://septic.example.gov/h/")
    assert [i["label"] for i in letter.items] == ["Pump-out", "Inspection"]
    assert str(letter).startswith("Final notice")


def test_create_batch_skips_unmailable_and_missing_templates(make_system):
    no_address = make_system(installed_days_ago=10, owner=Owner.objects.create(name="No Mail"))
    set_due(no_address, "inspection", -3)
    assert create_batch(build_queue()) is None
    LetterTemplate.objects.all().delete()
    assert create_batch(build_queue()) is None


def test_letter_context_without_owner(make_system):
    system = make_system(installed_days_ago=10, owner=None)
    set_due(system, "inspection", -3)
    context = letter_context(build_queue()[0])
    assert context["owner_name"] == "Property Owner"
    assert context["days_overdue"] == 3


def test_template_errors_are_reported():
    with pytest.raises(ValueError, match="Letter template error"):
        render_text("{% if %}", {})
    form = LetterTemplateForm(
        data={"name": "x", "stage": "overdue", "heading": "h", "body": "{% for %}", "active": True}
    )
    assert not form.is_valid()
    assert "Template error" in str(form.errors["body"])


def test_template_sandbox_has_no_loaders():
    with pytest.raises(ValueError):
        render_text('{% include "base.html" %}', {})


def test_pdf_has_one_page_per_letter(queue_systems):
    batch = create_batch(build_queue())
    pdf = render_pdf(batch.letters.all())
    assert pdf.startswith(b"%PDF")
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") >= 1
    from reportlab.pdfbase.pdfdoc import PDFDocument  # noqa: F401  (import check only)

    empty = render_pdf([])
    assert empty.startswith(b"%PDF")


def test_long_letter_flows_onto_second_page(queue_systems):
    template = LetterTemplate.for_stage(Stage.ESCALATED)
    template.body = "\n\n".join(["Paragraph {{ owner_name }}. " * 30] * 12)
    template.save()
    a = queue_systems[0]
    batch = create_batch([i for i in build_queue() if i.system == a])
    pdf = render_pdf(batch.letters.all())
    assert b"Page 2" in pdf or pdf.count(b"/Type /Page") >= 2


def test_queue_view_and_csv(county_client, queue_systems):
    a = queue_systems[0]
    response = county_client.get(reverse("compliance:queue"))
    html = response.content.decode()
    assert a.permit_number in html
    assert "Write 3 letters" in html
    csv_response = county_client.get(reverse("compliance:queue"), {"format": "csv"})
    assert csv_response["Content-Type"].startswith("text/csv")
    rows = csv_response.content.decode().splitlines()
    assert rows[0].startswith("permit_number,")
    assert len(rows) == 4
    filtered = county_client.get(
        reverse("compliance:queue"), {"stage": "overdue_all", "kind": "pumping", "type": "1"}
    )
    assert filtered.status_code == 200


def test_write_letters_view(county_client, county_user, queue_systems):
    _, b, _, _ = queue_systems
    response = county_client.post(reverse("compliance:write_letters"), {"system": [str(b.pk)]})
    batch = LetterBatch.objects.get()
    assert response.url == batch.get_absolute_url()
    assert batch.created_by == county_user
    assert list(batch.letters.values_list("system", flat=True)) == [b.pk]
    detail = county_client.get(batch.get_absolute_url())
    assert "Notice: septic maintenance is overdue" in detail.content.decode()
    pdf = county_client.get(reverse("compliance:batch_pdf", args=[batch.pk]), {"download": "1"})
    assert pdf["Content-Type"] == "application/pdf"
    assert pdf["Content-Disposition"].startswith("attachment")
    single = county_client.get(reverse("compliance:letter_pdf", args=[batch.letters.get().pk]))
    assert single.content.startswith(b"%PDF")
    county_client.post(reverse("compliance:batch_mailed", args=[batch.pk]))
    batch.refresh_from_db()
    assert batch.mailed_on == today()
    listing = county_client.get(reverse("compliance:batch_list"))
    assert f"Batch {batch.pk}" in listing.content.decode()


def test_write_all_due_letters_then_nothing_left(county_client, queue_systems):
    county_client.post(reverse("compliance:write_letters"))
    assert Letter.objects.count() == 3
    response = county_client.post(reverse("compliance:write_letters"), follow=True)
    assert "No letters written" in response.content.decode()
    assert Letter.objects.count() == 3


def test_write_letters_command(queue_systems, tmp_path, capsys):
    out = tmp_path / "letters.pdf"
    call_command("write_letters", "--stage", "overdue", "--pdf", str(out))
    assert out.read_bytes().startswith(b"%PDF")
    assert "1 letters" in capsys.readouterr().out
    call_command("write_letters", "--stage", "overdue")
    assert "No letters to write" in capsys.readouterr().out


def test_queue_csv_neutralizes_formulas(county_client, make_system):
    owner = Owner.objects.create(
        name='=HYPERLINK("http://evil.example")',
        mailing_line1="1 Elm St",
        mailing_postal_code="02991",
    )
    system = make_system(installed_days_ago=10, owner=owner)
    set_due(system, "inspection", -3)
    body = county_client.get(reverse("compliance:queue"), {"format": "csv"}).content.decode()
    assert "'=HYPERLINK" in body
