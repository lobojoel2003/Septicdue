from django import forms
from django.db import transaction

from septicdue.registry.models import (
    Document,
    Owner,
    PermitLimit,
    Property,
    Requirement,
    System,
    SystemType,
)

DATE = forms.DateInput(attrs={"type": "date"})
SYSTEM_FIELDS = [
    "permit_number",
    "system_type",
    "permit_issued_on",
    "design_approved_on",
    "installed_on",
    "designer",
    "installer",
    "design_flow_gpd",
    "tank_capacity_gallons",
    "notes",
]


class NewSystemForm(forms.ModelForm):
    """Register a system on an existing parcel, or on a new one."""

    parcel_id = forms.CharField(label="Parcel ID", max_length=60)
    street_address = forms.CharField(required=False, max_length=200)
    city = forms.CharField(required=False, max_length=100)
    state = forms.CharField(required=False, max_length=50)
    postal_code = forms.CharField(label="ZIP code", required=False, max_length=20)
    owner_name = forms.CharField(label="Owner name", required=False, max_length=200)

    class Meta:
        model = System
        fields = SYSTEM_FIELDS
        widgets = {
            "permit_issued_on": DATE,
            "design_approved_on": DATE,
            "installed_on": DATE,
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["system_type"].queryset = SystemType.objects.all()
        self.property = None

    def clean(self):
        data = super().clean()
        parcel_id = (data.get("parcel_id") or "").strip()
        self.property = Property.objects.filter(parcel_id=parcel_id).first()
        if self.property is None and parcel_id and not data.get("street_address"):
            self.add_error(
                "street_address", "This parcel isn't in the registry yet. Enter its address."
            )
        return data

    @transaction.atomic
    def save(self, commit: bool = True) -> System:
        data = self.cleaned_data
        prop = self.property
        if prop is None:
            prop = Property.objects.create(
                parcel_id=data["parcel_id"].strip(),
                street_address=data["street_address"],
                city=data.get("city", ""),
                state=data.get("state", ""),
                postal_code=data.get("postal_code", ""),
            )
        if data.get("owner_name") and prop.owner is None:
            prop.owner = Owner.objects.create(name=data["owner_name"])
            prop.save(update_fields=["owner"])
        system = super().save(commit=False)
        system.property = prop
        system.save()
        system.apply_type_defaults()
        return system


class SystemForm(forms.ModelForm):
    class Meta:
        model = System
        fields = [*SYSTEM_FIELDS, "status"]
        widgets = {
            "permit_issued_on": DATE,
            "design_approved_on": DATE,
            "installed_on": DATE,
            "notes": forms.Textarea(attrs={"rows": 3}),
        }


class OwnerForm(forms.ModelForm):
    class Meta:
        model = Owner
        fields = [
            "name",
            "mailing_line1",
            "mailing_line2",
            "mailing_city",
            "mailing_state",
            "mailing_postal_code",
            "email",
            "phone",
            "sms_opt_in",
        ]
        widgets = {"phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "tel"})}
        help_texts = {
            "sms_opt_in": "Only tick this when the owner has agreed to receive text messages.",
        }

    def __init__(self, *args, optional: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        # A property without an owner on file can be edited without adding one.
        self.fields["name"].required = not optional

    def clean(self):
        data = super().clean()
        if data.get("sms_opt_in") and not data.get("phone"):
            self.add_error("phone", "Add a mobile number to send text reminders.")
        return data


RequirementFormSet = forms.inlineformset_factory(
    System,
    Requirement,
    fields=["kind", "interval_months", "starts_on"],
    widgets={"starts_on": DATE},
    extra=1,
    can_delete=True,
)

LimitFormSet = forms.inlineformset_factory(
    System,
    PermitLimit,
    fields=["parameter", "min_value", "max_value"],
    extra=1,
    can_delete=True,
)


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["kind", "title", "file", "dated_on"]
        widgets = {"dated_on": DATE}
