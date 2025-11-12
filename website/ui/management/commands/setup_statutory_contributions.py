from django.core.management.base import BaseCommand
from ui.models import StatutoryContribution, CompanyDeduction
from datetime import date
from decimal import Decimal

class Command(BaseCommand):
    help = 'Set up Philippine statutory contributions and QCBMC company deductions'

    def handle(self, *args, **options):
        self.stdout.write('Setting up Philippine statutory contributions...')
        
        # Clear existing contributions
        StatutoryContribution.objects.all().delete()
        CompanyDeduction.objects.all().delete()
        
        # SSS Contribution Table (2024 rates)
        sss_brackets = [
            (1000, 3249.99, 135.00),
            (3250, 3749.99, 157.50),
            (3750, 4249.99, 180.00),
            (4250, 4749.99, 202.50),
            (4750, 5249.99, 225.00),
            (5250, 5749.99, 247.50),
            (5750, 6249.99, 270.00),
            (6250, 6749.99, 292.50),
            (6750, 7249.99, 315.00),
            (7250, 7749.99, 337.50),
            (7750, 8249.99, 360.00),
            (8250, 8749.99, 382.50),
            (8750, 9249.99, 405.00),
            (9250, 9749.99, 427.50),
            (9750, 10249.99, 450.00),
            (10250, 10749.99, 472.50),
            (10750, 11249.99, 495.00),
            (11250, 11749.99, 517.50),
            (11750, 12249.99, 540.00),
            (12250, 12749.99, 562.50),
            (12750, 13249.99, 585.00),
            (13250, 13749.99, 607.50),
            (13750, 14249.99, 630.00),
            (14250, 14749.99, 652.50),
            (14750, 15249.99, 675.00),
            (15250, 15749.99, 697.50),
            (15750, 16249.99, 720.00),
            (16250, 16749.99, 742.50),
            (16750, 17249.99, 765.00),
            (17250, 17749.99, 787.50),
            (17750, 18249.99, 810.00),
            (18250, 18749.99, 832.50),
            (18750, 19249.99, 855.00),
            (19250, 19749.99, 877.50),
            (19750, None, 900.00),  # Maximum contribution
        ]
        
        for min_sal, max_sal, contribution in sss_brackets:
            StatutoryContribution.objects.create(
                name='SSS',
                min_salary=Decimal(str(min_sal)),
                max_salary=Decimal(str(max_sal)) if max_sal else None,
                employee_rate=Decimal('0.045'),  # 4.5% employee share
                employer_rate=Decimal('0.095'),  # 9.5% employer share
                fixed_amount=Decimal(str(contribution)),
                is_active=True,
                effective_date=date(2024, 1, 1)
            )
        
        self.stdout.write('✓ SSS contribution brackets created')
        
        # PhilHealth Contribution (2024 rates)
        # Premium rate: 5% of monthly basic salary (2.5% employee, 2.5% employer)
        # Minimum: ₱500/month, Maximum: ₱5,000/month
        philhealth_brackets = [
            (10000, 20000, None, 0.025),  # 2.5% of salary
            (20000, 100000, None, 0.025),  # 2.5% of salary, capped at ₱2,500
            (100000, None, 2500, None),   # Maximum ₱2,500
        ]
        
        for min_sal, max_sal, fixed, rate in philhealth_brackets:
            StatutoryContribution.objects.create(
                name='PhilHealth',
                min_salary=Decimal(str(min_sal)),
                max_salary=Decimal(str(max_sal)) if max_sal else None,
                employee_rate=Decimal(str(rate)) if rate else Decimal('0'),
                employer_rate=Decimal(str(rate)) if rate else Decimal('0'),
                fixed_amount=Decimal(str(fixed)) if fixed else None,
                is_active=True,
                effective_date=date(2024, 1, 1)
            )
        
        self.stdout.write('✓ PhilHealth contribution brackets created')
        
        # Pag-IBIG Contribution (2024 rates)
        # Employee: 1% or 2% of monthly basic salary
        # Employer: 2% of monthly basic salary
        pagibig_brackets = [
            (1000, 1500, None, 0.01),    # 1% for salary ≤ ₱1,500
            (1500, None, None, 0.02),    # 2% for salary > ₱1,500, max ₱100
        ]
        
        for min_sal, max_sal, fixed, rate in pagibig_brackets:
            StatutoryContribution.objects.create(
                name='Pag-IBIG',
                min_salary=Decimal(str(min_sal)),
                max_salary=Decimal(str(max_sal)) if max_sal else None,
                employee_rate=Decimal(str(rate)),
                employer_rate=Decimal('0.02'),  # Always 2% for employer
                fixed_amount=Decimal(str(fixed)) if fixed else None,
                is_active=True,
                effective_date=date(2024, 1, 1)
            )
        
        self.stdout.write('✓ Pag-IBIG contribution brackets created')
        
        # Company-specific deductions
        CompanyDeduction.objects.create(
            name='St. Peter Benefit',
            amount=Decimal('200.00'),  # Fixed ₱200 per month
            is_percentage=False,
            applies_to_regular_only=True,
            is_active=True,
            description='Company-provided St. Peter benefit plan for regular employees only'
        )
        
        self.stdout.write('✓ St. Peter Benefit deduction created')
        
        # Summary
        self.stdout.write('\n' + '='*60)
        self.stdout.write('STATUTORY CONTRIBUTIONS SUMMARY:')
        self.stdout.write('='*60)
        
        sss_count = StatutoryContribution.objects.filter(name='SSS').count()
        philhealth_count = StatutoryContribution.objects.filter(name='PhilHealth').count()
        pagibig_count = StatutoryContribution.objects.filter(name='Pag-IBIG').count()
        company_count = CompanyDeduction.objects.count()
        
        self.stdout.write(f'SSS Brackets: {sss_count}')
        self.stdout.write(f'PhilHealth Brackets: {philhealth_count}')
        self.stdout.write(f'Pag-IBIG Brackets: {pagibig_count}')
        self.stdout.write(f'Company Deductions: {company_count}')
        
        self.stdout.write('\nCONTRIBUTION RATES:')
        self.stdout.write('- SSS: 4.5% employee + 9.5% employer (fixed amounts per bracket)')
        self.stdout.write('- PhilHealth: 2.5% employee + 2.5% employer (max ₱2,500 each)')
        self.stdout.write('- Pag-IBIG: 1-2% employee + 2% employer (max ₱100 employee)')
        self.stdout.write('- St. Peter Benefit: ₱200/month (regular employees only)')
        
        self.stdout.write('\n✅ Philippine statutory contributions setup completed!')
