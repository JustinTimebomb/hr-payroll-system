from django.core.management.base import BaseCommand
from django.utils import timezone
from decimal import Decimal
from ui.models import ReferenceTable


class Command(BaseCommand):
    help = 'Setup initial reference table data for basic salary rate and minimum wage'

    def handle(self, *args, **options):
        self.stdout.write('Setting up reference table data...')
        
        # Create Basic Salary Rate
        basic_salary, created = ReferenceTable.objects.get_or_create(
            reference_type='basic_salary_rate',
            defaults={
                'value': Decimal('695.00'),
                'description': 'Standard daily basic salary rate for employees (updated from ₱645/day)',
                'is_active': True,
                'effective_date': timezone.now().date()
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Basic Salary Rate: ₱{basic_salary.value}/day')
        else:
            self.stdout.write(f'✓ Basic Salary Rate already exists: ₱{basic_salary.value}/day')
        
        # Create Minimum Wage
        minimum_wage, created = ReferenceTable.objects.get_or_create(
            reference_type='minimum_wage',
            defaults={
                'value': Decimal('645.00'),
                'description': 'Legal minimum wage rate as per DOLE standards',
                'is_active': True,
                'effective_date': timezone.now().date()
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Minimum Wage: ₱{minimum_wage.value}/day')
        else:
            self.stdout.write(f'✓ Minimum Wage already exists: ₱{minimum_wage.value}/day')
        
        # Create Overtime Rate
        overtime_rate, created = ReferenceTable.objects.get_or_create(
            reference_type='overtime_rate',
            defaults={
                'value': Decimal('1.25'),
                'description': 'Overtime multiplier rate (125% of regular rate)',
                'is_active': True,
                'effective_date': timezone.now().date()
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Overtime Rate: {overtime_rate.value}x')
        else:
            self.stdout.write(f'✓ Overtime Rate already exists: {overtime_rate.value}x')
        
        # Create Holiday Rate
        holiday_rate, created = ReferenceTable.objects.get_or_create(
            reference_type='holiday_rate',
            defaults={
                'value': Decimal('2.00'),
                'description': 'Holiday pay multiplier rate (200% of regular rate)',
                'is_active': True,
                'effective_date': timezone.now().date()
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Holiday Rate: {holiday_rate.value}x')
        else:
            self.stdout.write(f'✓ Holiday Rate already exists: {holiday_rate.value}x')
        
        # Create Night Differential
        night_differential, created = ReferenceTable.objects.get_or_create(
            reference_type='night_differential',
            defaults={
                'value': Decimal('0.10'),
                'description': 'Night differential rate (10% additional pay for night shifts)',
                'is_active': True,
                'effective_date': timezone.now().date()
            }
        )
        
        if created:
            self.stdout.write(f'✓ Created Night Differential: {night_differential.value * 100}%')
        else:
            self.stdout.write(f'✓ Night Differential already exists: {night_differential.value * 100}%')
        
        self.stdout.write(self.style.SUCCESS('\nReference table setup completed successfully!'))
        self.stdout.write('\nSummary:')
        self.stdout.write(f'• Basic Salary Rate: ₱{ReferenceTable.get_current_basic_salary_rate()}/day')
        self.stdout.write(f'• Minimum Wage: ₱{ReferenceTable.get_current_minimum_wage()}/day')
