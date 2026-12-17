import bleach
import markdown
from django import template
from django.template.defaultfilters import stringfilter
from django.utils.safestring import mark_safe
from markdown.extensions.legacy_em import LegacyEmExtension

register = template.Library()

# bleach's defaults, plus line breaks, small print and underlines used in item
# text (e.g. Serbian: a situation under an example verb, underlined words)
TAGS = bleach.sanitizer.ALLOWED_TAGS | {"br", "small", "u"}


@register.filter
@stringfilter
def bleach_markdown(text):
    return mark_safe(
        bleach.clean(
            markdown.markdown(text, extensions=[LegacyEmExtension()]),
            tags=TAGS,
            strip=True,
        )
    )
