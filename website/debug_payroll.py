#!/usr/bin/env python
"""Debug payroll records"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from ui.models import Payroll
from datetime import datetime, timedelta

print("=== Recent Payroll Records ===\n")

# Get the most recent payroll records
recent_payrolls = Payroll.objects.all().order_by('-created_at')[:10]

if not recent_payrolls:
    print("No payroll records found in database!")
else:
    print(f"Found {Payroll.objects.count()} total payroll records\n")
    print("Most recent 10 records:")
    print("-" * 100)
    
    for p in recent_payrolls:
        print(f"Employee: {p.employee.name}")
        print(f"  Period: {p.period_start} to {p.period_end}")
        print(f"  Gross Pay: ₱{p.gross_pay}")
        print(f"  Net Pay: ₱{p.net_pay}")
        print(f"  Status: {p.status}")
        print(f"  Created: {p.created_at}")
        print(f"  Basic Pay: ₱{p.basic_pay}")
        print(f"  Allowances: ₱{p.allowances}")
        print(f"  Overtime Pay: ₱{p.overtime_pay}")
        print("-" * 100)

# Check for records from today
today = datetime.now().date()
today_records = Payroll.objects.filter(created_at__date=today)
print(f"\nPayroll records created today: {today_records.count()}")

# Check for records from the last hour
one_hour_ago = datetime.now() - timedelta(hours=1)
recent_records = Payroll.objects.filter(created_at__gte=one_hour_ago)
print(f"Payroll records created in last hour: {recent_records.count()}")

if recent_records:
    print("\nRecords from last hour:")
    for p in recent_records:
        print(f"  - {p.employee.name}: {p.period_start} to {p.period_end}, Gross: ₱{p.gross_pay}")
