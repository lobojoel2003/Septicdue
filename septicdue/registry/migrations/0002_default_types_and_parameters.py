"""Starter lab parameters and system types.

These are sensible defaults, not any jurisdiction's rules: edit the intervals
and limits in the admin to match your local code before going live.
"""

from decimal import Decimal

from django.db import migrations

PARAMETERS = [
    ("bod5", "BOD5", "mg/L", 10),
    ("tss", "Total suspended solids", "mg/L", 20),
    ("tn", "Total nitrogen", "mg/L", 30),
    ("nh3-n", "Ammonia nitrogen", "mg/L", 40),
    ("no3-n", "Nitrate nitrogen", "mg/L", 50),
    ("tp", "Total phosphorus", "mg/L", 60),
    ("fecal-coliform", "Fecal coliform", "CFU/100 mL", 70),
    ("ph", "pH", "s.u.", 80),
]

# name, advanced, description, {kind: months}, {parameter: (min, max)}
TYPES = [
    (
        "Conventional septic system",
        False,
        "Septic tank with gravity or pressure-dosed soil absorption.",
        {"pumping": 36},
        {},
    ),
    (
        "Aerobic treatment unit",
        True,
        "Mechanically aerated treatment before dispersal.",
        {"inspection": 6, "sampling": 12, "pumping": 36},
        {"bod5": (None, "30"), "tss": (None, "30"), "ph": ("6", "9")},
    ),
    (
        "Nitrogen-reducing I/A system",
        True,
        "Innovative/alternative technology permitted for total nitrogen removal.",
        {"inspection": 6, "sampling": 3, "pumping": 36},
        {"bod5": (None, "30"), "tss": (None, "30"), "tn": (None, "19"), "ph": ("6", "9")},
    ),
    (
        "Recirculating sand filter",
        True,
        "Media filter with recirculation tank.",
        {"inspection": 12, "sampling": 12, "pumping": 36},
        {"bod5": (None, "30"), "tss": (None, "30")},
    ),
    (
        "Mound system",
        True,
        "Pressure-dosed above-grade dispersal.",
        {"inspection": 12, "pumping": 36},
        {},
    ),
    (
        "Drip dispersal system",
        True,
        "Pressure-dosed subsurface drip with filters and controls.",
        {"inspection": 6, "pumping": 36},
        {},
    ),
]


def _dec(value):
    return Decimal(value) if value is not None else None


def seed(apps, schema_editor):
    LabParameter = apps.get_model("registry", "LabParameter")
    SystemType = apps.get_model("registry", "SystemType")
    ScheduleRule = apps.get_model("registry", "ScheduleRule")
    DefaultLimit = apps.get_model("registry", "DefaultLimit")
    params = {}
    for code, name, unit, order in PARAMETERS:
        params[code], _ = LabParameter.objects.get_or_create(
            code=code, defaults={"name": name, "unit": unit, "sort_order": order}
        )
    for name, advanced, description, rules, limits in TYPES:
        system_type, created = SystemType.objects.get_or_create(
            name=name, defaults={"advanced": advanced, "description": description}
        )
        if not created:
            continue
        for kind, months in rules.items():
            ScheduleRule.objects.create(system_type=system_type, kind=kind, interval_months=months)
        for code, (low, high) in limits.items():
            DefaultLimit.objects.create(
                system_type=system_type,
                parameter=params[code],
                min_value=_dec(low),
                max_value=_dec(high),
            )


class Migration(migrations.Migration):
    dependencies = [("registry", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
