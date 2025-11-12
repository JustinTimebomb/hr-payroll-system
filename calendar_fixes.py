import re

# Read the views.py file
with open('anotherUI-main/website/ui/views.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the prev_month and next_month functions to use zero-padded months
content = content.replace(
    "return 'month=' + str(prev_month_date.year) + '-' + str(prev_month_date.month)",
    "return 'month=' + str(prev_month_date.year) + '-' + str(prev_month_date.month).zfill(2)"
)

content = content.replace(
    "return 'month=' + str(next_month_date.year) + '-' + str(next_month_date.month)",
    "return 'month=' + str(next_month_date.year) + '-' + str(next_month_date.month).zfill(2)"
)

# Write the corrected content back
with open('anotherUI-main/website/ui/views.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('✅ Fixed calendar navigation URL formatting')