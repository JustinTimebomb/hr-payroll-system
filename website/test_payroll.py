#!/usr/bin/env python
import os
import sys
import django

# Add the project directory to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Set up Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from ui.models import Personnel, Payroll
from datetime import date

def test_payroll_creation():
    """Test if we can create a payroll record"""
    try:
        # Get first employee
        employee = Personnel.objects.first()
        if not employee:
            print("No employees found in database")
            return False
            
        print(f"Testing with employee: {employee.name}")
        
        # Create a test payroll record
        payroll = Payroll.objects.create(
            employee=employee,
            period_start=date(2024, 1, 1),
            period_end=date(2024, 1, 15),
            basic_pay=15000.00,
            allowances=2000.00,
            overtime_pay=1000.00,
            gross_pay=18000.00,
            regular_hours=80.00,
            overtime_hours=10.00,
            late_hours=2.00,
            sss_contribution=720.00,
            philhealth_contribution=450.00,
            pagibig_contribution=200.00,
            st_peter_benefit=100.00,
            late_deduction=250.00,
            total_deductions=1720.00,
            net_pay=16280.00,
            status='computed'
        )
        
        print(f"Payroll record created successfully: {payroll}")
        print(f"Payroll ID: {payroll.id}")
        print(f"Status: {payroll.status}")
        
        # Clean up
        payroll.delete()
        print("Test payroll record deleted")
        
        return True
        
    except Exception as e:
        print(f"Error creating payroll record: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_payroll_query():
    """Test if we can query payroll records"""
    try:
        payrolls = Payroll.objects.all()
        print(f"Found {payrolls.count()} payroll records")

        for payroll in payrolls[:5]:  # Show first 5
            print(f"- {payroll.employee.name}: {payroll.period_start} to {payroll.period_end} (Status: {payroll.status})")

        return True

    except Exception as e:
        print(f"Error querying payroll records: {e}")
        import traceback
        traceback.print_exc()
        return False

def create_sample_payroll_data():
    """Create sample payroll data to test the reports"""
    try:
        from decimal import Decimal
        from datetime import datetime, timedelta

        # Get all employees
        employees = Personnel.objects.all()[:3]  # Get first 3 employees

        if not employees:
            print("No employees found")
            return False

        print(f"Creating sample payroll data for {len(employees)} employees...")

        # Calculate current period dates based on today
        today = date.today()
        if today.day <= 15:
            start_date = today.replace(day=1)
            end_date = today.replace(day=15)
        else:
            start_date = today.replace(day=16)
            # Get last day of current month
            next_month = today.replace(day=28) + timedelta(days=4)
            end_date = next_month - timedelta(days=next_month.day)

        print(f"Using period: {start_date} to {end_date}")

        for i, employee in enumerate(employees):
            # Create payroll record for current period
            payroll = Payroll.objects.create(
                employee=employee,
                period_start=start_date,
                period_end=end_date,
                basic_pay=Decimal(15000 + (i * 2000)),  # Different salaries
                allowances=Decimal(2000),
                overtime_pay=Decimal(1000 + (i * 500)),
                gross_pay=Decimal(18000 + (i * 2500)),
                regular_hours=Decimal(80),
                overtime_hours=Decimal(10 + i),
                late_hours=Decimal(2),
                sss_contribution=Decimal(720),
                philhealth_contribution=Decimal(450),
                pagibig_contribution=Decimal(200),
                st_peter_benefit=Decimal(100),
                late_deduction=Decimal(250),
                total_deductions=Decimal(1720),
                net_pay=Decimal(16280 + (i * 2500)),
                status='computed'
            )

            print(f"Created payroll for {employee.name}: ₱{payroll.net_pay}")

        print("Sample payroll data created successfully!")
        return True

    except Exception as e:
        print(f"Error creating sample payroll data: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    print("Testing Payroll System...")
    print("=" * 50)
    
    print("\n1. Testing Payroll Creation:")
    test_payroll_creation()
    
    print("\n2. Testing Payroll Query:")
    test_payroll_query()

    print("\n3. Clearing Old Payroll Data:")
    Payroll.objects.all().delete()
    print("Old payroll data cleared")

    print("\n4. Creating Sample Payroll Data:")
    create_sample_payroll_data()

    print("\n5. Final Payroll Query:")
    test_payroll_query()

    print("\nTest completed!")
