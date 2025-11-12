from django.shortcuts import render, redirect
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import Personnel, Department, Position, Shift, EmploymentDetails, Identification
from datetime import datetime
import re


def generate_department_code(department_name):
    """
    Generate department code abbreviation from department name.
    Examples:
    - Information Technology -> IT
    - Human Resources -> HR
    - Sales -> SA
    - Accounting -> AC
    """
    name = department_name.upper().strip()

    # Common department abbreviations
    dept_abbreviations = {
        'INFORMATION TECHNOLOGY': 'IT',
        'HUMAN RESOURCES': 'HR',
        'ACCOUNTING': 'AC',
        'FINANCE': 'FN',
        'SALES': 'SA',
        'MARKETING': 'MK',
        'OPERATIONS': 'OP',
        'PRODUCTION': 'PR',
        'QUALITY ASSURANCE': 'QA',
        'RESEARCH AND DEVELOPMENT': 'RD',
        'CUSTOMER SERVICE': 'CS',
        'ADMINISTRATION': 'AD',
        'PURCHASING': 'PU',
        'DELIVERY': 'DL',
        'MANAGEMENT': 'MG',
        'MAINTENANCE': 'MT',
        'SECURITY': 'SC',
        'WAREHOUSE': 'WH',
    }

    # Check for exact match first
    if name in dept_abbreviations:
        return dept_abbreviations[name]

    # Check for partial matches
    for full_name, abbrev in dept_abbreviations.items():
        if full_name in name or name in full_name:
            return abbrev

    # Fallback: use first two letters or first letter of each word
    words = name.split()
    if len(words) >= 2:
        return ''.join(word[0] for word in words[:2])
    else:
        return name[:2] if len(name) >= 2 else name


