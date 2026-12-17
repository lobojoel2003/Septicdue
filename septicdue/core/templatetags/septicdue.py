from datetime import date

from django import template
from django.templatetags.static import static
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from septicdue.core.utils import days_phrase as _days_phrase
from septicdue.core.utils import today
from septicdue.registry.models import stage_for_days

register = template.Library()

KIND_ICONS = {"inspection": "eye", "sampling": "flask", "pumping": "truck"}
EVENT_ICONS = {
    "permit": "permit",
    "design": "ruler",
    "install": "tool",
    "visit": "clipboard",
    "letter": "mail",
    "message": "message",
    "document": "file",
}


@register.simple_tag
def icon(name: str, css: str = "") -> str:
    href = f"{static('septicdue/img/icons.svg')}#{name}"
    return format_html(
        '<svg class="icon {}" aria-hidden="true" focusable="false"><use href="{}"></use></svg>',
        css,
        href,
    )


@register.filter
def kind_icon(kind: str) -> str:
    return KIND_ICONS.get(kind, "calendar")


@register.filter
def event_icon(kind: str) -> str:
    return EVENT_ICONS.get(kind, "calendar")


@register.filter
def stage_of(days) -> str:
    return stage_for_days(days)


@register.filter
def days_until(value: date | None) -> int | None:
    return (value - today()).days if value else None


@register.filter
def days_phrase(days) -> str:
    return "" if days is None else _days_phrase(int(days))


@register.simple_tag
def due_badge(days) -> str:
    """A status badge with text, never color alone."""
    if days is None:
        return format_html('<span class="badge outline">No schedule</span>')
    stage = stage_for_days(days)
    if days < 0:
        text = f"{-days} day{'s' if days != -1 else ''} overdue"
    elif days == 0:
        text = "Due today"
    elif stage == "due_soon":
        text = f"Due in {days} day{'s' if days != 1 else ''}"
    else:
        text = "Current"
    icon_name = {"ok": "check", "due_soon": "calendar"}.get(stage, "alert")
    return format_html('<span class="badge {}">{}{}</span>', stage, icon(icon_name), text)


@register.filter
def absval(value):
    try:
        return abs(value)
    except TypeError:
        return value


@register.simple_tag(takes_context=True)
def nav_current(context, *prefixes: str) -> str:
    path = context["request"].path
    for prefix in prefixes:
        if prefix == "/" and path == "/":
            return mark_safe('aria-current="page"')
        if prefix != "/" and path.startswith(prefix):
            return mark_safe('aria-current="page"')
    return ""
