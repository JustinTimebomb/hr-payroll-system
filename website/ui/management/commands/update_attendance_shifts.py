from django.core.management.base import BaseCommand
from ui.models import Attendance, EmploymentDetails
from django.db.models import Q

class Command(BaseCommand):
    help = 'Updates existing attendance records with shift information and calculates worked hours'

    def handle(self, *args, **options):
        # Get all attendance records that don't have worked hours calculated
        attendance_records = Attendance.objects.filter(
            Q(worked_hours__isnull=True) |
            Q(overtime_hours__isnull=True) |
            Q(night_diff_hours__isnull=True)
        )
        
        total_records = attendance_records.count()
        updated_records = 0
        with_shift = 0
        without_shift = 0
        
        self.stdout.write(f"Found {total_records} attendance records to update")
        
        # Process each attendance record
        for attendance in attendance_records:
            # Try to get employment details for the personnel
            try:
                employment_details = EmploymentDetails.objects.get(personnel=attendance.personnel)
                
                # If department has a shift, assign it to attendance
                if employment_details.department and employment_details.department.shift:
                    attendance.shift = employment_details.department.shift
                    with_shift += 1
            except EmploymentDetails.DoesNotExist:
                # If no employment details, continue without shift
                without_shift += 1
            
            # Recalculate worked hours, overtime, and night differential
            # This will work even without a shift assigned
            attendance.calculate_status()
            attendance.calculate_worked_hours()
            attendance.save()
            
            updated_records += 1
            if updated_records % 50 == 0:
                self.stdout.write(f"Updated {updated_records}/{total_records} records...")
        
        self.stdout.write(self.style.SUCCESS(
            f"Successfully updated {updated_records} attendance records"
        ))
        self.stdout.write(f"  - {with_shift} records with shift information")
        self.stdout.write(f"  - {without_shift} records without shift information")
