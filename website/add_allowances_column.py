#!/usr/bin/env python
"""Add allowances column to payroll table"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import connection

print("Adding allowances column to ui_payroll table...")

with connection.cursor() as cursor:
    try:
        cursor.execute("ALTER TABLE ui_payroll ADD COLUMN IF NOT EXISTS allowances NUMERIC(10, 2) DEFAULT 0.00 NOT NULL")
        print("✓ Added allowances column")
    except Exception as e:
        print(f"✗ Error: {e}")

print("\n✅ Done!")
