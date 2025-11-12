#!/usr/bin/env python
"""Test creating a payroll record"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from ui.models import Payroll, Personnel, CustomUser
from decimal import Decimal
from datetime import date

print("Testing Payroll record creation...\n")

# Get first employee
employee = Personnel.objects.first()
if not employee:
    print("No employees found!")
    exit(1)

print(f"Employee: {employee.name}")

# Get a user for processed_by
user = CustomUser.objects.filter(role__in=['admin', 'hr']).first()
print(f"User: {user.username if user else 'None'}")

# Try to create a payroll record
try:
    payroll = Payroll.objects.create(
        employee=employee,
        period_start=date(2025, 10, 16),
        period_end=date(2025, 10, 31),
        basic_pay=Decimal('1000.00'),
        allowances=Decimal('100.00'),
        overtime_pay=Decimal('50.00'),
        gross_pay=Decimal('1150.00'),
        regular_hours=Decimal('40.00'),
        overtime_hours=Decimal('2.00'),
        late_hours=Decimal('0.00'),
        sss_contribution=Decimal('51.75'),
        philhealth_contribution=Decimal('31.63'),
        pagibig_contribution=Decimal('23.00'),
        withholding_tax=Decimal('0.00'),
        st_peter_benefit=Decimal('100.00'),
        unpaid_leave_deduction=Decimal('0.00'),
        other_deductions=Decimal('50.00'),
        late_deduction=Decimal('0.00'),
        total_deductions=Decimal('256.38'),
        net_pay=Decimal('893.62'),
        sick_leave_conversion=Decimal('0.00'),
        status='computed',
        processed_by=user
    )
    
    print(f"\n✅ SUCCESS! Created payroll record:")
    print(f"   ID: {payroll.id}")
    print(f"   Gross Pay: ₱{payroll.gross_pay}")
    print(f"   Net Pay: ₱{payroll.net_pay}")
    print(f"   Status: {payroll.status}")
    
    # Try to retrieve it
    retrieved = Payroll.objects.get(id=payroll.id)
    print(f"\n✅ Successfully retrieved the record")
    print(f"   Employee: {retrieved.employee.name}")
    print(f"   Period: {retrieved.period_start} to {retrieved.period_end}")
    
    # Clean up
    payroll.delete()
    print(f"\n✅ Test record deleted")
    
except Exception as e:
    print(f"\n❌ ERROR: {e}")
    import traceback
    traceback.print_exc()
