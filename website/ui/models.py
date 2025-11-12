from django.db import models
from django.utils import timezone
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from datetime import datetime, time

class Personnel(models.Model):
    employee_id = models.CharField(max_length=30, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255, default='', blank=True)
    birthdate = models.DateField(null=True, blank=True)
    birth_place = models.CharField(max_length=255, null=True, blank=True)
    present_address = models.TextField(null=True, blank=True)
    provincial_address = models.TextField(null=True, blank=True)
    marital_status = models.CharField(max_length=10, choices=[
        ('Single', 'Single'),
        ('Married', 'Married'),
        ('Widowed', 'Widowed'),
        ('Separated', 'Separated'),
        ('Divorced', 'Divorced'),
        ('Other', 'Other')
    ], null=True, blank=True)
    spouse_name = models.CharField(max_length=255, null=True, blank=True)
    contact_number = models.CharField(max_length=20, null=True, blank=True)
    emergency_contact_name = models.CharField(max_length=255, null=True, blank=True)
    emergency_contact_number = models.CharField(max_length=20, null=True, blank=True)
    notes = models.TextField(null=True, blank=True, help_text="Notes or remarks for special cases")
    date_added = models.DateTimeField(auto_now_add=True)
    is_archived = models.BooleanField(default=False, help_text="Set to True if this employee is archived (not active)")
    # Link to system account (optional - not all employees may have accounts initially)
    system_account = models.OneToOneField('CustomUser', on_delete=models.SET_NULL, null=True, blank=True, related_name='personnel_record')
    
    # Fingerprint biometric fields
    fingerprint_template = models.BinaryField(null=True, blank=True, help_text="Stored fingerprint template (binary data)")
    fingerprint_image = models.ImageField(upload_to='fingerprints/', null=True, blank=True, help_text="Fingerprint image for display")
    fingerprint_registered_at = models.DateTimeField(null=True, blank=True, help_text="When fingerprint was registered")
    fingerprint_registered_by = models.ForeignKey('CustomUser', on_delete=models.SET_NULL, null=True, blank=True, related_name='registered_fingerprints', help_text="Who registered the fingerprint")

    def __str__(self):
        return self.name
    
    def has_fingerprint(self):
        """Check if employee has registered fingerprint"""
        return self.fingerprint_template is not None

class Position(models.Model):
    position_name = models.CharField(max_length=255, unique=True)
    description = models.TextField(null=True, blank=True)
    department = models.ForeignKey('Department', on_delete=models.SET_NULL, null=True, blank=True, related_name='positions')

    def __str__(self):
        return self.position_name

class CustomUserManager(BaseUserManager):
    def create_user(self, username, password=None, **extra_fields):
        if not username:
            raise ValueError('The Username field must be set')
        user = self.model(username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(username, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('hr', 'HR'),
        ('employee', 'Employee'),
    )
    first_name = models.CharField(max_length=50)
    middle_name = models.CharField(max_length=50, blank=True, null=True)
    last_name = models.CharField(max_length=50)
    username = models.CharField(max_length=50, unique=True)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default='employee')
    created_at = models.DateTimeField(auto_now_add=True)
    is_staff = models.BooleanField(default=False, help_text='Designates whether the user can log into this admin site.')
    is_active = models.BooleanField(default=True, help_text='Designates whether this user should be treated as active. Unselect this instead of deleting accounts.')
    objects = CustomUserManager()
    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []
    
    def __str__(self):
        return self.username

