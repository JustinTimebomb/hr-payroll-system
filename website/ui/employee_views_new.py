from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import EmploymentDetails, Department, Position, Shift, ReferenceTable

@login_required
def employee_list(request):
    """Handle both active and archived employee lists"""
    show_archived = request.GET.get('archived', '0') == '1'
    
    if show_archived:
        # Show archived employees
        archived_employees = EmploymentDetails.objects.select_related(
            'personnel', 'position', 'department'
        ).filter(personnel__is_archived=True).order_by('personnel__name')
        
        context = {
            'archived_employees': archived_employees,
            'user': request.user
        }
        return render(request, 'ui/archived_employees.html', context)
    else:
        # Show active employees (main manage_employees page)
        employees = EmploymentDetails.objects.select_related(
            'personnel', 'position', 'department'
        ).filter(personnel__is_archived=False).order_by('personnel__name')
        
        # Get data needed for the add employee form
        departments = Department.objects.all().order_by('name')
        positions = Position.objects.all().order_by('position_name')
        shifts = Shift.objects.all().order_by('name')

        # Get reference table values
        basic_salary_rate = ReferenceTable.get_current_basic_salary_rate()
        minimum_wage = ReferenceTable.get_current_minimum_wage()

        context = {
            'employees': employees,
            'departments': departments,
            'positions': positions,
            'shifts': shifts,
            'basic_salary_rate': basic_salary_rate,
            'minimum_wage': minimum_wage,
            'user': request.user
        }
        return render(request, 'ui/manage_employees.html', context)