def generate_position_code(position_name):
    """
    Generate position code abbreviation from position name.
    Handles special characters and creates meaningful abbreviations.
    Examples:
    - Software Developer -> SD
    - Sales & Marketing Executives -> SME
    - Human Resources Manager -> HM
    - Quality Assurance/Testing -> QAT
    """
    # Clean the position name - remove special characters and normalize
    import re
    name = position_name.upper().strip()

    # Remove special characters and replace with spaces
    name = re.sub(r'[&/\-.,;:()[\]{}|\\~`!@#$%^*+=<>?]', ' ', name)
    # Clean up multiple spaces
    name = re.sub(r'\s+', ' ', name).strip()

    # Common position abbreviations (including cleaned versions)
    position_abbreviations = {
        'SOFTWARE DEVELOPER': 'SD',
        'SOFTWARE ENGINEER': 'SE',
        'SYSTEM ADMINISTRATOR': 'SA',
        'DATABASE ADMINISTRATOR': 'DA',
        'WEB DEVELOPER': 'WD',
        'MOBILE DEVELOPER': 'MD',
        'HUMAN RESOURCES MANAGER': 'HM',
        'HR SPECIALIST': 'HS',
        'RECRUITER': 'RC',
        'ACCOUNTANT': 'AC',
        'ACCOUNTING CLERK': 'CL',
        'BOOKKEEPER': 'BK',
        'FINANCIAL ANALYST': 'FA',
        'SALES REPRESENTATIVE': 'SR',
        'SALES MANAGER': 'SM',
        'SALES MARKETING EXECUTIVES': 'SME',  # Fixed: Sales & Marketing Executives
        'SALES MARKETING EXECUTIVE': 'SME',
        'SALES AND MARKETING EXECUTIVE': 'SME',
        'SALES AND MARKETING EXECUTIVES': 'SME',
        'MARKETING SPECIALIST': 'MS',
        'MARKETING MANAGER': 'MM',
        'MARKETING EXECUTIVE': 'ME',
        'CUSTOMER SERVICE REPRESENTATIVE': 'CR',
        'CUSTOMER SERVICE MANAGER': 'CM',
        'OPERATIONS MANAGER': 'OM',
        'PRODUCTION SUPERVISOR': 'PS',
        'QUALITY ASSURANCE SPECIALIST': 'QS',
        'QUALITY ASSURANCE TESTING': 'QAT',
        'QUALITY ASSURANCE TESTER': 'QAT',
        'ADMINISTRATIVE ASSISTANT': 'AA',
        'EXECUTIVE ASSISTANT': 'EA',
        'OFFICE MANAGER': 'OF',
        'GENERAL MANAGER': 'GM',
        'PROJECT MANAGER': 'PM',
        'TEAM LEADER': 'TL',
        'SUPERVISOR': 'SV',
        'COORDINATOR': 'CO',
        'ANALYST': 'AN',
        'SPECIALIST': 'SP',
        'TECHNICIAN': 'TC',
        'ENGINEER': 'EN',
        'DEVELOPER': 'DV',
        'MANAGER': 'MG',
        'ASSISTANT': 'AS',
        'CLERK': 'CK',
        'OFFICER': 'OF',
        'EXECUTIVE': 'EX',
        'DIRECTOR': 'DR',
        'VICE PRESIDENT': 'VP',
        'PRESIDENT': 'PR',
        'CHIEF EXECUTIVE OFFICER': 'CEO',
        'CHIEF TECHNOLOGY OFFICER': 'CTO',
        'CHIEF FINANCIAL OFFICER': 'CFO',
    }

    # Check for exact match first
    if name in position_abbreviations:
        return position_abbreviations[name]

    # Check for partial matches (contains key phrases)
    for full_name, abbrev in position_abbreviations.items():
        if full_name in name:
            return abbrev

    # Check for key words in the position name
    for keyword, abbrev in position_abbreviations.items():
        if keyword in name:
            return abbrev

    # Enhanced fallback logic for multi-word positions
    words = [word for word in name.split() if len(word) > 1]  # Filter out single letters

    if len(words) >= 3:
        # For 3+ words, use first letter of first 3 words
        return ''.join(word[0] for word in words[:3])
    elif len(words) == 2:
        # For 2 words, use first letter of each
        return ''.join(word[0] for word in words[:2])
    elif len(words) == 1:
        # For single word, use first 2-3 letters
        word = words[0]
        if len(word) >= 3:
            return word[:3]
        else:
            return word[:2] if len(word) >= 2 else word
    else:
        # Fallback for edge cases
        return 'GEN'


