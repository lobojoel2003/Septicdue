from django import forms
from django.conf import settings

from septicdue.core.utils import today
from septicdue.registry.models import System
from septicdue.service.models import Visit


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput())
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, list | tuple):
            return [single(item, initial) for item in data if item]
        return [single(data, initial)] if data else []


class VisitForm(forms.ModelForm):
    photos = MultipleImageField(
        required=False,
        widget=MultipleFileInput(attrs={"accept": "image/*", "capture": "environment"}),
        help_text="Tank, risers, control panel, anything that needs attention.",
    )

    class Meta:
        model = Visit
        fields = [
            "visit_date",
            "inspected",
            "sampled",
            "pumped",
            "gallons_pumped",
            "condition",
            "findings",
            "lab_name",
        ]
        widgets = {
            "visit_date": forms.DateInput(attrs={"type": "date"}),
            "gallons_pumped": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0}),
            "condition": forms.RadioSelect,
            "findings": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {"findings": "Findings and work done", "lab_name": "Laboratory"}

    def __init__(self, *args, system: System, **kwargs):
        super().__init__(*args, **kwargs)
        self.system = system
        self.fields["visit_date"].initial = today()
        self.fields["visit_date"].widget.attrs["max"] = today().isoformat()
        self.limits = list(system.limits.select_related("parameter"))
        for limit in self.limits:
            param = limit.parameter
            attrs = {
                "inputmode": "decimal",
                "step": "any",
                "data-unit": param.unit,
                "data-limit-label": limit.describe(),
                "class": "lab-input",
            }
            if limit.max_value is not None:
                attrs["data-max"] = str(limit.max_value)
            if limit.min_value is not None:
                attrs["data-min"] = str(limit.min_value)
            self.fields[self.lab_field_name(param.code)] = forms.DecimalField(
                label=param.name,
                required=False,
                max_digits=12,
                decimal_places=3,
                help_text=f"{param.unit} · permit limit {limit.describe()}",
                widget=forms.NumberInput(attrs=attrs),
            )

    @staticmethod
    def lab_field_name(code: str) -> str:
        return f"lab_{code}"

    @property
    def lab_fields(self):
        return [self[self.lab_field_name(limit.parameter.code)] for limit in self.limits]

    def lab_values(self) -> dict:
        """``{PermitLimit: Decimal}`` for every lab value entered."""
        values = {}
        for limit in self.limits:
            value = self.cleaned_data.get(self.lab_field_name(limit.parameter.code))
            if value is not None:
                values[limit] = value
        return values

    def clean_visit_date(self):
        value = self.cleaned_data["visit_date"]
        if value > today():
            raise forms.ValidationError("The visit date can't be in the future.")
        return value

    def clean_photos(self):
        photos = self.cleaned_data.get("photos") or []
        limit = settings.SEPTICDUE_MAX_PHOTOS_PER_VISIT
        if len(photos) > limit:
            raise forms.ValidationError(f"Attach at most {limit} photos.")
        return photos

    def clean(self):
        # "At least one service" is enforced by the model's visit_has_service constraint.
        data = super().clean()
        if data.get("pumped") and not data.get("gallons_pumped"):
            self.add_error("gallons_pumped", "Enter how many gallons were pumped.")
        if not data.get("pumped"):
            data["gallons_pumped"] = None
        has_lab = any(
            data.get(self.lab_field_name(limit.parameter.code)) is not None for limit in self.limits
        )
        if has_lab and not data.get("sampled"):
            self.add_error("sampled", "Tick Sampling when you report lab results.")
        if data.get("sampled") and self.limits and not has_lab:
            self.add_error(None, "Enter at least one lab result for a sampling visit.")
        return data


class ReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[("accept", "Accept"), ("reject", "Return to provider")], widget=forms.HiddenInput
    )
    note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3}),
        label="Note to provider",
    )

    def clean(self):
        data = super().clean()
        if data.get("decision") == "reject" and not data.get("note"):
            self.add_error("note", "Say what needs to change so the provider can fix it.")
        return data
