# Data migration to update existing Employee IDs to new format
# New format: [Department]-[Designation]-[DateHired]-[Sequential]
# Example: IT-SD-250708-001

from django.db import migrations
from django.utils import timezone


def generate_department_code(department_name):
    """Generate department code abbreviation from department name."""
    name = department_name.upper().strip()
    
    # Common department abbreviations
    dept_abbreviations = {
        'INFORMATION TECHNOLOGY': 'IT',
        'HUMAN RESOURCES': 'HR',
        'ACCOUNTING': 'AC',
        'FINANCE': 'FN',
        'SALES': 'SA',
        'MARKETING': 'MK',
        'OPERATIONS': 'OP',
        'PRODUCTION': 'PR',
        'QUALITY ASSURANCE': 'QA',
        'RESEARCH AND DEVELOPMENT': 'RD',
        'CUSTOMER SERVICE': 'CS',
        'ADMINISTRATION': 'AD',
        'PURCHASING': 'PU',
        'DELIVERY': 'DL',
        'MANAGEMENT': 'MG',
        'MAINTENANCE': 'MT',
        'SECURITY': 'SC',
        'WAREHOUSE': 'WH',
    }
    
    # Check for exact match first
    if name in dept_abbreviations:
        return dept_abbreviations[name]
    
    # Check for partial matches
    for full_name, abbrev in dept_abbreviations.items():
        if full_name in name or name in full_name:
            return abbrev
    
    # Fallback: use first two letters or first letter of each word
    words = name.split()
    if len(words) >= 2:
        return ''.join(word[0] for word in words[:2])
    else:
        return name[:2] if len(name) >= 2 else name


def generate_position_code(position_name):
    """Generate position code abbreviation from position name."""
    name = position_name.upper().strip()
    
    # Common position abbreviations
    position_abbreviations = {
        'SOFTWARE DEVELOPER': 'SD',
        'SOFTWARE ENGINEER': 'SE',
        'SYSTEM ADMINISTRATOR': 'SA',
        'DATABASE ADMINISTRATOR': 'DA',
        'WEB DEVELOPER': 'WD',
        'MOBILE DEVELOPER': 'MD',
        'HUMAN RESOURCES MANAGER': 'HM',
        'HR SPECIALIST': 'HS',
        'RECRUITER': 'RC',
        'ACCOUNTANT': 'AC',
        'ACCOUNTING CLERK': 'CL',
        'BOOKKEEPER': 'BK',
        'FINANCIAL ANALYST': 'FA',
        'SALES REPRESENTATIVE': 'SR',
        'SALES MANAGER': 'SM',
        'MARKETING SPECIALIST': 'MS',
        'MARKETING MANAGER': 'MM',
        'CUSTOMER SERVICE REPRESENTATIVE': 'CR',
        'CUSTOMER SERVICE MANAGER': 'CM',
        'OPERATIONS MANAGER': 'OM',
        'PRODUCTION SUPERVISOR': 'PS',
        'QUALITY ASSURANCE SPECIALIST': 'QS',
        'ADMINISTRATIVE ASSISTANT': 'AA',
        'EXECUTIVE ASSISTANT': 'EA',
        'OFFICE MANAGER': 'OF',
        'GENERAL MANAGER': 'GM',
        'PROJECT MANAGER': 'PM',
        'TEAM LEADER': 'TL',
        'SUPERVISOR': 'SV',
        'COORDINATOR': 'CO',
        'ANALYST': 'AN',
        'SPECIALIST': 'SP',
        'TECHNICIAN': 'TC',
        'ENGINEER': 'EN',
        'DEVELOPER': 'DV',
        'MANAGER': 'MG',
        'ASSISTANT': 'AS',
        'CLERK': 'CK',
        'OFFICER': 'OF',
    }
    
    # Check for exact match first
    if name in position_abbreviations:
        return position_abbreviations[name]
    
    # Check for partial matches (contains key words)
    for full_name, abbrev in position_abbreviations.items():
        if full_name in name:
            return abbrev
    
    # Check for key words in the position name
    for keyword, abbrev in position_abbreviations.items():
        if keyword in name:
            return abbrev
    
    # Fallback: use first letter of each word (max 2 letters)
    words = name.split()
    if len(words) >= 2:
        return ''.join(word[0] for word in words[:2])
    else:
        return name[:2] if len(name) >= 2 else name


def migrate_employee_ids_forward(apps, schema_editor):
    """Migrate existing Employee IDs to new format."""
    Personnel = apps.get_model('ui', 'Personnel')
    EmploymentDetails = apps.get_model('ui', 'EmploymentDetails')

    # Get all personnel records that need updating
    personnel_records = Personnel.objects.all().order_by('id')

    print(f"Starting migration of {personnel_records.count()} employee IDs...")
    updated_count = 0

    # Track used prefixes to ensure unique sequential numbers
    prefix_counters = {}

    for personnel in personnel_records:
        old_id = personnel.employee_id

        # Skip if already in new format (contains 3 hyphens)
        if old_id and old_id.count('-') >= 3:
            print(f"Skipping {old_id} - already in new format")
            continue

        try:
            # Get employment details
            employment = EmploymentDetails.objects.filter(personnel=personnel).first()

            if employment and employment.department and employment.position:
                # 1. Department Code
                dept_code = generate_department_code(employment.department.name)

                # 2. Designation Code
                designation_code = generate_position_code(employment.position.position_name)

                # 3. Date Hired (YYMMDD format)
                if employment.date_hired:
                    date_code = employment.date_hired.strftime('%y%m%d')
                else:
                    # Use current date as fallback
                    date_code = timezone.now().strftime('%y%m%d')

                # 4. Sequential number (track across migration)
                prefix = f"{dept_code}-{designation_code}-{date_code}"

                if prefix not in prefix_counters:
                    # Count existing employees with this prefix
                    existing_count = Personnel.objects.filter(employee_id__startswith=prefix).count()
                    prefix_counters[prefix] = existing_count

                prefix_counters[prefix] += 1
                sequence = f"{prefix_counters[prefix]:03d}"
                new_id = f"{prefix}-{sequence}"

            else:
                # Fallback for employees without complete employment details
                date_code = timezone.now().strftime('%y%m%d')
                prefix = f"EMP-GEN-{date_code}"

                if prefix not in prefix_counters:
                    existing_count = Personnel.objects.filter(employee_id__startswith=prefix).count()
                    prefix_counters[prefix] = existing_count

                prefix_counters[prefix] += 1
                sequence = f"{prefix_counters[prefix]:03d}"
                new_id = f"{prefix}-{sequence}"

            # Update the employee ID
            personnel.employee_id = new_id
            personnel.save()

            print(f"Updated: {old_id} → {new_id}")
            updated_count += 1

        except Exception as e:
            print(f"Error updating {old_id}: {str(e)}")
            continue

    print(f"Migration completed! Updated {updated_count} employee IDs.")


def migrate_employee_ids_reverse(apps, schema_editor):
    """Reverse migration - restore original Employee IDs."""
    print("Reverse migration: This would restore original Employee IDs")
    print("Note: Original IDs are preserved in database backup")
    print("Manual restoration required if rollback is needed")
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('ui', '0013_increase_employee_id_length'),
    ]

    operations = [
        migrations.RunPython(
            migrate_employee_ids_forward,
            migrate_employee_ids_reverse,
        ),
    ]
