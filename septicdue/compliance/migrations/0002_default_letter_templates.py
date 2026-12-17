from django.db import migrations

TEMPLATES = [
    (
        "Friendly reminder",
        "due_soon",
        "Your septic system is due for maintenance",
        """Dear {{ owner_name }},

Our records show that the septic system at {{ property_address }} (permit {{ permit_number }}) is due for {{ services }} by {{ first_due }}.

Regular maintenance keeps your system working, protects your drinking water and keeps nearby ponds, bays and streams clean. Any licensed septic service provider can do the work. They report it to us directly, so there is nothing for you to send in.

If the work has already been done, please ask your provider to submit their report. You can check your system's schedule at any time at the address below.

Questions? Call us at {{ jurisdiction.phone|default:"the number above" }}.""",
    ),
    (
        "Overdue notice",
        "overdue",
        "Notice: septic maintenance is overdue",
        """Dear {{ owner_name }},

Our records show that {{ services }} for the septic system at {{ property_address }} (permit {{ permit_number }}) was due on {{ first_due }}, and we have not received a report that the work was done.

Routine maintenance is a condition of this system's permit. Please arrange for a licensed service provider to do the work within 30 days of this letter. Your provider will report the visit to us.

If the work was done recently, your provider may not have filed the report yet. Please ask them to submit it, or call us so we can update our records.

Questions? Call us at {{ jurisdiction.phone|default:"the number above" }}.""",
    ),
    (
        "Final notice",
        "escalated",
        "Final notice: required septic maintenance",
        """Dear {{ owner_name }},

The septic system at {{ property_address }} (permit {{ permit_number }}) is now {{ days_overdue }} days past due for {{ services }}. We wrote to you about this earlier and have not received a report that the work was done.

Maintenance of an advanced septic system is a condition of its permit because a neglected system can fail and contaminate groundwater. Please have a licensed provider complete the work within 30 days. If we do not receive a report, the department may take enforcement action under local regulations.

If you have sold this property, or if there is a reason the work cannot be done, please call us at {{ jurisdiction.phone|default:"the number above" }} so we can help.""",
    ),
]


def seed(apps, schema_editor):
    LetterTemplate = apps.get_model("compliance", "LetterTemplate")
    for name, stage, heading, body in TEMPLATES:
        if not LetterTemplate.objects.filter(stage=stage).exists():
            LetterTemplate.objects.create(name=name, stage=stage, heading=heading, body=body)


class Migration(migrations.Migration):
    dependencies = [("compliance", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
