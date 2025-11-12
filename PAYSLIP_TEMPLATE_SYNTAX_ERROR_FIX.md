# Payslip Template Syntax Error Fix ✅

## Error
```
TemplateSyntaxError at /employee/payslip/
Invalid filter: 'to_username_format'
```

## Root Cause
The `employee_payslip.html` template uses the custom filter `to_username_format` on line 151:
```django
<p class="mb-0">{{ personnel.employee_id|to_username_format }}</p>
```

However, the template was missing the required template tag library load statement:
```django
{% load custom_filters %}
```

Without this, Django doesn't know about the custom filter and throws a `TemplateSyntaxError`.

## Fix Applied

### File: `website/ui/templates/ui/employee_payslip.html` (Line 5)

```django
<!-- Before: -->
<!DOCTYPE html>
<html lang="en">
<head>
    {% load static %}
    <meta charset="UTF-8">

<!-- After: -->
<!DOCTYPE html>
<html lang="en">
<head>
    {% load static %}
    {% load custom_filters %}  <!-- ✅ Added this line -->
    <meta charset="UTF-8">
```

## What the Filter Does

The `to_username_format` filter is defined in `templatetags/custom_filters.py`:

```python
@register.filter
def to_username_format(value):
    """
    Convert employee ID from uppercase with hyphens (SA-CO-250804-002) 
    to lowercase with underscores (sa_co_250804_002) to match username format.
    """
    if value:
        return value.lower().replace('-', '_')
    return value
```

**Example:**
- Input: `SA-CO-250804-002`
- Output: `sa_co_250804_002`

This is used to display the employee ID in a format that matches their system username.

## Why This Happened

The template likely worked before because:
1. It may have extended a base template that already loaded `custom_filters`
2. Or the `{% load custom_filters %}` line was accidentally removed during code changes

## Testing
1. Navigate to `/employee/payslip/`
2. ✅ No more `TemplateSyntaxError`
3. ✅ Employee ID displays correctly in lowercase with underscores
4. ✅ Payslip renders properly

## Other Templates Using This Filter

Make sure these templates also have `{% load custom_filters %}`:
- `employee_profile.html` (line 355) ✅ Already has it
- Any other template using `to_username_format`

## Status
✅ **FIXED** - Added `{% load custom_filters %}` to make the filter available in the template
