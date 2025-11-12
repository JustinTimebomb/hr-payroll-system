from django.core.management.base import BaseCommand
from django.db import transaction
from ui.models import Personnel, CustomUser
import logging

class Command(BaseCommand):
    help = 'Create system accounts for existing employees who do not have accounts yet'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show what would be created without actually creating accounts',
        )
        parser.add_argument(
            '--force',
            action='store_true',
            help='Create accounts even if they already exist (will skip existing ones)',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        force = options['force']
        
        # Import the function from views
        from ui.views import create_employee_system_account
        
        # Get all personnel without system accounts
        personnel_without_accounts = Personnel.objects.filter(
            system_account__isnull=True,
            is_archived=False
        ).order_by('name')
        
        if not personnel_without_accounts.exists():
            self.stdout.write(
                self.style.SUCCESS('All active employees already have system accounts!')
            )
            return
        
        self.stdout.write(f'Found {personnel_without_accounts.count()} employees without system accounts:')
        
        created_count = 0
        failed_count = 0
        
        for personnel in personnel_without_accounts:
            if dry_run:
                # Show what would be created
                name_parts = personnel.name.strip().split()
                if len(name_parts) >= 2:
                    first_name = name_parts[0]
                    last_name = ' '.join(name_parts[1:])
                else:
                    first_name = personnel.name
                    last_name = ''
                
                if personnel.employee_id:
                    username = personnel.employee_id.lower().replace('-', '_')
                else:
                    username = f"{first_name.lower()}_{last_name.lower().replace(' ', '_')}"
                
                if last_name:
                    default_password = f"{last_name.lower().replace(' ', '_')}_12345"
                else:
                    default_password = f"{first_name.lower()}_12345"
                
                self.stdout.write(f'  - {personnel.name} (ID: {personnel.employee_id or "N/A"})')
                self.stdout.write(f'    Username: {username}')
                self.stdout.write(f'    Password: {default_password}')
                self.stdout.write('')
            else:
                # Actually create the account
                try:
                    with transaction.atomic():
                        system_account = create_employee_system_account(personnel)
                        if system_account:
                            created_count += 1
                            self.stdout.write(
                                self.style.SUCCESS(
                                    f'✓ Created account for {personnel.name} (username: {system_account.username})'
                                )
                            )
                        else:
                            failed_count += 1
                            self.stdout.write(
                                self.style.ERROR(
                                    f'✗ Failed to create account for {personnel.name}'
                                )
                            )
                except Exception as e:
                    failed_count += 1
                    self.stdout.write(
                        self.style.ERROR(
                            f'✗ Error creating account for {personnel.name}: {str(e)}'
                        )
                    )
        
        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    f'\nDRY RUN: Would create {personnel_without_accounts.count()} system accounts.'
                )
            )
            self.stdout.write('Run without --dry-run to actually create the accounts.')
        else:
            self.stdout.write('')
            self.stdout.write(f'Summary:')
            self.stdout.write(f'  Created: {created_count}')
            self.stdout.write(f'  Failed: {failed_count}')
            self.stdout.write(f'  Total: {created_count + failed_count}')
            
            if created_count > 0:
                self.stdout.write('')
                self.stdout.write(
                    self.style.SUCCESS(
                        f'Successfully created {created_count} system accounts!'
                    )
                )
                self.stdout.write(
                    self.style.WARNING(
                        'Note: All accounts are created as INACTIVE. HR needs to activate them after onboarding.'
                    )
                )
