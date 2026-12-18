from django import template

register = template.Library()


@register.filter
def get(mapping, key):
    "{{ some_dict|get:key }}"
    return mapping.get(key, '')
