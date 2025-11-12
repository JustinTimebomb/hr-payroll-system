#!/usr/bin/env python
"""Remove duplicate columns from payroll table"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import connection

print("Removing duplicate columns from ui_payroll table...")

with connection.cursor() as cursor:
    # Drop the duplicate columns that we added
    columns_to_drop = [
        'basic_pay',
        'allowances', 
        'withholding_tax'
    ]
    
    for col in columns_to_drop:
        try:
            print(f"  Dropping column: {col}")
            cursor.execute(f"ALTER TABLE ui_payroll DROP COLUMN IF EXISTS {col}")
            print(f"  ✓ Dropped {col}")
        except Exception as e:
            print(f"  ✗ Error dropping {col}: {e}")

print("\n✅ Duplicate columns removed!")
print("\nNow the model will use:")
print("  - basic_salary (existing column)")
print("  - tax_withheld (existing column)")
