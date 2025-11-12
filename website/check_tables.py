#!/usr/bin/env python
"""Check if LeaveBalance table exists"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import connection

with connection.cursor() as cursor:
    cursor.execute("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' AND table_name LIKE '%leave%'
    """)
    
    print("Leave-related tables:")
    for row in cursor.fetchall():
        print(f"  - {row[0]}")
