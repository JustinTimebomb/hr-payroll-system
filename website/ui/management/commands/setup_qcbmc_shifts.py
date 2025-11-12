from django.core.management.base import BaseCommand
from ui.models import Shift, Department
from datetime import time

class Command(BaseCommand):
    help = 'Set up QCBMC shift schedules and assign to departments'

    def handle(self, *args, **options):
        self.stdout.write('Setting up QCBMC shift schedules...')
        
        # Create Production Shift (7:00 AM - 4:00 PM)
        production_shift, created = Shift.objects.get_or_create(
            name='Production Shift',
            defaults={
                'start_time': time(7, 0),  # 7:00 AM
                'end_time': time(16, 0),   # 4:00 PM
                'break_duration': 60,      # 1 hour break
                'grace_period_minutes': 5,
                'standard_hours': 8.00,
                'overtime_rate': 1.25,
                'department_type': 'production',
                'description': 'Standard production shift for Manufacturing, Maintenance, QA, and PDD departments'
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Production Shift: {production_shift}')
        else:
            self.stdout.write(f'✓ Production Shift already exists: {production_shift}')
        
        # Create Office Shift (8:00 AM - 5:00 PM)
        office_shift, created = Shift.objects.get_or_create(
            name='Office Shift',
            defaults={
                'start_time': time(8, 0),  # 8:00 AM
                'end_time': time(17, 0),   # 5:00 PM
                'break_duration': 60,      # 1 hour break
                'grace_period_minutes': 5,
                'standard_hours': 8.00,
                'overtime_rate': 1.25,
                'department_type': 'office',
                'description': 'Standard office shift for HR, Accounting, Sales, Purchasing, and Delivery departments'
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Office Shift: {office_shift}')
        else:
            self.stdout.write(f'✓ Office Shift already exists: {office_shift}')
        
        # Create Night Shift (for overtime periods)
        night_shift, created = Shift.objects.get_or_create(
            name='Night Shift',
            defaults={
                'start_time': time(22, 0),  # 10:00 PM
                'end_time': time(6, 0),     # 6:00 AM
                'break_duration': 60,       # 1 hour break
                'grace_period_minutes': 5,
                'standard_hours': 8.00,
                'overtime_rate': 1.25,
                'department_type': 'night',
                'description': 'Night shift for high production demand periods (overtime)'
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Night Shift: {night_shift}')
        else:
            self.stdout.write(f'✓ Night Shift already exists: {night_shift}')
        
        # Assign shifts to departments based on QCBMC business rules
        self.stdout.write('\nAssigning shifts to departments...')
        
        # Production departments get Production Shift (7AM-4PM)
        production_dept_names = [
            'Production', 'Manufacturing', 'Maintenance', 'QA', 'Quality Assurance', 
            'PDD', 'Product Development', 'Operations'
        ]
        
        for dept_name in production_dept_names:
            try:
                dept = Department.objects.get(name__icontains=dept_name)
                if not dept.shift:
                    dept.shift = production_shift
                    dept.save()
                    self.stdout.write(f'✓ Assigned Production Shift to {dept.name}')
                else:
                    self.stdout.write(f'• {dept.name} already has shift: {dept.shift.name}')
            except Department.DoesNotExist:
                self.stdout.write(f'• Department "{dept_name}" not found')
            except Department.MultipleObjectsReturned:
                depts = Department.objects.filter(name__icontains=dept_name)
                for dept in depts:
                    if not dept.shift:
                        dept.shift = production_shift
                        dept.save()
                        self.stdout.write(f'✓ Assigned Production Shift to {dept.name}')
        
        # Office departments get Office Shift (8AM-5PM)
        office_dept_names = [
            'HR', 'Human Resources', 'Accounting', 'Finance', 'Sales', 
            'Purchasing', 'Delivery', 'Administration', 'IT', 'Management'
        ]
        
        for dept_name in office_dept_names:
            try:
                dept = Department.objects.get(name__icontains=dept_name)
                if not dept.shift:
                    dept.shift = office_shift
                    dept.save()
                    self.stdout.write(f'✓ Assigned Office Shift to {dept.name}')
                else:
                    self.stdout.write(f'• {dept.name} already has shift: {dept.shift.name}')
            except Department.DoesNotExist:
                self.stdout.write(f'• Department "{dept_name}" not found')
            except Department.MultipleObjectsReturned:
                depts = Department.objects.filter(name__icontains=dept_name)
                for dept in depts:
                    if not dept.shift:
                        dept.shift = office_shift
                        dept.save()
                        self.stdout.write(f'✓ Assigned Office Shift to {dept.name}')
        
        # Show summary
        self.stdout.write('\n' + '='*50)
        self.stdout.write('QCBMC Shift Schedule Summary:')
        self.stdout.write('='*50)
        
        for shift in Shift.objects.all():
            dept_count = shift.departments.count()
            self.stdout.write(f'{shift.name}:')
            self.stdout.write(f'  Time: {shift.start_time.strftime("%I:%M %p")} - {shift.end_time.strftime("%I:%M %p")}')
            self.stdout.write(f'  Grace Period: {shift.grace_period_minutes} minutes')
            self.stdout.write(f'  Standard Hours: {shift.standard_hours}')
            self.stdout.write(f'  Overtime Rate: {shift.overtime_rate}x')
            self.stdout.write(f'  Departments: {dept_count}')
            if dept_count > 0:
                dept_names = [dept.name for dept in shift.departments.all()]
                self.stdout.write(f'    - {", ".join(dept_names)}')
            self.stdout.write('')
        
        self.stdout.write(self.style.SUCCESS('✅ QCBMC shift schedules setup completed!'))
