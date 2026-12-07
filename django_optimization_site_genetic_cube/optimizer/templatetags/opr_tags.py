from django import template

register = template.Library()


@register.filter
def get_item(value, key):
    try:
        return value.get(int(key), '')
    except (AttributeError, TypeError, ValueError):
        return ''
