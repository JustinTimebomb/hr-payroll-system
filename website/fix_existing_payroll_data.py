#!/usr/bin/env python
"""Fix existing payroll records with NULL values"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from ui.models import Payroll
from decimal import Decimal

print("Fixing existing payroll records...")

# Get all payroll records
payrolls = Payroll.objects.all()
print(f"Found {payrolls.count()} payroll records")

updated_count = 0
for payroll in payrolls:
    needs_update = False
    
    # Check and fix NULL or missing values
    if payroll.basic_pay is None:
        payroll.basic_pay = Decimal('0.00')
        needs_update = True
    
    if payroll.allowances is None:
        payroll.allowances = Decimal('0.00')
        needs_update = True
    
    if payroll.overtime_hours is None:
        payroll.overtime_hours = Decimal('0.00')
        needs_update = True
    
    if payroll.overtime_pay is None:
        payroll.overtime_pay = Decimal('0.00')
        needs_update = True
    
    if payroll.regular_hours is None:
        payroll.regular_hours = Decimal('0.00')
        needs_update = True
    
    if payroll.late_hours is None:
        payroll.late_hours = Decimal('0.00')
        needs_update = True
    
    if payroll.late_deduction is None:
        payroll.late_deduction = Decimal('0.00')
        needs_update = True
    
    if payroll.unpaid_leave_deduction is None:
        payroll.unpaid_leave_deduction = Decimal('0.00')
        needs_update = True
    
    if payroll.st_peter_benefit is None:
        payroll.st_peter_benefit = Decimal('0.00')
        needs_update = True
    
    if payroll.withholding_tax is None:
        payroll.withholding_tax = Decimal('0.00')
        needs_update = True
    
    if payroll.sick_leave_conversion is None:
        payroll.sick_leave_conversion = Decimal('0.00')
        needs_update = True
    
    if payroll.total_deductions is None:
        # Recalculate total deductions
        payroll.calculate_total_deductions()
        needs_update = True
    
    if payroll.status is None or payroll.status == '':
        payroll.status = 'computed'
        needs_update = True
    
    if needs_update:
        payroll.save()
        updated_count += 1
        print(f"  Updated payroll for {payroll.employee.name} ({payroll.period_start} to {payroll.period_end})")

print(f"\n✅ Fixed {updated_count} payroll records")
print("All existing payroll records now have valid data!")
