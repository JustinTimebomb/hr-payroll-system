# Data migration to fix Employee IDs with special characters
# Specifically fixes cases like SA-S&-250730-001 -> SA-SME-250730-001

from django.db import migrations
from django.utils import timezone
import re


def generate_position_code_fixed(position_name):
    """
    Generate position code abbreviation from position name.
    Handles special characters and creates meaningful abbreviations.
    """
    # Clean the position name - remove special characters and normalize
    name = position_name.upper().strip()
    
    # Remove special characters and replace with spaces
    name = re.sub(r'[&/\-.,;:()[\]{}|\\~`!@#$%^*+=<>?]', ' ', name)
    # Clean up multiple spaces
    name = re.sub(r'\s+', ' ', name).strip()
    
    # Common position abbreviations (including cleaned versions)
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
        'SALES MARKETING EXECUTIVES': 'SME',  # Fixed: Sales & Marketing Executives
        'SALES MARKETING EXECUTIVE': 'SME',
        'SALES AND MARKETING EXECUTIVE': 'SME',
        'SALES AND MARKETING EXECUTIVES': 'SME',
        'MARKETING SPECIALIST': 'MS',
        'MARKETING MANAGER': 'MM',
        'MARKETING EXECUTIVE': 'ME',
        'CUSTOMER SERVICE REPRESENTATIVE': 'CR',
        'CUSTOMER SERVICE MANAGER': 'CM',
        'OPERATIONS MANAGER': 'OM',
        'PRODUCTION SUPERVISOR': 'PS',
        'QUALITY ASSURANCE SPECIALIST': 'QS',
        'QUALITY ASSURANCE TESTING': 'QAT',
        'QUALITY ASSURANCE TESTER': 'QAT',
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
        'EXECUTIVE': 'EX',
        'DIRECTOR': 'DR',
        'VICE PRESIDENT': 'VP',
        'PRESIDENT': 'PR',
        'CHIEF EXECUTIVE OFFICER': 'CEO',
        'CHIEF TECHNOLOGY OFFICER': 'CTO',
        'CHIEF FINANCIAL OFFICER': 'CFO',
    }
    
    # Check for exact match first
    if name in position_abbreviations:
        return position_abbreviations[name]
    
    # Check for partial matches (contains key phrases)
    for full_name, abbrev in position_abbreviations.items():
        if full_name in name:
            return abbrev
    
    # Check for key words in the position name
    for keyword, abbrev in position_abbreviations.items():
        if keyword in name:
            return abbrev
    
    # Enhanced fallback logic for multi-word positions
    words = [word for word in name.split() if len(word) > 1]  # Filter out single letters
    
    if len(words) >= 3:
        # For 3+ words, use first letter of first 3 words
        return ''.join(word[0] for word in words[:3])
    elif len(words) == 2:
        # For 2 words, use first letter of each
        return ''.join(word[0] for word in words[:2])
    elif len(words) == 1:
        # For single word, use first 2-3 letters
        word = words[0]
        if len(word) >= 3:
            return word[:3]
        else:
            return word[:2] if len(word) >= 2 else word
    else:
        # Fallback for edge cases
        return 'GEN'


def fix_employee_ids_with_special_chars(apps, schema_editor):
    """Fix Employee IDs that contain special characters in the designation part."""
    Personnel = apps.get_model('ui', 'Personnel')
    EmploymentDetails = apps.get_model('ui', 'EmploymentDetails')
    
    # Find Employee IDs with special characters in the designation part
    personnel_records = Personnel.objects.all()
    
    print("Checking for Employee IDs with special characters...")
    fixed_count = 0
    
    for personnel in personnel_records:
        employee_id = personnel.employee_id
        
        # Check if ID contains special characters (specifically looking for & and other chars)
        if employee_id and re.search(r'[&/\-.,;:()[\]{}|\\~`!@#$%^*+=<>?]', employee_id):
            print(f"Found ID with special characters: {employee_id}")
            
            try:
                # Get employment details to regenerate the ID properly
                employment = EmploymentDetails.objects.filter(personnel=personnel).first()
                
                if employment and employment.department and employment.position:
                    # Parse the current ID to extract date and sequence
                    parts = employee_id.split('-')
                    if len(parts) >= 4:
                        dept_code = parts[0]
                        old_designation = parts[1]
                        date_code = parts[2]
                        sequence = parts[3]
                        
                        # Generate new designation code without special characters
                        new_designation_code = generate_position_code_fixed(employment.position.position_name)
                        
                        # Create new ID with fixed designation
                        new_id = f"{dept_code}-{new_designation_code}-{date_code}-{sequence}"
                        
                        # Check if the new ID would be different
                        if new_id != employee_id:
                            # Make sure the new ID doesn't already exist
                            if not Personnel.objects.filter(employee_id=new_id).exists():
                                old_id = employee_id
                                personnel.employee_id = new_id
                                personnel.save()
                                
                                print(f"Fixed: {old_id} → {new_id}")
                                fixed_count += 1
                            else:
                                print(f"Cannot fix {employee_id} - {new_id} already exists")
                        else:
                            print(f"No change needed for {employee_id}")
                    else:
                        print(f"Cannot parse ID format: {employee_id}")
                else:
                    print(f"Missing employment details for {employee_id}")
                    
            except Exception as e:
                print(f"Error fixing {employee_id}: {str(e)}")
                continue
    
    print(f"Fixed {fixed_count} Employee IDs with special characters.")


def reverse_fix_employee_ids(apps, schema_editor):
    """Reverse migration - not implemented as this is a data cleanup."""
    print("Reverse migration not implemented - this was a data cleanup operation")
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('ui', '0014_migrate_employee_ids_to_new_format'),
    ]

    operations = [
        migrations.RunPython(
            fix_employee_ids_with_special_chars,
            reverse_fix_employee_ids,
        ),
    ]
