#!/usr/bin/env python
"""Fix Payroll schema by adding back missing columns"""
import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.db import connection

# Add back the missing columns that were removed
missing_columns = [
    ('basic_pay', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('allowances', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('overtime_hours', 'NUMERIC(5, 2) DEFAULT 0.00 NOT NULL'),
    ('overtime_pay', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('regular_hours', 'NUMERIC(5, 2) DEFAULT 0.00 NOT NULL'),
    ('withholding_tax', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('late_hours', 'NUMERIC(5, 2) DEFAULT 0.00 NOT NULL'),
    ('late_deduction', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('unpaid_leave_deduction', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('st_peter_benefit', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('total_deductions', 'NUMERIC(10, 2) DEFAULT 0.00 NOT NULL'),
    ('status', "VARCHAR(20) DEFAULT 'draft' NOT NULL"),
    ('processed_at', 'TIMESTAMP WITH TIME ZONE'),
    ('processed_by_id', 'BIGINT'),
]

with connection.cursor() as cursor:
    # Check which columns exist
    cursor.execute("""
        SELECT column_name 
        FROM information_schema.columns 
        WHERE table_name = 'ui_payroll'
    """)
    existing_columns = {row[0] for row in cursor.fetchall()}
    
    print("Existing columns:", existing_columns)
    print("\nAdding missing columns...")
    
    for col_name, col_type in missing_columns:
        if col_name not in existing_columns:
            try:
                sql = f"ALTER TABLE ui_payroll ADD COLUMN {col_name} {col_type}"
                print(f"  Adding {col_name}...")
                cursor.execute(sql)
                print(f"  ✓ Added {col_name}")
            except Exception as e:
                print(f"  ✗ Error adding {col_name}: {e}")
        else:
            print(f"  - {col_name} already exists")
    
    # Add foreign key constraint for processed_by if it doesn't exist
    if 'processed_by_id' not in existing_columns:
        try:
            cursor.execute("""
                ALTER TABLE ui_payroll 
                ADD CONSTRAINT ui_payroll_processed_by_id_fkey 
                FOREIGN KEY (processed_by_id) 
                REFERENCES ui_customuser(id) 
                ON DELETE SET NULL
            """)
            print("  ✓ Added foreign key constraint for processed_by")
        except Exception as e:
            print(f"  Note: {e}")

print("\n✅ Schema fix complete!")
