from django.contrib import messages
from django.shortcuts import render

from septicdue.core.permissions import county_required
from septicdue.imports.forms import ParcelImportForm
from septicdue.imports.models import ImportRun
from septicdue.imports.parcels import ImportFormatError, import_file

MAX_IMPORT_BYTES = 50 * 1024 * 1024


@county_required
def parcel_import(request):
    result = None
    form = ParcelImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        upload = form.cleaned_data["file"]
        if upload.size > MAX_IMPORT_BYTES:
            form.add_error(
                "file", "Files larger than 50 MB must be imported with the command line."
            )
        else:
            try:
                result = import_file(
                    upload.read(),
                    upload.name,
                    file_format=form.cleaned_data["file_format"] or None,
                    mapping=form.cleaned_data["mapping"],
                    dry_run=form.cleaned_data["dry_run"],
                    user=request.user,
                )
            except (ImportFormatError, ValueError) as exc:
                form.add_error(None, str(exc))
            else:
                verb = "Would import" if result.dry_run else "Imported"
                messages.success(
                    request,
                    f"{verb} {result.created} new and {result.updated} updated parcels"
                    f" ({result.skipped} skipped).",
                )
    return render(
        request,
        "imports/parcel_import.html",
        {"form": form, "result": result, "runs": ImportRun.objects.all()[:10]},
    )
