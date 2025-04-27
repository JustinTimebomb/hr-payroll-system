import os
import pandas as pd
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = 'Creates an attendance template Excel file exactly matching company format'

    def handle(self, *args, **options):
        # Create directory if it doesn't exist
        template_dir = os.path.join(settings.BASE_DIR, 'ui', 'static', 'ui', 'templates')
        os.makedirs(template_dir, exist_ok=True)
        
        # Define the template file path
        template_path = os.path.join(template_dir, 'attendance_template.xlsx')
        
        # Get current date for realistic dates
        today = datetime.now()
        # Start from 15th of current month or previous month if today is after 15th
        if today.day < 15:
            start_date = datetime(today.year, today.month, 15)
        else:
            # If we're past the 15th, use 15th of current month
            start_date = datetime(today.year, today.month, 15)
        
        # End date is about 2 weeks after start date
        end_date = start_date + timedelta(days=18)  # Approximately matches the screenshot
        
        # Create columns A through I (9 columns)
        columns = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I']
        
        # Create the DataFrame with exact structure from screenshot
        data = {}
        for col in columns:
            data[col] = [''] * 30  # Initialize with empty strings
        
        # Row 1: Daily Time Record
        data['A'][0] = 'Daily Time Record'
        
        # Row 2: Start Date
        data['A'][1] = 'Start Date'
        data['B'][1] = start_date.strftime('%m/%d/%Y')  # Format as MM/DD/YYYY
        
        # Row 3: End Date
        data['A'][2] = 'End Date'
        data['B'][2] = end_date.strftime('%m/%d/%Y')  # Format as MM/DD/YYYY
        
        # Row 5: Column headers for time entries
        data['B'][4] = 'IN'
        data['C'][4] = 'OUT'
        data['D'][4] = 'IN'
        data['E'][4] = 'OUT'
        data['F'][4] = 'IN'
        data['G'][4] = 'OUT'
        
        # Row 7: Employee name and ID
        data['A'][6] = 'Reyes, Ralph Raven Urbano (153)'
        
        # Add date rows starting from row 8
        current_date = start_date
        row_index = 7  # Start at row 8 (index 7)
        
        # Generate dates and sample time entries
        while row_index < 27:  # Up to row 27 as in screenshot
            day_name = current_date.strftime('%a')
            date_str = current_date.strftime('%m/%d/%Y')  # Format as MM/DD/YYYY
            
            # Add date with day abbreviation
            data['A'][row_index] = f"{date_str} {day_name}"
            
            # Add sample time entries based on day of week
            if day_name in ['Sa', 'Su']:  # Weekend
                if day_name == 'Sa':  # Saturday
                    data['B'][row_index] = '7:04 AM'
                    data['C'][row_index] = '12:21 PM'
                elif day_name == 'Su':  # Sunday
                    data['B'][row_index] = '8:00 AM'
                    data['C'][row_index] = '12:02 PM'
            else:  # Weekday
                # Morning shift
                data['B'][row_index] = '7:00 AM'
                data['C'][row_index] = '12:00 PM'
                
                # Afternoon shift (some days have multiple entries)
                if current_date.day % 3 == 0:  # Every 3rd day has more entries
                    data['D'][row_index] = '1:00 PM'
                    data['E'][row_index] = '6:02 PM'
                elif current_date.day % 2 == 0:  # Every 2nd day has even more entries
                    data['D'][row_index] = '12:59 PM'
                    data['E'][row_index] = '6:06 PM'
                    data['F'][row_index] = '6:31 PM'
                    data['G'][row_index] = '8:38 PM'
                else:  # Other days
                    data['D'][row_index] = '1:01 PM'
                    data['E'][row_index] = '5:09 PM'
            
            row_index += 1
            current_date += timedelta(days=1)
        
        # Create DataFrame from the data
        df = pd.DataFrame(data)
        
        # Create a Pandas Excel writer
        writer = pd.ExcelWriter(template_path, engine='openpyxl')
        
        # Write the DataFrame to the Excel file without index or column headers
        df.to_excel(writer, sheet_name='Sheet1', index=False, header=False)
        
        # Save the Excel file
        writer.close()
        
        self.stdout.write(self.style.SUCCESS(f'Successfully created attendance template at {template_path}'))
