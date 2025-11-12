#!/usr/bin/env python
"""Check actual database columns"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import connection

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_name = 'ui_payroll'
        ORDER BY ordinal_position;
    """)
    
    print("Actual database columns in ui_payroll:")
    print("-" * 80)
    for row in cursor.fetchall():
        print(f"{row[0]:<35} {row[1]:<20} NULL:{row[2]:<5}")
