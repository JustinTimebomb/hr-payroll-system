# This file contains the fixed position handling code to resolve the ValueError issue
# Copy and paste these functions into views.py to replace the existing ones

def employee_add(request):
    if request.method == 'POST':
        # Get form data
        name = request.POST.get('name')
        employee_id = request.POST.get('employee_id')
        birthdate = request.POST.get('birthdate')
        birth_place = request.POST.get('birth_place')
        present_address = request.POST.get('present_address')
        provincial_address = request.POST.get('provincial_address')
        marital_status = request.POST.get('marital_status')
        spouse_name = request.POST.get('spouse_name')
        
        # Employment details
        department_id = request.POST.get('department')
        position_id = request.POST.get('position')
        status = request.POST.get('status')
        date_hired = request.POST.get('date_hired')
        latest_evaluation = request.POST.get('latest_evaluation')
        basic_salary = request.POST.get('basic_salary')
        shift_id = request.POST.get('shift')
        biometrics_id = request.POST.get('biometrics_id')
        
        # Get department object if ID is provided
        department = None
        if department_id:
            try:
                # Try to convert to integer for ID lookup
                department_id_int = int(department_id)
                department = Department.objects.get(id=department_id_int)
            except (ValueError, Department.DoesNotExist):
                # If conversion fails or department doesn't exist, pass
                pass
        
        # Validate required fields
        if not name:
            messages.error(request, 'Employee name is required.')
            return redirect('employee_add')
        
        if not basic_salary:
            messages.error(request, 'Salary rate is required.')
            return redirect('employee_add')
        
        # Auto-generate employee ID if not provided
        if not employee_id:
            # New format: [DeptCode][YY][MM]-[###]
            now = timezone.now()
            year_month = now.strftime('%y%m')
            
            # Get department code (first letter of department name)
            dept_code = 'X'  # Default if no department
            if department:
                # Use first letter of department name
                dept_code = department.name[0].upper()
                
                # Check for duplicates and use first two letters if needed
                other_depts = Department.objects.filter(name__startswith=department.name[0])
                if other_depts.count() > 1 and len(department.name) > 1:
                    dept_code = department.name[:2].upper()
            
            prefix = f"{dept_code}{year_month}"
            # Count existing employees with this prefix for the month
            existing = Personnel.objects.filter(employee_id__startswith=prefix).count()
            sequence = f"{existing + 1:03d}"
            employee_id = f"{prefix}-{sequence}"
        
        # Create Personnel record
        personnel = Personnel(
            name=name,
            employee_id=employee_id,
            birthdate=birthdate if birthdate else None,
            birth_place=birth_place,
            present_address=present_address,
            provincial_address=provincial_address,
            marital_status=marital_status,
            spouse_name=spouse_name
        )
        personnel.save()
        
        # Create EmploymentDetails record
        # Handle department (already done above)
        
        # Handle position
        position = None
        if position_id:
            try:
                # Try to convert to integer for ID lookup
                position_id_int = int(position_id)
                position = Position.objects.get(id=position_id_int)
            except (ValueError, Position.DoesNotExist):
                # If conversion fails or position doesn't exist by ID, treat as a name
                position_name = position_id
                if position_name:
                    position, created = Position.objects.get_or_create(position_name=position_name)
            
        try:
            shift = Shift.objects.get(id=shift_id) if shift_id else None
        except Shift.DoesNotExist:
            shift = None
        
        employment_details = EmploymentDetails(
            personnel=personnel,
            department=department,
            position=position,
            status=status,
            date_hired=date_hired if date_hired else None,
            latest_evaluation=latest_evaluation if latest_evaluation else None,
            basic_salary=basic_salary,
            biometrics_id=biometrics_id,
            shift=shift
        )
        employment_details.save()
        
        messages.success(request, f'Employee "{name}" added successfully with ID: {employee_id}')
        return redirect('employee_maintenance')
    
    # GET request - show form
    departments = Department.objects.all().order_by('name')
    positions = Position.objects.all().order_by('position_name')
    shifts = Shift.objects.all().order_by('name')
    
    context = {
        'departments': departments,
        'positions': positions,
        'shifts': shifts,
        'user': request.user
    }
    
    return render(request, 'ui/employee_form.html', context)