class Shift(models.Model):
    name = models.CharField(max_length=100)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_duration = models.IntegerField(default=60, help_text="Break duration in minutes")
    description = models.TextField(blank=True, null=True)

    # QCBMC specific fields
    grace_period_minutes = models.IntegerField(default=5, help_text="Grace period in minutes for late arrivals")
    standard_hours = models.DecimalField(max_digits=4, decimal_places=2, default=8.00, help_text="Standard working hours per day")
    overtime_rate = models.DecimalField(max_digits=5, decimal_places=4, default=1.25, help_text="Overtime multiplier (e.g., 1.25 for 25% extra)")

    # Department types that typically use this shift
    DEPARTMENT_TYPES = [
        ('production', 'Production Departments (7AM-4PM)'),
        ('office', 'Office Departments (8AM-5PM)'),
        ('night', 'Night Shift (Overtime)'),
    ]
    department_type = models.CharField(max_length=20, choices=DEPARTMENT_TYPES, default='office')

    def __str__(self):
        return f"{self.name} ({self.start_time.strftime('%I:%M %p')} - {self.end_time.strftime('%I:%M %p')})"

    def is_within_grace_period(self, actual_time):
        """Check if actual time is within grace period of start time"""
        from datetime import datetime, timedelta

        # Convert times to datetime for calculation
        today = datetime.now().date()
        start_datetime = datetime.combine(today, self.start_time)
        actual_datetime = datetime.combine(today, actual_time)

        # Calculate grace period end time
        grace_end = start_datetime + timedelta(minutes=self.grace_period_minutes)

        return actual_datetime <= grace_end

    def calculate_overtime_hours(self, total_hours):
        """Calculate overtime hours based on standard hours"""
        if total_hours > self.standard_hours:
            return total_hours - self.standard_hours
        return 0

    def has_night_hours(self):
        """Check if shift has hours that fall within night differential period (10:00 PM to 6:00 AM)"""
        night_start = time(22, 0)  # 10:00 PM
        night_end = time(6, 0)     # 6:00 AM

        # Convert to datetime.time objects if they aren't already
        start = self.start_time
        end = self.end_time

        # Check if shift crosses midnight
        if end < start:
            # Shift crosses midnight, check if any part falls in night hours
            return True
        else:
            # Check if shift overlaps with night hours
            return (start <= night_start and end > night_start) or \
                   (start >= night_start or start < night_end)

class Department(models.Model):
    PAYROLL_FREQUENCY_CHOICES = [
        ('Weekly', 'Weekly'),
        ('Semi-Monthly', 'Semi-Monthly'),
        ('Monthly', 'Monthly'),
    ]
    name = models.CharField(max_length=100)
    department_head = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='headed_department')
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True, related_name='departments')
    # Keeping these for backward compatibility
    shift_start = models.TimeField(null=True, blank=True)
    shift_end = models.TimeField(null=True, blank=True)
    payroll_frequency = models.CharField(
        max_length=20,
        choices=PAYROLL_FREQUENCY_CHOICES,
        null=True,
        blank=True,
        help_text="Payroll frequency for this department"
    )

    def __str__(self):
        return self.name

class EmploymentDetails(models.Model):
    STATUS_CHOICES = [
        ('Probationary', 'Probationary'),
        ('Regular', 'Regular'),
        ('Contractual', 'Contractual'),
    ]
    
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.SET_NULL)
    position = models.ForeignKey(Position, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='Probationary')
    date_hired = models.DateField(null=True, blank=True)
    latest_evaluation = models.DateField(null=True, blank=True)
    basic_salary = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    biometrics_id = models.CharField(max_length=50, null=True, blank=True)
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True, related_name='employees')

    def is_salary_below_minimum_wage(self):
        """Check if employee's salary is below minimum wage"""
        from .models import ReferenceTable  # Import here to avoid circular import
        minimum_wage = ReferenceTable.get_current_minimum_wage()
        return self.basic_salary < minimum_wage

    def get_effective_salary_rate(self):
        """Get the effective salary rate, defaulting to reference table if not set"""
        if self.basic_salary and self.basic_salary > 0:
            return self.basic_salary
        # If no salary set, use reference table default
        from .models import ReferenceTable  # Import here to avoid circular import
        return ReferenceTable.get_current_basic_salary_rate()

