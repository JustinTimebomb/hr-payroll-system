from django import template
from django.db.models import Sum

register = template.Library()

@register.filter
def sum_attr(iterable, attr):
    """
    Sum the values of a specific attribute in a list of objects or dictionaries.
    
    Usage in template: {{ items|sum_attr:'amount' }}
    """
    if not iterable:
        return 0
    
    # Handle list of dictionaries
    if isinstance(iterable[0], dict):
        return sum(float(item.get(attr, 0) or 0) for item in iterable)
    
    # Handle list of objects
    return sum(float(getattr(item, attr, 0) or 0) for item in iterable)

@register.filter
def multiply(value, arg):
    """Multiply the value by the argument"""
    try:
        return float(value) * float(arg)
    except (ValueError, TypeError):
        return 0

@register.filter
def divide(value, arg):
    """Divide the value by the argument"""
    try:
        return float(value) / float(arg)
    except (ValueError, TypeError, ZeroDivisionError):
        return 0

@register.filter
def get_item(dictionary, key):
    """
    Get an item from a dictionary using its key.

    Usage in template: {{ my_dict|get_item:some_key }}
    """
    if not dictionary:
        return None

    try:
        return dictionary.get(key)
    except (AttributeError, TypeError):
        return None

@register.filter
def currency(value):
    """
    Format a number as currency with peso sign and comma separators.

    Usage in template: {{ amount|currency }}
    """
    try:
        # Convert to float and format with commas
        num_value = float(value)
        return f"₱{num_value:,.2f}"
    except (ValueError, TypeError):
        return "₱0.00"

@register.filter
def to_username_format(value):
    """
    Convert employee ID from uppercase with hyphens (SA-CO-250804-002) 
    to lowercase with underscores (sa_co_250804_002) to match username format.

    Usage in template: {{ employee_id|to_username_format }}
    """
    if not value:
        return ""
    try:
        return str(value).lower().replace('-', '_')
    except (AttributeError, TypeError):
        return ""
