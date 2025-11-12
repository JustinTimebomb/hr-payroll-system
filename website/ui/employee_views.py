from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Personnel, EmploymentDetails

@login_required
def archived_employees_list(request):
    archived_employees = EmploymentDetails.objects.filter(
        personnel__is_archived=True
    ).select_related('personnel', 'position').order_by('-personnel__date_added')
    
    context = {
        'archived_employees': archived_employees,
        'user': request.user
    }
    return render(request, 'ui/archived_employees.html', context)