@require_POST
def employee_add(request):
    try:
        # Get form data - handle separate name fields
        first_name = request.POST.get('first_name', '').strip()
        middle_name = request.POST.get('middle_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        
        # Combine names into full name
        name_parts = [first_name]
        if middle_name:
            name_parts.append(middle_name)
        name_parts.append(last_name)
        name = ' '.join(name_parts)
        
        # Also check if 'name' field was sent (for backward compatibility)
        if not name.strip():
            name = request.POST.get('name', '').strip()
        
        employee_id = request.POST.get('employee_id', '').strip()
        birthdate = request.POST.get('birthdate')
        birth_place = request.POST.get('birth_place', '').strip()
        present_address = request.POST.get('present_address', '').strip()
        provincial_address = request.POST.get('provincial_address', '').strip()
        marital_status = request.POST.get('marital_status')
        spouse_name = request.POST.get('spouse_name', '').strip()
        
        # Contact information
        contact_number = request.POST.get('contact_number', '').strip()
        emergency_contact_name = request.POST.get('emergency_contact_name', '').strip()
        emergency_contact_number = request.POST.get('emergency_contact_number', '').strip()
        
        # Employment details
        department_id = request.POST.get('department')
        position_id = request.POST.get('position')
        date_hired = request.POST.get('date_hired')
        latest_evaluation = request.POST.get('latest_evaluation')
        basic_salary = request.POST.get('basic_salary')
        shift_id = request.POST.get('shift')
        biometrics_id = request.POST.get('biometrics_id', '').strip()
        
        # Government IDs
        sss_number = request.POST.get('sss_number', '').strip()
        philhealth = request.POST.get('philhealth', '').strip()
        pag_ibig = request.POST.get('pag_ibig', '').strip()
        tin = request.POST.get('tin', '').strip()
        
        # Validation
        errors = []
        
        # Required field validation
        if not first_name:
            errors.append('First name is required.')
        if not last_name:
            errors.append('Last name is required.')
        if not name.strip():
            errors.append('Full name is required.')
        if not birthdate:
            errors.append('Birthdate is required.')
        if not birth_place:
            errors.append('Place of birth is required.')
        if not present_address:
            errors.append('Present address is required.')
        if not marital_status:
            errors.append('Civil status is required.')
        if marital_status == 'Married' and not spouse_name:
            errors.append('Spouse name is required for married employees.')
        if not contact_number:
            errors.append('Mobile number is required.')
        if not emergency_contact_name:
            errors.append('Emergency contact name is required.')
        if not emergency_contact_number:
            errors.append('Emergency contact number is required.')
        if not department_id:
            errors.append('Department is required.')
        if not position_id:
            errors.append('Position is required.')
        if not date_hired:
            errors.append('Date hired is required.')
        if not basic_salary:
            errors.append('Salary rate is required.')
        if not shift_id:
            errors.append('Shift schedule is required.')
        # Biometrics ID, SSS, PhilHealth, Pag-IBIG, and TIN are now optional
        # (Removed required validation as per thesis adviser feedback)
        
        # Age validation (must be at least 18)
        if birthdate:
            try:
                birth_date = datetime.strptime(birthdate, '%Y-%m-%d').date()
                today = timezone.now().date()
                age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
                if age < 18:
                    errors.append('Employee must be at least 18 years old.')
            except ValueError:
                errors.append('Invalid birthdate format.')
        
        # Date hired validation (cannot be in the future)
        if date_hired:
            try:
                hired_date = datetime.strptime(date_hired, '%Y-%m-%d').date()
                if hired_date > timezone.now().date():
                    errors.append('Date hired cannot be in the future.')
            except ValueError:
                errors.append('Invalid date hired format.')
        
        # Mobile number validation
        if contact_number and not re.match(r'^09[0-9]{9}$', contact_number):
            errors.append('Mobile number must be 11 digits starting with 09.')
        if emergency_contact_number and not re.match(r'^09[0-9]{9}$', emergency_contact_number):
            errors.append('Emergency contact number must be 11 digits starting with 09.')
        
        # SSS number validation (only if provided)
        if sss_number and not re.match(r'^[0-9]{2}-[0-9]{7}-[0-9]{1}$', sss_number):
            errors.append('SSS number format should be: ##-#######-# (e.g., 34-1234567-8)')

        # Check for unique employee ID if provided
        if employee_id and Personnel.objects.filter(employee_id=employee_id).exists():
            errors.append('Employee ID already exists.')

        # Check for unique biometrics ID (only if provided)
        if biometrics_id and EmploymentDetails.objects.filter(biometrics_id=biometrics_id).exists():
            errors.append('Biometrics ID already exists.')
        
        if errors:
            return JsonResponse({'status': 'error', 'message': '; '.join(errors)})
        
        # Auto-generate employee ID if not provided
        # New format: [Department]-[Designation]-[DateHired]-[Sequential]
        # Example: IT-SD-250708-001
        if not employee_id:
            try:
                department = Department.objects.get(id=department_id)
                position = Position.objects.get(id=position_id)

                # 1. Department Code (abbreviation)
                dept_code = generate_department_code(department.name)

                # 2. Designation Code (position abbreviation)
                designation_code = generate_position_code(position.position_name)

                # 3. Date Hired (YYMMDD format)
                if date_hired:
                    hired_date = datetime.strptime(date_hired, '%Y-%m-%d').date()
                    date_code = hired_date.strftime('%y%m%d')
                else:
                    # Use current date if date_hired not provided
                    date_code = timezone.now().strftime('%y%m%d')

                # 4. Sequential number (count employees with same dept-designation-date)
                prefix = f"{dept_code}-{designation_code}-{date_code}"
                existing = Personnel.objects.filter(employee_id__startswith=prefix).count()
                sequence = f"{existing + 1:03d}"

                employee_id = f"{prefix}-{sequence}"

            except (Department.DoesNotExist, Position.DoesNotExist):
                # Fallback to generic ID
                date_code = timezone.now().strftime('%y%m%d')
                prefix = f"EMP-GEN-{date_code}"
                existing = Personnel.objects.filter(employee_id__startswith=prefix).count()
                sequence = f"{existing + 1:03d}"
                employee_id = f"{prefix}-{sequence}"
        
        # Create Personnel record
        personnel = Personnel(
            employee_id=employee_id,
            name=name,
            birthdate=datetime.strptime(birthdate, '%Y-%m-%d').date() if birthdate else None,
            birth_place=birth_place,
            present_address=present_address,
            provincial_address=provincial_address,
            marital_status=marital_status,
            spouse_name=spouse_name if marital_status == 'Married' else None,
            contact_number=contact_number,
            emergency_contact_name=emergency_contact_name,
            emergency_contact_number=emergency_contact_number
        )
        personnel.save()
        
        # Create EmploymentDetails record (default status is Probationary)
        try:
            department = Department.objects.get(id=department_id)
        except Department.DoesNotExist:
            department = None
            
        try:
            position = Position.objects.get(id=position_id)
        except Position.DoesNotExist:
            position = None
            
        try:
            shift = Shift.objects.get(id=shift_id)
        except Shift.DoesNotExist:
            shift = None
        
        employment_details = EmploymentDetails(
            personnel=personnel,
            department=department,
            position=position,
            status='Probationary',  # Default status for new employees
            date_hired=datetime.strptime(date_hired, '%Y-%m-%d').date() if date_hired else None,
            latest_evaluation=datetime.strptime(latest_evaluation, '%Y-%m-%d').date() if latest_evaluation else None,
            basic_salary=float(basic_salary) if basic_salary else 0.00,
            biometrics_id=biometrics_id if biometrics_id else None,
            shift=shift
        )
        employment_details.save()
        
        # Create Identification record (convert empty strings to None for database)
        identification = Identification(
            personnel=personnel,
            sss=sss_number if sss_number else None,
            philhealth=philhealth if philhealth else None,
            pag_ibig=pag_ibig if pag_ibig else None,
            tin=tin if tin else None
        )
        identification.save()

        # Create system account for the new employee
        from ui.views import create_employee_system_account
        system_account = create_employee_system_account(
            personnel,
            first_name=first_name,
            middle_name=middle_name,
            last_name=last_name
        )

        if system_account:
            return JsonResponse({
                'status': 'success',
                'message': f'Employee "{name}" added successfully with ID: {employee_id}. System account created with username: {system_account.username}'
            })
        else:
            return JsonResponse({
                'status': 'success',
                'message': f'Employee "{name}" added successfully with ID: {employee_id}. Note: System account creation failed - please contact IT.'
            })
        
    except Exception as e:
        return JsonResponse({
            'status': 'error', 
            'message': f'An error occurred: {str(e)}'
        })

def employee_add_form(request):
    """GET request - show form"""
    departments = Department.objects.all().order_by('name')
    positions = Position.objects.all().order_by('position_name')
    shifts = Shift.objects.all().order_by('name')
    
    context = {
        'departments': departments,
        'positions': positions,
        'shifts': shifts,
        'user': request.user
    }
    
    return render(request, 'ui/manage_employees.html', context)