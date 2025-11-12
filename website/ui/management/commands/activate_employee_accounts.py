from django.core.management.base import BaseCommand
from django.db import transaction
from ui.models import CustomUser

class Command(BaseCommand):
    help = 'Activate employee system accounts after HR completes onboarding'

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            type=str,
            help='Activate a specific username',
        )
        parser.add_argument(
            '--all',
            action='store_true',
            help='Activate all inactive employee accounts',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be activated without actually activating accounts',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        username = options['username']
        activate_all = options['all']
        
        if not username and not activate_all:
            self.stdout.write(
                self.style.ERROR('Please specify either --username <username> or --all')
            )
            return
        
        if username:
            # Activate specific user
            try:
                user = CustomUser.objects.get(username=username, role='employee')
                if user.is_active:
                    self.stdout.write(
                        self.style.WARNING(f'User {username} is already active')
                    )
                    return
                
                if dry_run:
                    self.stdout.write(f'Would activate: {user.username} ({user.first_name} {user.last_name})')
                else:
                    user.is_active = True
                    user.save()
                    self.stdout.write(
                        self.style.SUCCESS(f'✓ Activated account for {user.username} ({user.first_name} {user.last_name})')
                    )
                    
            except CustomUser.DoesNotExist:
                self.stdout.write(
                    self.style.ERROR(f'Employee account with username "{username}" not found')
                )
                return
        
        elif activate_all:
            # Activate all inactive employee accounts
            inactive_employees = CustomUser.objects.filter(
                role='employee',
                is_active=False
            ).order_by('username')
            
            if not inactive_employees.exists():
                self.stdout.write(
                    self.style.SUCCESS('All employee accounts are already active!')
                )
                return
            
            self.stdout.write(f'Found {inactive_employees.count()} inactive employee accounts:')
            
            activated_count = 0
            
            for user in inactive_employees:
                if dry_run:
                    self.stdout.write(f'  - Would activate: {user.username} ({user.first_name} {user.last_name})')
                else:
                    try:
                        with transaction.atomic():
                            user.is_active = True
                            user.save()
                            activated_count += 1
                            self.stdout.write(
                                self.style.SUCCESS(f'  ✓ Activated: {user.username} ({user.first_name} {user.last_name})')
                            )
                    except Exception as e:
                        self.stdout.write(
                            self.style.ERROR(f'  ✗ Failed to activate {user.username}: {str(e)}')
                        )
            
            if dry_run:
                self.stdout.write(
                    self.style.WARNING(f'\nDRY RUN: Would activate {inactive_employees.count()} employee accounts.')
                )
                self.stdout.write('Run without --dry-run to actually activate the accounts.')
            else:
                self.stdout.write('')
                self.stdout.write(f'Summary: Activated {activated_count} employee accounts')
                if activated_count > 0:
                    self.stdout.write(
                        self.style.SUCCESS('Employee accounts are now ready for login!')
                    )
