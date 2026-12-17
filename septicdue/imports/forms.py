from django import forms

from septicdue.imports.parcels import FIELDS, parse_mapping


class ParcelImportForm(forms.Form):
    file = forms.FileField(
        help_text="CSV with a header row, or GeoJSON FeatureCollection (WGS 84 coordinates)."
    )
    file_format = forms.ChoiceField(
        label="Format",
        choices=[("", "Detect from file name"), ("csv", "CSV"), ("geojson", "GeoJSON")],
        required=False,
    )
    mapping = forms.CharField(
        label="Column mapping",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "parcel_id=MAP_PAR_ID, street_address=SITE_ADDR"}
        ),
        help_text=f"Optional. Common column names are detected. Fields: {', '.join(FIELDS)}.",
    )
    dry_run = forms.BooleanField(label="Preview only (don't save)", required=False, initial=True)

    def clean_mapping(self):
        try:
            return parse_mapping(self.cleaned_data.get("mapping", ""))
        except ValueError as exc:
            raise forms.ValidationError(str(exc)) from exc
