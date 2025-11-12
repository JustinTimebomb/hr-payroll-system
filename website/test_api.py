#!/usr/bin/env python
import os
import sys
import django

# Add the project directory to the Python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Set up Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.test import RequestFactory
from django.contrib.auth import get_user_model
from ui.views import generate_report_api
from ui.models import Personnel, Payroll
import json

def test_generate_report_api():
    """Test the generate_report_api function directly"""
    try:
        # Create a request factory
        factory = RequestFactory()
        
        # Create a test user
        User = get_user_model()
        user = User.objects.filter(role='admin').first()
        if not user:
            user = User.objects.filter(is_superuser=True).first()
        if not user:
            print("No admin user found")
            return False
            
        print(f"Testing with user: {user.username}")
        
        # Create a GET request to the API
        request = factory.get('/api/reports/generate/?pay_period=current')
        request.user = user
        
        # Call the API function
        response = generate_report_api(request)
        
        print(f"Response status: {response.status_code}")
        
        if response.status_code == 200:
            # Parse the JSON response
            data = json.loads(response.content)
            
            print("API Response:")
            print(f"- Payroll Summary Records: {len(data.get('payroll_summary', []))}")
            
            for record in data.get('payroll_summary', [])[:3]:  # Show first 3
                print(f"  * {record.get('employee_name')}: ₱{record.get('gross_pay')} -> ₱{record.get('net_pay')}")
                
            print(f"- Summary Metrics: {data.get('summary_metrics', {})}")
            
            return True
        else:
            print(f"API returned error: {response.content}")
            return False
            
    except Exception as e:
        print(f"Error testing API: {e}")
        import traceback
        traceback.print_exc()
        return False

def test_payroll_data_exists():
    """Check if payroll data exists in database"""
    try:
        payrolls = Payroll.objects.all()
        print(f"Total payroll records in database: {payrolls.count()}")
        
        if payrolls.exists():
            print("Sample payroll records:")
            for payroll in payrolls[:3]:
                print(f"- {payroll.employee.name}: {payroll.period_start} to {payroll.period_end}")
                print(f"  Gross: ₱{payroll.gross_pay}, Net: ₱{payroll.net_pay}, Status: {payroll.status}")
                
        return payrolls.exists()
        
    except Exception as e:
        print(f"Error checking payroll data: {e}")
        return False

if __name__ == "__main__":
    print("Testing Payroll API...")
    print("=" * 50)
    
    print("\n1. Checking Payroll Data:")
    has_data = test_payroll_data_exists()
    
    if has_data:
        print("\n2. Testing Generate Report API:")
        test_generate_report_api()
    else:
        print("\nNo payroll data found. Run test_payroll.py first to create sample data.")
    
    print("\nAPI Test completed!")