# Fix for add_employees function
def add_employees(request):
    if request.method == 'POST':
        # Personnel
        name = request.POST.get('name')
        birthdate = request.POST.get('birthdate')
        
        # Ensure all dates are in YYYY-MM-DD format
        # This handles both MM/DD/YYYY format and existing YYYY-MM-DD format
        def format_date(date_str):
            if not date_str:
                return None
                
            # Already in YYYY-MM-DD format
            if date_str and len(date_str) == 10 and date_str[4] == '-' and date_str[7] == '-':
                return date_str
                
            # Handle MM/DD/YYYY format
            if date_str and '/' in date_str:
                try:
                    month, day, year = date_str.split('/')
                    return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
                except ValueError:
                    pass
            
            # Return None for invalid formats to avoid validation errors
            return None
        
        # Format all dates
        birthdate = format_date(birthdate)
        
        birth_place = request.POST.get('birth_place')
        present_address = request.POST.get('present_address')
        provincial_address = request.POST.get('provincial_address')
        marital_status = request.POST.get('marital_status')
        spouse_name = request.POST.get('spouse_name')
        
        # Get department if specified
        department = None
        department_id = request.POST.get('department')
        if department_id:
            try:
                # Try to convert to integer for ID lookup
                department_id_int = int(department_id)
                department = Department.objects.get(id=department_id_int)
            except (ValueError, Department.DoesNotExist):
                # If conversion fails or department doesn't exist, pass
                pass

        # Generate employee ID with new format: [DeptCode][YY][MM]-[###]
        now = timezone.now()
        year_month = now.strftime('%y%m')
        
        # Get department code (first letter of department name)
        dept_code = 'X'  # Default if no department
        if department:
            # Use first letter of department name
            dept_code = department.name[0].upper()
            
            # Check for duplicates and use first two letters if needed
            other_depts = Department.objects.filter(name__startswith=department.name[0])
            if other_depts.count() > 1 and len(department.name) > 1:
                dept_code = department.name[:2].upper()
        
        prefix = f"{dept_code}{year_month}"
        # Count existing employees with this prefix for the month
        existing = Personnel.objects.filter(employee_id__startswith=prefix).count()
        sequence = f"{existing + 1:03d}"
        employee_id = f"{prefix}-{sequence}"
        
        personnel = Personnel.objects.create(
            name=name,
            employee_id=employee_id,
            birthdate=birthdate,
            birth_place=birth_place,
            present_address=present_address,
            provincial_address=provincial_address,
            marital_status=marital_status,
            spouse_name=spouse_name,
            date_added=timezone.now()  # Use the current date and time
        )

        # Employment Details
        position_id = request.POST.get('position')
        position = None
        if position_id:
            try:
                # Try to convert to integer for ID lookup
                position_id_int = int(position_id)
                position = Position.objects.get(id=position_id_int)
            except (ValueError, Position.DoesNotExist):
                # If conversion fails or position doesn't exist by ID, treat as a name
                position_name = position_id
                if position_name:
                    position, created = Position.objects.get_or_create(position_name=position_name)
        
        # Always set status to Contractual for new employees
        status = "Contractual"
        
        # Get and format date fields
        date_hired = format_date(request.POST.get('date_hired'))
        latest_evaluation = format_date(request.POST.get('latest_evaluation'))
        basic_salary = request.POST.get('basic_salary')
        
        # Get contact number (removing the +63 prefix that's added in the UI)
        contact_number = request.POST.get('contact_number')
        if contact_number:
            contact_number = '+63' + contact_number

        EmploymentDetails.objects.create(
            personnel=personnel,
            department=department,
            position=position,
            status=status,
            date_hired=date_hired,
            latest_evaluation=latest_evaluation,
            basic_salary=basic_salary
        )

        # Identifications
        sss = request.POST.get('sss')
        philhealth = request.POST.get('philhealth')
        pag_ibig = request.POST.get('pag_ibig')
        tin = request.POST.get('tin')

        Identification.objects.create(
            personnel=personnel,
            sss=sss,
            philhealth=philhealth,
            pag_ibig=pag_ibig,
            tin=tin
        )

        # Parent Details
        father_name = request.POST.get('father_name')
        mother_name = request.POST.get('mother_name')

        Parent.objects.create(
            personnel=personnel,
            father_name=father_name,
            mother_name=mother_name
        )

        # Dependents
        dependent_names = request.POST.getlist('dependent_name[]')
        dependent_ages = request.POST.getlist('dependent_age[]')
        dependent_relations = request.POST.getlist('dependent_relation[]')

        # Process dependents if any
        if dependent_names:
            for i in range(len(dependent_names)):
                if dependent_names[i]:  # Only create if name is provided
                    Dependent.objects.create(
                        personnel=personnel,
                        name=dependent_names[i],
                        age=dependent_ages[i] if i < len(dependent_ages) and dependent_ages[i] else None,
                        relation=dependent_relations[i] if i < len(dependent_relations) and dependent_relations[i] else None
                    )

        # Employment History
        company_name = request.POST.get('company_name')
        company_address = request.POST.get('company_address')
        company_contact = request.POST.get('company_contact')
        company_year = request.POST.get('company_year')

        # Only create employment history if company name is provided
        if company_name:
            # Convert year to integer if possible
            if company_year and company_year.isdigit():
                company_year = int(company_year)
            else:
                # Default to current year if not provided
                company_year = timezone.now().year

            EmploymentHistory.objects.create(
                personnel=personnel,
                company_name=company_name,
                job_title=position_name if 'position_name' in locals() else None,
                address=company_address,
                start_year=company_year,
                contact_number=company_contact
            )

    date_filter = request.GET.get('date_filter')
    if date_filter:
        date_filter = datetime.datetime.strptime(date_filter, '%Y-%m-%d').date()
        employees = EmploymentDetails.objects.select_related('personnel', 'position', 'department').filter(personnel__date_added__date=date_filter)
    else:
        employees = EmploymentDetails.objects.select_related('personnel', 'position', 'department').all()    
    
    # Get all departments for the dropdown
    departments = Department.objects.all().order_by('name')

    return render(request, 'ui/add_employees.html', {
        'employees': employees,
        'departments': departments
    })
