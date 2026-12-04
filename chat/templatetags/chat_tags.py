import re
from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.html import urlize
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def chat_text(text):
    """Escape the text, turn web addresses into links that open in a new tab, keep line breaks."""
    html = urlize(text or "", nofollow=True, autoescape=True)
    html = html.replace(' rel="nofollow">', ' rel="nofollow noopener noreferrer" target="_blank" class="ext">')
    return mark_safe(re.sub(r"\r?\n", "<br>", html))


@register.filter
def day_label(value):
    day = timezone.localtime(value).date()
    today = timezone.localdate()
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    fmt = f"%a, %b {day.day}" if day.year == today.year else f"%a, %b {day.day}, %Y"
    return day.strftime(fmt)