class Dependent(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    age = models.IntegerField()

class Parent(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    parent_type = models.CharField(max_length=6, choices=[('Mother', 'Mother'), ('Father', 'Father')])
    name = models.CharField(max_length=255)
    occupation = models.CharField(max_length=255, null=True, blank=True)
    contact_number = models.CharField(max_length=20, null=True, blank=True)

class Education(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    level = models.CharField(max_length=11, choices=[('Elementary', 'Elementary'), ('High School', 'High School'), ('College', 'College'), ('Other', 'Other')])
    school_name = models.CharField(max_length=255)
    other_skills = models.TextField(blank=True, null=True)

class EmploymentHistory(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    company_name = models.CharField(max_length=255)
    job_title = models.CharField(max_length=255)
    address = models.TextField(null=True, blank=True)
    start_year = models.IntegerField()
    end_year = models.IntegerField(null=True, blank=True)
    contact_number = models.CharField(max_length=20, null=True, blank=True)

class Identification(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    sss = models.CharField(max_length=20, null=True, blank=True)
    philhealth = models.CharField(max_length=20, null=True, blank=True)
    pag_ibig = models.CharField(max_length=20, null=True, blank=True)
    tin = models.CharField(max_length=20, null=True, blank=True)

class Attendance(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    date = models.DateField()
    time_in_1 = models.TimeField(null=True, blank=True)
    time_out_1 = models.TimeField(null=True, blank=True)
    time_in_2 = models.TimeField(null=True, blank=True)
    time_out_2 = models.TimeField(null=True, blank=True)
    time_in_3 = models.TimeField(null=True, blank=True)
    time_out_3 = models.TimeField(null=True, blank=True)
    shift = models.ForeignKey(Shift, on_delete=models.SET_NULL, null=True, blank=True, related_name='attendances')
    worked_hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Total worked hours calculated from time entries and shift")
    overtime_hours = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Overtime hours")
    
    STATUS_CHOICES = [
        ('present', 'Present'),
        ('absent', 'Absent'),
        ('late', 'Late'),
        ('half_day', 'Half Day'),
        ('on_leave', 'On Leave'),
    ]
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default='present')
    
    class Meta:
        unique_together = ['personnel', 'date']
        ordering = ['-date']
    
    def __str__(self):
        return f"{self.personnel.name} - {self.date}"

    def calculate_worked_hours(self):
        """Calculate total worked hours using QCBMC business rules"""
        from datetime import datetime, timedelta

        total_minutes = 0

        # Calculate minutes for main time slot only
        if self.time_in_1 and self.time_out_1:
            # Convert to minutes for precise calculation
            in_minutes = self.time_in_1.hour * 60 + self.time_in_1.minute
            out_minutes = self.time_out_1.hour * 60 + self.time_out_1.minute

            # Handle overnight shifts (time_out is next day)
            if out_minutes < in_minutes:
                out_minutes += 24 * 60  # Add 24 hours in minutes

            total_minutes += max(0, out_minutes - in_minutes)

        # Subtract break time (1 hour default, or shift-specific)
        break_minutes = 60  # Default 1 hour break
        if self.shift and hasattr(self.shift, 'break_duration'):
            break_minutes = self.shift.break_duration

        # Only subtract break if worked more than 4 hours
        if total_minutes > 240:  # 4 hours
            total_minutes = max(0, total_minutes - break_minutes)

        # Convert to hours
        total_hours = round(total_minutes / 60, 2)
        self.worked_hours = total_hours

        # Calculate overtime using QCBMC rules (8 hours standard, 25% overtime rate)
        standard_hours = 8.0
        if self.shift and hasattr(self.shift, 'standard_hours'):
            standard_hours = float(self.shift.standard_hours)

        if total_hours > standard_hours:
            self.overtime_hours = round(total_hours - standard_hours, 2)
        else:
            self.overtime_hours = 0.0

        return self.worked_hours

    def calculate_status(self):
        """Calculate attendance status based on QCBMC business rules"""
        # No time entries means absent
        if not self.time_in_1:
            self.status = 'absent'
            return self.status

        # Get shift information
        shift = self.shift
        if not shift:
            # Try to get shift from employee's department
            try:
                employment_details = EmploymentDetails.objects.get(personnel=self.personnel)
                if employment_details.department and employment_details.department.shift:
                    shift = employment_details.department.shift
                    self.shift = shift  # Update the record
            except EmploymentDetails.DoesNotExist:
                pass

        if shift:
            # Use shift-specific rules with grace period
            if shift.is_within_grace_period(self.time_in_1):
                self.status = 'present'
            else:
                self.status = 'late'
        else:
            # Default QCBMC rules if no shift assigned
            # Production: 7:00 AM, Office: 8:00 AM
            from datetime import time as dt_time

            # Check if employee is in production department (7:00 AM start)
            try:
                employment_details = EmploymentDetails.objects.get(personnel=self.personnel)
                dept_name = employment_details.department.name.lower() if employment_details.department else ''

                if any(prod_word in dept_name for prod_word in ['production', 'maintenance', 'qa', 'pdd']):
                    # Production shift: 7:00 AM with 5-minute grace period
                    grace_time = dt_time(7, 5)  # 7:05 AM
                    self.status = 'late' if self.time_in_1 > grace_time else 'present'
                else:
                    # Office shift: 8:00 AM with 5-minute grace period
                    grace_time = dt_time(8, 5)  # 8:05 AM
                    self.status = 'late' if self.time_in_1 > grace_time else 'present'
            except EmploymentDetails.DoesNotExist:
                # Default to office hours
                grace_time = dt_time(8, 5)  # 8:05 AM
                self.status = 'late' if self.time_in_1 > grace_time else 'present'

        return self.status

    def check_tardiness_pattern(self):
        """Check for tardiness patterns according to QCBMC policy"""
        from datetime import timedelta

        # Get the past 7 days including today
        end_date = self.date
        start_date = end_date - timedelta(days=6)

        # Get attendance records for the past week
        week_records = Attendance.objects.filter(
            personnel=self.personnel,
            date__range=[start_date, end_date]
        ).order_by('date')

        # Count consecutive late days
        consecutive_late = 0
        late_days_this_week = 0

        for record in week_records:
            if record.status == 'late':
                late_days_this_week += 1
                consecutive_late += 1
            else:
                consecutive_late = 0

        # QCBMC Policy: 3 consecutive late arrivals in a week triggers a memo
        needs_memo = consecutive_late >= 3

        return {
            'consecutive_late_days': consecutive_late,
            'late_days_this_week': late_days_this_week,
            'needs_memo': needs_memo,
            'week_start': start_date,
            'week_end': end_date
        }

    def get_payroll_impact(self):
        """Calculate payroll impact based on QCBMC rules"""
        impact = {
            'regular_hours': 0,
            'overtime_hours': 0,
            'overtime_pay_multiplier': 1.25,
            'tardiness_deduction': 0,
            'absence_deduction': 0
        }

        if self.status == 'absent':
            # Full day deduction
            standard_hours = 8.0
            if self.shift:
                standard_hours = float(self.shift.standard_hours)
            impact['absence_deduction'] = standard_hours
        else:
            # Regular and overtime hours
            if self.worked_hours:
                standard_hours = 8.0
                if self.shift:
                    standard_hours = float(self.shift.standard_hours)

                if self.worked_hours <= standard_hours:
                    impact['regular_hours'] = self.worked_hours
                else:
                    impact['regular_hours'] = standard_hours
                    impact['overtime_hours'] = self.worked_hours - standard_hours

                    if self.shift:
                        impact['overtime_pay_multiplier'] = float(self.shift.overtime_rate)

        return impact

    def save(self, *args, **kwargs):
        # Auto-calculate worked hours and status before saving
        self.calculate_worked_hours()
        self.calculate_status()
        super().save(*args, **kwargs)
    
    def calculate_status(self):
        """Calculate status based on time entries and assigned shift"""
        # No time entries means absent
        if not self.time_in_1:
            self.status = 'absent'
            return

        # If both time_in_1 and time_out_1 are missing, mark as absent
        if self.time_in_1 is None and self.time_out_1 is None:
            self.status = 'absent'
            return

        # Get the first time in of the day (only time_in_1 now)
        first_time_in = self.time_in_1

        # If there's an assigned shift, use it to determine lateness
        if self.shift:
            # Convert time to minutes since midnight
            time_in_minutes = first_time_in.hour * 60 + first_time_in.minute
            shift_start_minutes = self.shift.start_time.hour * 60 + self.shift.start_time.minute
            
            # Allow 10-minute grace period
            grace_period = 10
            
            # Late if arrived after shift start time + grace period
            if time_in_minutes > (shift_start_minutes + grace_period):
                self.status = 'late'
            else:
                self.status = 'present'
        else:
            # Fallback to default company policy if no shift is assigned
            # Convert time to minutes since midnight
            time_in_minutes = first_time_in.hour * 60 + first_time_in.minute

            # Company policy: Late if arrived after 8:30 AM (510 minutes)
            if time_in_minutes > 510:  # 8:30 AM
                self.status = 'late'
            else:
                self.status = 'present'
    
    def calculate_worked_hours(self):
        """Calculate total worked hours based on time entries and shift"""
        total_minutes = 0
        
        # Calculate minutes worked for main time in/out pair only
        if self.time_in_1 and self.time_out_1:
            in_minutes = self.time_in_1.hour * 60 + self.time_in_1.minute
            out_minutes = self.time_out_1.hour * 60 + self.time_out_1.minute
            # Handle case where time_out is earlier than time_in (next day)
            if out_minutes < in_minutes:
                out_minutes += 24 * 60  # Add 24 hours
            total_minutes += max(0, out_minutes - in_minutes)
        
        # Default break duration (1 hour) if no shift is assigned
        break_duration = 60
        
        # If shift is assigned, use its break duration
        if self.shift:
            break_duration = self.shift.break_duration
        
        # Subtract break time if there are worked hours
        if total_minutes > 0:
            total_minutes = max(0, total_minutes - break_duration)
        
        # Convert minutes to hours with 2 decimal places
        self.worked_hours = round(total_minutes / 60, 2)
        
        # Calculate overtime if shift is assigned
        if self.shift and self.worked_hours:
            # Calculate regular shift duration in hours
            shift_start = self.shift.start_time
            shift_end = self.shift.end_time
            shift_minutes = 0
            
            # Handle shifts that cross midnight
            if shift_end < shift_start:
                shift_minutes = (24 * 60 - (shift_start.hour * 60 + shift_start.minute)) + (shift_end.hour * 60 + shift_end.minute)
            else:
                shift_minutes = (shift_end.hour * 60 + shift_end.minute) - (shift_start.hour * 60 + shift_start.minute)
            
            # Subtract break duration
            shift_minutes = max(0, shift_minutes - self.shift.break_duration)
            shift_hours = shift_minutes / 60
            
            # Overtime is any time worked beyond regular shift hours
            self.overtime_hours = max(0, self.worked_hours - shift_hours)
        else:
            # Default overtime calculation if no shift is assigned
            # Assume standard 8-hour workday
            standard_hours = 8
            self.overtime_hours = max(0, self.worked_hours - standard_hours)
        
        return self.worked_hours
    

        
    def save(self, *args, **kwargs):
        # If no shift is assigned, try to get it from the employee's department
        if not self.shift and self.personnel:
            try:
                employment_details = EmploymentDetails.objects.get(personnel=self.personnel)
                if employment_details.department and employment_details.department.shift:
                    self.shift = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass
        
        # Calculate status and worked hours before saving
        self.calculate_status()
        self.calculate_worked_hours()
        
        super().save(*args, **kwargs)

class SSSRate(models.Model):
    compensation_from = models.DecimalField(max_digits=10, decimal_places=2)
    compensation_to = models.DecimalField(max_digits=10, decimal_places=2)
    monthly_salary_credit = models.DecimalField(max_digits=10, decimal_places=2)
    employee_share = models.DecimalField(max_digits=10, decimal_places=2)
    employer_share = models.DecimalField(max_digits=10, decimal_places=2)
    ec_contribution = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    effective_date = models.DateField(null=True, blank=True)
    
    def __str__(self):
        return f"{self.compensation_from}-{self.compensation_to}"

class PhilHealthRate(models.Model):
    salary_base = models.DecimalField(max_digits=10, decimal_places=2)
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    
    def __str__(self):
        return f"{self.salary_base} - {self.rate}%"

class PagIbigRate(models.Model):
    salary_base = models.DecimalField(max_digits=10, decimal_places=2)
    rate = models.DecimalField(max_digits=5, decimal_places=2)
    
    def __str__(self):
        return f"{self.salary_base} - {self.rate}%"

class TaxTable(models.Model):
    compensation_from = models.DecimalField(max_digits=10, decimal_places=2)
    compensation_to = models.DecimalField(max_digits=10, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2)
    base_tax = models.DecimalField(max_digits=10, decimal_places=2)
    
    def __str__(self):
        return f"{self.compensation_from}-{self.compensation_to}"

class StatutoryContribution(models.Model):
    CONTRIBUTION_TYPE_CHOICES = [
        ('SSS', 'Social Security System'),
        ('PhilHealth', 'PhilHealth'),
        ('PagIBIG', 'Pag-IBIG Fund'),
        ('TIN', 'Tax Identification Number'),
        ('HealthCard', 'Health Card'),
        ('SaintPeter', 'Saint Peter Life Plan'),
        ('Other', 'Other Contribution')
    ]
    
    contribution_type = models.CharField(max_length=20, choices=CONTRIBUTION_TYPE_CHOICES)
    employee_share = models.CharField(max_length=50, help_text="Employee contribution rate or amount")
    employer_share = models.CharField(max_length=50, help_text="Employer contribution rate or amount")
    description = models.TextField(blank=True, null=True)
    effective_date = models.DateField(default=timezone.now)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        unique_together = ['contribution_type', 'effective_date']
        ordering = ['contribution_type', '-effective_date']
    
    def __str__(self):
        return f"{self.get_contribution_type_display()} ({self.effective_date})"

class EmploymentStatus(models.Model):
    status = models.CharField(max_length=50)
    
    def __str__(self):
        return self.status

class CivilStatus(models.Model):
    status = models.CharField(max_length=50)
    
    def __str__(self):
        return self.status

class Holiday(models.Model):
    date = models.DateField()
    name = models.CharField(max_length=100)
    type = models.CharField(max_length=20, choices=[('Regular','Regular'),('Special','Special')])
    
    def __str__(self):
        return f"{self.name} ({self.date})"

class Event(models.Model):
    EVENT_TYPE_CHOICES = [
        ('payday', 'Payday'),
        ('cutoff', 'Cutoff'),
        ('custom', 'Custom Event'),
        ('holiday', 'Holiday'),
    ]
    title = models.CharField(max_length=255)
    date = models.DateField()
    event_type = models.CharField(max_length=20, choices=EVENT_TYPE_CHOICES)

    def __str__(self):
        return f"{self.get_event_type_display()} - {self.title} on {self.date}"


class StatutoryContribution(models.Model):
    """Government-mandated contribution rates"""
    name = models.CharField(max_length=50)  # SSS, PhilHealth, Pag-IBIG
    min_salary = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    employee_rate = models.DecimalField(max_digits=5, decimal_places=4, help_text="Employee contribution rate (e.g., 0.045 for 4.5%)")
    employer_rate = models.DecimalField(max_digits=5, decimal_places=4, help_text="Employer contribution rate")
    fixed_amount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Fixed amount if not percentage-based")
    is_active = models.BooleanField(default=True)
    effective_date = models.DateField()

    class Meta:
        ordering = ['name', 'min_salary']

    def __str__(self):
        return f"{self.name} - ₱{self.min_salary}-{self.max_salary or 'above'}"

    @classmethod
    def calculate_contribution(cls, contribution_type, monthly_salary):
        """Calculate statutory contribution based on salary"""
        contributions = cls.objects.filter(
            name=contribution_type,
            is_active=True,
            min_salary__lte=monthly_salary
        ).filter(
            models.Q(max_salary__gte=monthly_salary) | models.Q(max_salary__isnull=True)
        ).first()

        if contributions:
            if contributions.fixed_amount:
                return contributions.fixed_amount
            else:
                return monthly_salary * contributions.employee_rate
        return 0


class ReferenceTable(models.Model):
    """System-wide reference values for payroll and HR operations"""
    REFERENCE_TYPE_CHOICES = [
        ('basic_salary_rate', 'Basic Salary Rate'),
        ('minimum_wage', 'Minimum Wage'),
        ('overtime_rate', 'Overtime Rate'),
        ('holiday_rate', 'Holiday Rate'),
        ('night_differential', 'Night Differential'),
    ]

    reference_type = models.CharField(max_length=50, choices=REFERENCE_TYPE_CHOICES, unique=True)
    value = models.DecimalField(max_digits=10, decimal_places=2, help_text="Monetary value in PHP")
    description = models.TextField(blank=True, null=True, help_text="Description of this reference value")
    is_active = models.BooleanField(default=True)
    effective_date = models.DateField(help_text="Date when this rate becomes effective")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey('ui.CustomUser', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['reference_type']
        verbose_name = 'Reference Table'
        verbose_name_plural = 'Reference Tables'

    def __str__(self):
        return f"{self.get_reference_type_display()}: ₱{self.value}"

    @classmethod
    def get_current_basic_salary_rate(cls):
        """Get the current basic salary rate"""
        try:
            ref = cls.objects.filter(
                reference_type='basic_salary_rate',
                is_active=True
            ).first()
            return ref.value if ref else 695.00  # Default fallback
        except:
            return 695.00

    @classmethod
    def get_current_minimum_wage(cls):
        """Get the current minimum wage"""
        try:
            ref = cls.objects.filter(
                reference_type='minimum_wage',
                is_active=True
            ).first()
            return ref.value if ref else 645.00  # Default fallback
        except:
            return 645.00

    def save(self, *args, **kwargs):
        # Ensure only one active record per reference type
        if self.is_active:
            ReferenceTable.objects.filter(
                reference_type=self.reference_type,
                is_active=True
            ).exclude(pk=self.pk).update(is_active=False)
        super().save(*args, **kwargs)

class CompanyDeduction(models.Model):
    """Company-specific deductions like St. Peter Benefit"""
    name = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    is_percentage = models.BooleanField(default=False, help_text="True if amount is a percentage of salary")
    applies_to_regular_only = models.BooleanField(default=False, help_text="True if only applies to regular employees")
    is_active = models.BooleanField(default=True)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name

    def calculate_deduction(self, employee, monthly_salary):
        """Calculate company deduction for an employee"""
        if not self.is_active:
            return 0

        # Check if applies to regular employees only
        if self.applies_to_regular_only:
            try:
                emp_details = EmploymentDetails.objects.get(personnel=employee)
                if emp_details.employment_status != 'regular':
                    return 0
            except EmploymentDetails.DoesNotExist:
                return 0

        if self.is_percentage:
            return monthly_salary * (self.amount / 100)
        else:
            return self.amount

class Payroll(models.Model):
    employee = models.ForeignKey(Personnel, on_delete=models.CASCADE, related_name='payrolls')
    period_start = models.DateField()
    period_end = models.DateField()

    # Earnings
    basic_pay = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_column='basic_salary')
    allowances = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    overtime_pay = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    gross_pay = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Hours
    regular_hours = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    overtime_hours = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    late_hours = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    # Statutory Deductions
    sss_contribution = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    philhealth_contribution = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    pagibig_contribution = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    withholding_tax = models.DecimalField(max_digits=10, decimal_places=2, default=0, db_column='tax_withheld')

    # Company Deductions
    st_peter_benefit = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    late_deduction = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    unpaid_leave_deduction = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text="Deduction for unpaid sick leave days")
    other_deductions = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    
    # Sick leave conversion (December only)
    sick_leave_conversion = models.DecimalField(
        max_digits=10, 
        decimal_places=2, 
        default=0.00,
        help_text="Cash conversion of unused sick leave (December only)"
    )

    # Totals
    total_deductions = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    net_pay = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Status and processing info
    STATUS_CHOICES = [
        ('computed', 'Computed'),
        ('processed', 'Processed'),
        ('finalized', 'Finalized'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='computed')

    created_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    processed_by = models.ForeignKey('CustomUser', on_delete=models.SET_NULL, null=True, blank=True)

    def __str__(self):
        return f"Payroll for {self.employee.name} from {self.period_start} to {self.period_end}"

    def calculate_total_deductions(self):
        """Calculate total deductions"""
        self.total_deductions = (
            self.sss_contribution +
            self.philhealth_contribution +
            self.pagibig_contribution +
            self.withholding_tax +
            self.st_peter_benefit +
            self.late_deduction +
            self.unpaid_leave_deduction +
            self.other_deductions
        )
        return self.total_deductions

    def calculate_net_pay(self):
        """Calculate net pay including sick leave conversion in gross pay"""
        # Gross pay should already include sick_leave_conversion when added
        self.net_pay = self.gross_pay - self.calculate_total_deductions()
        return self.net_pay


class LeaveRequest(models.Model):
    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Rejected', 'Rejected'),
    ]
    LEAVE_TYPE_CHOICES = [
        ('Sick', 'Sick Leave'),
        ('Vacation', 'Vacation Leave'),
        ('Emergency', 'Emergency Leave'),
        ('Maternity', 'Maternity Leave'),
        ('Paternity', 'Paternity Leave'),
        ('Other', 'Other'),
    ]

    employee = models.ForeignKey(Personnel, on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE_CHOICES)
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='Pending')
    date_requested = models.DateTimeField(auto_now_add=True)
    is_paid = models.BooleanField(default=False, help_text="Whether this leave is paid or unpaid")
    approved_by = models.ForeignKey('CustomUser', on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_leaves')
    approved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Leave request for {self.employee.name} ({self.start_date} to {self.end_date})"
    
    def get_duration_days(self):
        """Calculate the number of days for this leave request"""
        return (self.end_date - self.start_date).days + 1
    
    def check_sick_leave_eligibility(self):
        """
        Check if sick leave is eligible for paid leave based on company policy:
        - Employee must be regularized
        - Employee must have completed at least 1 year of service
        - Employee has not used up their 5 sick leave days per year
        Returns: (is_eligible, remaining_credits, reason)
        """
        from datetime import date
        from dateutil.relativedelta import relativedelta
        
        if self.leave_type != 'Sick':
            return (False, 0, "Not a sick leave request")
        
        try:
            employment = EmploymentDetails.objects.get(personnel=self.employee)
        except EmploymentDetails.DoesNotExist:
            return (False, 0, "Employment details not found")
        
        # Check if employee is regularized
        if employment.status != 'Regular':
            return (False, 0, "Employee must be regularized to receive paid sick leave")
        
        # Check if employee has completed at least 1 year of service
        if not employment.date_hired:
            return (False, 0, "Date hired not set")
        
        one_year_ago = date.today() - relativedelta(years=1)
        if employment.date_hired > one_year_ago:
            return (False, 0, "Employee must complete 1 year of service for paid sick leave")
        
        # Calculate used sick leave days in current year
        current_year = date.today().year
        used_sick_days = LeaveRequest.objects.filter(
            employee=self.employee,
            leave_type='Sick',
            status='Approved',
            is_paid=True,
            start_date__year=current_year
        ).exclude(id=self.id).aggregate(
            total_days=models.Sum(
                models.ExpressionWrapper(
                    models.F('end_date') - models.F('start_date') + 1,
                    output_field=models.IntegerField()
                )
            )
        )['total_days'] or 0
        
        # Each employee gets 5 sick leave credits per year
        total_credits = 5
        remaining_credits = total_credits - used_sick_days
        
        if remaining_credits <= 0:
            return (False, 0, "Sick leave credits exhausted for this year")
        
        return (True, remaining_credits, "Eligible for paid sick leave")


class ActivityLog(models.Model):
    """Model to track user activities for admin/HR profiles"""
    ACTION_CHOICES = [
        ('login', 'User Login'),
        ('logout', 'User Logout'),
        ('employee_add', 'Employee Added'),
        ('employee_edit', 'Employee Edited'),
        ('employee_delete', 'Employee Deleted'),
        ('payroll_compute', 'Payroll Computed'),
        ('attendance_add', 'Attendance Added'),
        ('attendance_edit', 'Attendance Edited'),
        ('leave_approve', 'Leave Approved'),
        ('leave_reject', 'Leave Rejected'),
        ('password_change', 'Password Changed'),
        ('profile_view', 'Profile Viewed'),
        ('report_generate', 'Report Generated'),
        ('system_setting', 'System Setting Changed'),
        ('other', 'Other Action'),
    ]

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='activity_logs')
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    description = models.TextField()
    target_model = models.CharField(max_length=50, blank=True, null=True, help_text="Model name that was affected")
    target_id = models.PositiveIntegerField(blank=True, null=True, help_text="ID of the affected object")
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    user_agent = models.TextField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.get_action_display()} at {self.timestamp}"

    class Meta:
        ordering = ['-timestamp']
        verbose_name = "Activity Log"
        verbose_name_plural = "Activity Logs"


class Notification(models.Model):
    """Notifications for HR/Admin users about employee actions"""
    recipient = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='notifications')
    actor = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='actions')
    verb = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    url = models.CharField(max_length=255, blank=True, null=True)
    target_model = models.CharField(max_length=50, blank=True, null=True)
    target_id = models.PositiveIntegerField(blank=True, null=True)
    metadata = models.JSONField(blank=True, null=True)
    read_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['recipient', 'read_at']),
            models.Index(fields=['created_at']),
        ]
        ordering = ['-created_at']

    def mark_read(self):
        from django.utils import timezone
        self.read_at = timezone.now()
        self.save(update_fields=['read_at'])

    def mark_unread(self):
        self.read_at = None
        self.save(update_fields=['read_at'])


