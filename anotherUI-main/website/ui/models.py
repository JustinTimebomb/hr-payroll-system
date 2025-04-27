from django.db import models
from django.utils import timezone
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from datetime import datetime, time

class Personnel(models.Model):
    employee_id = models.CharField(max_length=20, unique=True, null=True, blank=True)
    name = models.CharField(max_length=255)
    birthdate = models.DateField(null=True, blank=True)
    birth_place = models.CharField(max_length=255, null=True, blank=True)
    present_address = models.TextField(null=True, blank=True)
    provincial_address = models.TextField(null=True, blank=True)
    marital_status = models.CharField(max_length=7, choices=[('Single', 'Single'), ('Married', 'Married')], null=True, blank=True)
    spouse_name = models.CharField(max_length=255, null=True, blank=True)
    date_added = models.DateTimeField(auto_now_add=True)

class Position(models.Model):
    position_name = models.CharField(max_length=255, unique=True)

    def __str__(self):
        return self.position_name

class EmploymentDetails(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    position = models.ForeignKey(Position, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=11, choices=[('Contractual', 'Contractual'), ('Regular', 'Regular')])
    date_hired = models.DateField(null=True, blank=True)
    latest_evaluation = models.DateField(null=True, blank=True)
    basic_salary = models.DecimalField(max_digits=10, decimal_places=2)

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

        return self.create_user(username, password, **extra_fields)

class CustomUser(AbstractBaseUser):
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    username = models.CharField(max_length=50, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = CustomUserManager()

    USERNAME_FIELD = 'username'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.username


class Attendance(models.Model):
    personnel = models.ForeignKey(Personnel, on_delete=models.CASCADE)
    date = models.DateField()
    time_in_1 = models.TimeField(null=True, blank=True)
    time_out_1 = models.TimeField(null=True, blank=True)
    time_in_2 = models.TimeField(null=True, blank=True)
    time_out_2 = models.TimeField(null=True, blank=True)
    time_in_3 = models.TimeField(null=True, blank=True)
    time_out_3 = models.TimeField(null=True, blank=True)
    
    STATUS_CHOICES = [
        ('present', 'Present'),
        ('absent', 'Absent'),
        ('late', 'Late'),
        ('half_day', 'Half Day'),
    ]
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='present')
    
    class Meta:
        unique_together = ['personnel', 'date']
        ordering = ['-date']
    
    def __str__(self):
        return f"{self.personnel.name} - {self.date}"
    
    def calculate_status(self):
        """Calculate status based on time entries"""
        # No time entries means absent
        if not any([self.time_in_1, self.time_in_2, self.time_in_3]):
            self.status = 'absent'
            return

        # Get the first time in of the day
        first_time_in = self.time_in_1
        if not first_time_in:
            first_time_in = self.time_in_2 or self.time_in_3

        # Convert time to minutes since midnight
        time_in_minutes = first_time_in.hour * 60 + first_time_in.minute

        # Company policy: Late if arrived after 8:30 AM (510 minutes)
        if time_in_minutes > 510:  # 8:30 AM
            self.status = 'late'
        else:
            self.status = 'present'
