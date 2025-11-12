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