class BiometricDevice(models.Model):
    """ZKTeco MA300 or similar biometric device configuration"""
    name = models.CharField(max_length=100, unique=True)
    ip_address = models.GenericIPAddressField()
    port = models.IntegerField(default=4370)
    comm_password = models.CharField(max_length=50, default='0')
    is_active = models.BooleanField(default=True)
    last_poll_at = models.DateTimeField(null=True, blank=True, help_text="Last time logs were pulled")
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.name} ({self.ip_address}:{self.port})"


class BiometricEvent(models.Model):
    """Raw biometric events from MA300"""
    device = models.ForeignKey(BiometricDevice, on_delete=models.CASCADE, related_name='events')
    card_number = models.CharField(max_length=50, null=True, blank=True)
    pin = models.CharField(max_length=50, null=True, blank=True)
    verified = models.BooleanField(default=False)
    event_time = models.DateTimeField()
    event_type = models.CharField(max_length=50, null=True, blank=True)
    door_id = models.CharField(max_length=50, null=True, blank=True)
    in_out_state = models.CharField(max_length=50, null=True, blank=True)
    personnel = models.ForeignKey(Personnel, on_delete=models.SET_NULL, null=True, blank=True, related_name='biometric_events')
    processed = models.BooleanField(default=False, help_text="Whether this event has been mapped to Attendance")
    raw_data = models.TextField(null=True, blank=True, help_text="Raw event string from device")
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-event_time']
        indexes = [
            models.Index(fields=['card_number', 'event_time']),
            models.Index(fields=['processed']),
        ]
    
    def __str__(self):
        return f"{self.card_number or self.pin} at {self.event_time}"