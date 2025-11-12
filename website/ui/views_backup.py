import datetime
import re
import io
import logging
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.contrib import messages
from .models import Personnel, EmploymentDetails, Dependent, Parent, Education, EmploymentHistory, Identification, Position, Attendance, Department, Shift, StatutoryContribution, CustomUser, Event, Payroll, LeaveRequest, Holiday
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
import json
import calendar
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.forms import AuthenticationForm
from .forms import UserProfileForm, EventForm
from .models import CustomUser
from django.db import connections, transaction, models
from django.contrib.auth.models import User
from django.http import HttpResponse, FileResponse
import os
from django.conf import settings
from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth import get_user_model
from datetime import datetime, time
from django.views.decorators.http import require_POST

@login_required
@require_POST
def archive_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.is_archived = True
        personnel.save()
        return JsonResponse({'success': True, 'message': 'Employee archived successfully.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@login_required
@require_POST
def restore_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.is_archived = False
        personnel.save()
        return JsonResponse({'success': True, 'message': 'Employee restored successfully.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

@login_required
@require_POST
def delete_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.delete()
        return JsonResponse({'success': True, 'message': 'Employee permanently deleted.'})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)
from django.db.models import Sum
from django.urls import reverse, reverse_lazy
from django.http import JsonResponse
import holidays

# Use the custom user model
CustomUser = get_user_model()

@login_required
def get_positions_for_department(request, department_id):
    """
    API endpoint to get a list of positions for a given department.
    Returns a JSON response.
    """
    try:
        department = Department.objects.get(id=department_id)
    except Department.DoesNotExist:
        return JsonResponse({'error': 'Department not found'}, status=404)

    positions = Position.objects.filter(department=department).order_by('position_name')
    
    positions_data = list(positions.values('id', 'position_name'))
    
    return JsonResponse({'positions': positions_data})


def get_date(req_day):
    if req_day:
        year, month = (int(x) for x in req_day.split('-'))
        return date(year, month, day=1)
    return date.today()

def prev_month(d):
    first = d.replace(day=1)
    prev_month_date = first - timedelta(days=1)
    return 'month=' + str(prev_month_date.year) + '-' + str(prev_month_date.month)

def next_month(d):
    days_in_month = calendar.monthrange(d.year, d.month)[1]
    last = d.replace(day=days_in_month)
    next_month_date = last + timedelta(days=1)
    return 'month=' + str(next_month_date.year) + '-' + str(next_month_date.month)

def _get_payroll_events(year, month):
    """Helper to generate fixed bi-weekly payroll events for a given month and year."""
    events_map = {}
    _, num_days = calendar.monthrange(year, month)

    # Payday on the 15th and last day
    payday1_date = date(year, month, 15)
    events_map[payday1_date] = Event(title='Payday', date=payday1_date, event_type='payday')
    payday2_date = date(year, month, num_days)
    if payday2_date not in events_map:
        events_map[payday2_date] = Event(title='Payday', date=payday2_date, event_type='payday')

    # Cutoff on the 13th and 28th
    cutoff1_date = date(year, month, 13)
    events_map[cutoff1_date] = Event(title='Cutoff', date=cutoff1_date, event_type='cutoff')
    if num_days >= 28:
        cutoff2_date = date(year, month, 28)
        if cutoff2_date not in events_map:
            events_map[cutoff2_date] = Event(title='Cutoff', date=cutoff2_date, event_type='cutoff')

    return events_map

@login_required
@require_POST
def add_calendar_event(request):
    try:
        # Handle both JSON and FormData
        if request.content_type == 'application/json':
            data = json.loads(request.body)
            event_type = data.get('type')
            date_str = data.get('date')
            title = data.get('title', '')
        else:
            # Handle FormData from JavaScript
            event_type = request.POST.get('event_type')
            date_str = request.POST.get('date')
            title = request.POST.get('title', '')

        # Debug logging
        logging.info(f"Received event data - type: {event_type}, date: {date_str}, title: {title}")
        logging.info(f"Request POST data: {dict(request.POST)}")
        logging.info(f"Content type: {request.content_type}")

        if not all([event_type, date_str]):
            return JsonResponse({'status': 'error', 'message': 'Missing required fields.'}, status=400)

        if event_type not in ['payday', 'cutoff', 'custom']:
            return JsonResponse({'status': 'error', 'message': 'Invalid event type.'}, status=400)

        if event_type == 'custom' and not title:
            return JsonResponse({'status': 'error', 'message': 'Title is required for custom events.'}, status=400)

        title = {'payday': 'Payday', 'cutoff': 'Cutoff'}.get(event_type, title)

        # Handle multiple date formats
        event_date = None
        date_formats = ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y']
        for fmt in date_formats:
            try:
                event_date = datetime.strptime(date_str, fmt).date()
                logging.info(f"Successfully parsed date {date_str} with format {fmt} to {event_date}")
                break
            except ValueError:
                continue
        
        if not event_date:
            logging.error(f"Failed to parse date: {date_str}")
            return JsonResponse({'status': 'error', 'message': f'Invalid date format: {date_str}'}, status=400)

        if event_type in ['payday', 'cutoff']:
            # For payday/cutoff, find an existing event of the same type for the month and update it.
            # If none exists, create a new one.
            existing_event = Event.objects.filter(
                event_type=event_type, 
                date__year=event_date.year, 
                date__month=event_date.month
            ).first()

            if existing_event:
                existing_event.date = event_date
                existing_event.save()
            else:
                Event.objects.create(event_type=event_type, title=title, date=event_date)

        elif event_type == 'custom':
            # For custom events, always create a new one.
            Event.objects.create(event_type='custom', title=title, date=event_date)

        return JsonResponse({'status': 'success', 'message': 'Event added successfully.'})

    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON.'}, status=400)
    except Exception as e:
        logging.error(f"Error adding calendar event: {e}")
        return JsonResponse({'status': 'error', 'message': 'An unexpected error occurred.'}, status=500)

@login_required
@require_POST
def update_special_day(request):
    try:
        date_str = request.POST.get('date')
        day_type = request.POST.get('type')  # 'payday', 'cutoff', or 'clear'

        if not date_str:
            return JsonResponse({'status': 'error', 'message': 'Date not provided.'}, status=400)

        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()

        if day_type == 'clear':
            Event.objects.filter(date=target_date, event_type__in=['payday', 'cutoff', 'holiday']).delete()
            return JsonResponse({'status': 'success', 'message': 'Designation cleared.'})
        else:
            # First, remove any existing payday/cutoff events for this month of the same type
            # This ensures we move the marker instead of creating duplicates
            Event.objects.filter(
                event_type=day_type,
                date__year=target_date.year,
                date__month=target_date.month
            ).delete()
            
            # Clear any existing designation on the target date
            Event.objects.filter(date=target_date, event_type__in=['payday', 'cutoff']).delete()
            
            # Create the new event on the target date
            Event.objects.create(
                date=target_date,
                event_type=day_type,
                title='Payday' if day_type == 'payday' else 'Cutoff'
            )
            return JsonResponse({'status': 'success', 'message': f'Date set as {day_type}.'})

    except Exception as e:
        logging.error(f"Error in update_special_day: {e}")
        return JsonResponse({'status': 'error', 'message': 'An unexpected error occurred.'}, status=500)


@login_required
@require_POST
def delete_event(request, event_id):
    try:
        event = Event.objects.get(id=event_id, event_type='custom')
        event.delete()
        return JsonResponse({'status': 'success', 'message': 'Event deleted successfully.'})
    except Event.DoesNotExist:
        return JsonResponse({'status': 'error', 'message': 'Event not found.'}, status=404)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)

class EventCalendar(calendar.HTMLCalendar):
    def __init__(self, events=None, year=None, month=None, today=None):
        super().__init__()
        self.year = year
        self.month = month
        self.today = today or date.today()
        self.events_by_day = self._group_events(events)

    def _group_events(self, events):
        events_by_day = {}
        if events:
            for event in events:
                if isinstance(event_date := getattr(event, 'date', None), date):
                    events_by_day.setdefault(event_date.day, []).append(event)
        return events_by_day

    def formatday(self, day, weekday):
        if day == 0:
            return '<td class="noday">&nbsp;</td>'

        current_date = date(self.year, self.month, day)
        css_classes = self.cssclasses[weekday]
        day_events = self.events_by_day.get(day, [])
        event_types = {e.event_type for e in day_events}

        if current_date == self.today:
            css_classes += ' today'

        # Add background highlight classes based on event types
        if 'payday' in event_types: css_classes += ' cell-payday'
        if 'cutoff' in event_types: css_classes += ' cell-cutoff'
        if 'holiday' in event_types: css_classes += ' cell-holiday'
        if 'custom' in event_types: css_classes += ' cell-custom'

        # Start building the cell HTML
        res = f'<td class="{css_classes}" data-date="{self.year}-{self.month:02d}-{day:02d}">'
        res += f'<div class="day-number">{day}</div>'

        # Add event labels
        for event in sorted(day_events, key=lambda e: e.date):
            delete_icon = f'<span class="delete-event" data-event-id="{event.id}">&times;</span>' if event.event_type == 'custom' else ''
            res += f'<div class="event-label {event.event_type}">{event.title}{delete_icon}</div>'

        res += '</td>'
        return res

    def formatmonth(self, withyear=True):
        return super().formatmonth(self.year, self.month, withyear)

@login_required
def dashboard(request):
    user = request.user

    if user.role in ['admin', 'hr']:
        current_date = get_date(request.GET.get('month', None))
        year, month = current_date.year, current_date.month

        # 1. Get base payroll events
        events_map = _get_payroll_events(year, month)

        # 2. Add Philippine Holidays (can be overridden by custom events)
        for holiday_date, holiday_name in holidays.PH(years=year).items():
            if holiday_date.year == year and holiday_date.month == month:
                events_map.setdefault(holiday_date, Event(title=holiday_name, event_type='holiday', date=holiday_date))

        # 3. Add User-defined events from DB (will override holidays and payroll events)
        for event in Event.objects.filter(date__year=year, date__month=month):
            events_map[event.date] = event

        all_events_list = list(events_map.values())

        # Pass event objects to the calendar
        cal = EventCalendar(events=all_events_list, year=year, month=month).formatmonth(withyear=True)

        # Prepare data for dropdowns
        years_range = range(datetime.now().year - 5, datetime.now().year + 5)
        months_list = [(i, datetime(2000, i, 1).strftime('%B')) for i in range(1, 13)]

        context = {
            'years_range': years_range,
            'months_list': months_list,
            'current_month_number': month,
            'user_first_name': user.first_name,
            'calendar': cal,
            'prev_month_url': f"?{prev_month(current_date)}",
            'next_month_url': f"?{next_month(current_date)}",
            'today_url': reverse('dashboard'),
            'current_month_name': current_date.strftime('%B'),
            'current_year': year,
            'user': user,
            'total_employees': Personnel.objects.filter(is_archived=False).count(),
            'attendance_percentage': 0, # Simplified
            'pending_payrolls': 0, # Simplified
            'events_json': json.dumps([{'title': e.title, 'date': e.date.isoformat(), 'type': e.event_type} for e in all_events_list])
        }
        return render(request, 'ui/dashboard.html', context)
    
    elif user.role == 'employee':
        return render(request, 'ui/employee_dashboard.html', {'user': user})
        
    return redirect('login')

@login_required
def ajax_calendar(request):
    try:
        month_str = request.GET.get('month')
        today = timezone.now().date()
        year, month = today.year, today.month

        if month_str:
            try:
                year, month = map(int, month_str.split('-'))
            except (ValueError, TypeError):
                year, month = today.year, today.month

        # Robust validation
        if not (1 <= month <= 12): month = today.month
        if not (1900 <= year <= 2100): year = today.year

        # Get base payroll events
        events_map = _get_payroll_events(year, month)

        # Add Philippine Holidays (can be overridden by custom events)
        try:
            import holidays
            for holiday_date, holiday_name in holidays.PH(years=year).items():
                if holiday_date.year == year and holiday_date.month == month:
                    events_map.setdefault(holiday_date, Event(title=holiday_name, event_type='holiday', date=holiday_date))
        except ImportError:
            # If holidays package is not available, skip adding holidays
            pass

        # Add User-defined events from DB (will override holidays and payroll events)
        for event in Event.objects.filter(date__year=year, date__month=month):
            events_map[event.date] = event

        all_events_list = list(events_map.values())

        # Pass event objects to the calendar
        cal = EventCalendar(events=all_events_list, year=year, month=month).formatmonth(withyear=True)

        return JsonResponse({
            'calendar': cal,
            'current_year': year,
            'current_month_number': month
        })
    except Exception as e:
        logging.error(f"Error in ajax_calendar view: {e}")
        return JsonResponse({'error': 'Failed to load calendar due to a server error.'}, status=500)

def attendance(request):
    employee_id = request.GET.get('employee_id') or request.session.get('current_employee_id')
    if employee_id:
        request.session['current_employee_id'] = employee_id

    all_personnel = Personnel.objects.all().order_by('name')
    current_employee = get_object_or_404(Personnel, id=employee_id) if employee_id else None

    if current_employee:
        all_records = Attendance.objects.filter(personnel=current_employee)
        total_present = all_records.filter(status='present').count()
        total_absent = all_records.filter(status='absent').count()
        total_late = all_records.filter(status='late').count()
        attendance_records = all_records.order_by('-date')[:50]
    else:
        attendance_records, total_present, total_absent, total_late = [], 0, 0, 0

    context = {
        'user': request.user,
        'attendance_records': attendance_records,
        'total_present': total_present,
        'total_absent': total_absent,
        'total_late': total_late,
        'current_employee': current_employee,
        'all_personnel': all_personnel,
    }
    return render(request, 'ui/attendance.html', context)

def attendance_edit(request, attendance_id):
    attendance = get_object_or_404(Attendance, id=attendance_id)
    # ... (rest of the view logic)
    return JsonResponse({'status': 'success'})
    
    if request.method == 'POST':
        data = json.loads(request.body)
        
        # Update attendance record with new data
        if 'time_in_1' in data and data['time_in_1']:
            try:
                attendance.time_in_1 = datetime.strptime(data['time_in_1'], '%I:%M %p').time()
            except ValueError:
                return JsonResponse({'error': 'Invalid time format for Time In'}, status=400)
        else:
            attendance.time_in_1 = None
            
        if 'time_out_1' in data and data['time_out_1']:
            try:
                attendance.time_out_1 = datetime.strptime(data['time_out_1'], '%I:%M %p').time()
            except ValueError:
                return JsonResponse({'error': 'Invalid time format for Time Out'}, status=400)
        else:
            attendance.time_out_1 = None
            
        if 'shift_id' in data and data['shift_id']:
            try:
                attendance.shift = Shift.objects.get(id=data['shift_id'])
            except Shift.DoesNotExist:
                return JsonResponse({'error': 'Shift not found'}, status=400)
        else:
            attendance.shift = None
            
        # Recalculate worked hours and status
        attendance.calculate_status()
        attendance.calculate_worked_hours()
        attendance.save()
        
        return JsonResponse({
            'success': True,
            'message': 'Attendance record updated successfully',
            'attendance': {
                'id': attendance.id,
                'date': attendance.date.strftime('%m/%d/%Y'),
                'time_in_1': attendance.time_in_1.strftime('%I:%M %p') if attendance.time_in_1 else None,
                'time_out_1': attendance.time_out_1.strftime('%I:%M %p') if attendance.time_out_1 else None,
                'status': attendance.status,
                'status_display': dict(Attendance.STATUS_CHOICES).get(attendance.status),
                'worked_hours': float(attendance.worked_hours) if attendance.worked_hours else None,
                'overtime_hours': float(attendance.overtime_hours) if attendance.overtime_hours else None,
                'night_diff_hours': float(attendance.night_diff_hours) if attendance.night_diff_hours else None,
                'shift': {
                    'id': attendance.shift.id,
                    'name': attendance.shift.name
                } if attendance.shift else None
            }
        })
    else:
        # Return attendance record details for edit form
        shifts = Shift.objects.all().order_by('name')
        
        return JsonResponse({
            'attendance': {
                'id': attendance.id,
                'date': attendance.date.strftime('%m/%d/%Y'),
                'time_in_1': attendance.time_in_1.strftime('%I:%M %p') if attendance.time_in_1 else '',
                'time_out_1': attendance.time_out_1.strftime('%I:%M %p') if attendance.time_out_1 else '',
                'status': attendance.status,
                'shift_id': attendance.shift.id if attendance.shift else None
            },
            'shifts': [{'id': shift.id, 'name': shift.name} for shift in shifts]
        })

@require_POST
def batch_upload_attendance(request):
    import pandas as pd
    if 'excel_file' not in request.FILES:
        return JsonResponse({'error': 'No file was uploaded.'}, status=400)

    excel_file = request.FILES['excel_file']
    if not excel_file.name.endswith(('.xls', '.xlsx')):
        return JsonResponse({'error': 'File must be an Excel file'}, status=400)

    try:
        df = pd.read_excel(excel_file, header=None)
        if df.shape[1] < 7:
            return JsonResponse({'error': 'Invalid file format. Expected at least 7 columns.'}, status=400)

        preview_data = []
        current_personnel_info = {}

        def parse_time_preview(value):
            if pd.isna(value) or value == '':
                return ''
            if isinstance(value, datetime):
                return value.strftime('%H:%M')
            if isinstance(value, time):
                return value.strftime('%H:%M')
            return str(value)

        for i in range(len(df)):
            row = df.iloc[i]
            cell_a = str(row[0]) if not pd.isna(row[0]) else ''
            
            employee_match = re.search(r'(.+)\s*\((\d+)\)', cell_a)
            if employee_match:
                current_personnel_info = {
                    'name': employee_match.group(1).strip(),
                    'employee_id': employee_match.group(2)
                }
                continue

            if not current_personnel_info:
                continue

            date_match = re.match(r'(\d{1,2}/\d{1,2}/\d{4})', cell_a)
            if not date_match:
                continue

            date_str = date_match.group(1)
            
            time_entries = [parse_time_preview(row[j]) if len(row) > j else '' for j in range(1, 7)]
            if not any(time_entries):
                continue

            preview_data.append({
                'employee_id': current_personnel_info['employee_id'],
                'name': current_personnel_info['name'],
                'date': date_str,
                'time_in_1': time_entries[0],
                'time_out_1': time_entries[1],
                'time_in_2': time_entries[2],
                'time_out_2': time_entries[3],
                'time_in_3': time_entries[4],
                'time_out_3': time_entries[5],
            })

        return JsonResponse({'preview_data': preview_data})

    except Exception as e:
        return JsonResponse({'error': f'An error occurred: {e}'}, status=500)

@require_POST
def save_uploaded_attendance(request):
    logger = logging.getLogger(__name__)
    logger.info("--- Attempting to save uploaded attendance data ---")
    try:
        data = json.loads(request.body)
        logger.info(f"Received data: {json.dumps(data, indent=2)}")
        attendance_data = data.get('attendance_data', [])

        if not attendance_data:
            return JsonResponse({'error': 'No attendance data provided'}, status=400)

        created_count = 0
        updated_count = 0
        processed_personnel_ids = set()

        def parse_time_save(time_str):
            if not time_str or pd.isna(time_str):
                return None
            # List of possible time formats to try
            for fmt in ('%I:%M %p', '%H:%M', '%H:%M:%S'):
                try:
                    return datetime.strptime(str(time_str), fmt).time()
                except (ValueError, TypeError):
                    continue
            return None

        for record in attendance_data:
            employee_id = record.get('employee_id')
            date_str = record.get('date')

            if not employee_id or not date_str:
                continue

            try:
                personnel = Personnel.objects.get(employee_id=employee_id)
                date_obj = datetime.strptime(date_str, '%m/%d/%Y').date()
            except (Personnel.DoesNotExist, ValueError):
                continue

            time_in_1 = parse_time_save(record.get('time_in_1'))
            time_out_1 = parse_time_save(record.get('time_out_1'))
            time_in_2 = parse_time_save(record.get('time_in_2'))
            time_out_2 = parse_time_save(record.get('time_out_2'))
            time_in_3 = parse_time_save(record.get('time_in_3'))
            time_out_3 = parse_time_save(record.get('time_out_3'))

            status = 'Present' if any([time_in_1, time_out_1, time_in_2, time_out_2, time_in_3, time_out_3]) else 'Absent'
            
            shift = None
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                if employment_details.department and employment_details.department.shift:
                    shift = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass

            attendance_record, created = Attendance.objects.update_or_create(
                personnel=personnel,
                date=date_obj,
                defaults={
                    'shift': shift,
                    'time_in_1': time_in_1,
                    'time_out_1': time_out_1,
                    'time_in_2': time_in_2,
                    'time_out_2': time_out_2,
                    'time_in_3': time_in_3,
                    'time_out_3': time_out_3,
                    'status': status
                }
            )

            if created:
                created_count += 1
            else:
                updated_count += 1
            processed_personnel_ids.add(personnel.id)

        if created_count > 0 or updated_count > 0:
            success_messages = []
            if created_count > 0:
                success_messages.append(f'Successfully created {created_count} new records.')
            if updated_count > 0:
                success_messages.append(f'Successfully updated {updated_count} existing records.')
            return JsonResponse({'success': ' '.join(success_messages)})
        else:
            return JsonResponse({'warning': 'No attendance records were processed. Please check employee IDs in your file.'})

    except Exception as e:
        logger.error(f"An error occurred in save_uploaded_attendance: {e}", exc_info=True)
        return JsonResponse({'error': f'An error occurred: {e}'}, status=500)

@login_required
def manage_employees(request):
    # Fetch active employees
    active_employees = EmploymentDetails.objects.filter(
        personnel__is_archived=False
    ).select_related('personnel', 'position', 'department', 'shift').order_by('personnel__name')

    # Fetch archived employees
    archived_employees = EmploymentDetails.objects.filter(
        personnel__is_archived=True
    ).select_related('personnel', 'position').order_by('-personnel__date_added')

    # Fetch data needed for the 'Add Employee' form modal
    departments = Department.objects.all().order_by('name')
    positions = Position.objects.all().order_by('position_name')
    shifts = Shift.objects.all().order_by('name')

    context = {
        'employees': active_employees,
        'archived_employees': archived_employees,
        'departments': departments,
        'positions': positions,
        'shifts': shifts,
    }

    return render(request, 'ui/manage_employees.html', context)

@csrf_exempt
def remove_employees(request):
    if request.method == 'POST':
        data = json.loads(request.body)
        ids = data.get('ids', [])
        Personnel.objects.filter(id__in=ids).delete()
        return JsonResponse({'success': True})
    return JsonResponse({'success': False})

from decimal import Decimal, InvalidOperation

def _calculate_contribution(gross_pay, rate_str):
    """
    Calculates the contribution amount from a rate string.
    The rate can be a percentage (e.g., '4.5%') or a fixed amount (e.g., '100.00').
    """
    rate_str = str(rate_str).strip()
    if not rate_str:
        return Decimal(0)

    if rate_str.endswith('%'):
        try:
            rate = Decimal(rate_str[:-1]) / Decimal(100)
            return (gross_pay * rate).quantize(Decimal('0.01'))
        except InvalidOperation:
            return Decimal(0)
    else:
        try:
            return Decimal(rate_str).quantize(Decimal('0.01'))
        except InvalidOperation:
            return Decimal(0)

def calculate_statutory(gross_pay, contrib_obj):
    """
    Calculates the statutory deduction based on the employee's gross pay and the contribution object.
    Handles both percentage-based and fixed-amount contributions.
    """
    if not contrib_obj or not hasattr(contrib_obj, 'employee_share') or not contrib_obj.employee_share:
        return Decimal('0.00')

    rate_str = contrib_obj.employee_share.strip()

    try:
        if '%' in rate_str:
            # Percentage-based calculation
            percentage = Decimal(rate_str.replace('%', '').strip()) / 100
            return (gross_pay * percentage).quantize(Decimal('0.01'))
        else:
            # Fixed amount calculation, cleans the string to extract the number
            cleaned_rate_str = ''.join(filter(lambda x: x.isdigit() or x == '.', rate_str.replace(',', '').split()[0]))
            if cleaned_rate_str:
                return Decimal(cleaned_rate_str).quantize(Decimal('0.01'))
            return Decimal('0.00')
    except (ValueError, TypeError, InvalidOperation):
        return Decimal('0.00')

@login_required
def payroll_computations(request):
    if request.method == 'POST':
        # This handles the submission from the 'setup' form
        if 'setup_payroll' in request.POST:
            department_id = request.POST.get('department')
            start_date_str = request.POST.get('start_date')
            end_date_str = request.POST.get('end_date')

            if not all([department_id, start_date_str, end_date_str]):
                messages.error(request, "Please select a department and a full payroll period.")
                return redirect('payroll_computations')

            selected_department = get_object_or_404(Department, id=department_id)
            employees = Personnel.objects.filter(employmentdetails__department=selected_department, is_archived=False).prefetch_related('employmentdetails_set__position')

            context = {
                'step': 'compute',
                'departments': Department.objects.all(),
                'selected_department': selected_department,
                'employees': employees,
                'start_date': start_date_str,
                'end_date': end_date_str,
                'department_payroll_frequency': selected_department.payroll_frequency
            }
            return render(request, 'ui/payroll_computations.html', context)

        # This handles the submission from the 'compute' form
        elif 'compute_payroll' in request.POST:
            employee_ids = request.POST.getlist('employee_id')
            start_date_str = request.POST.get('start_date')
            end_date_str = request.POST.get('end_date')

            # Convert date strings to date objects once
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
            except (ValueError, TypeError):
                messages.error(request, "Invalid date format. Please use YYYY-MM-DD.")
                return redirect('payroll_computations')

            selected_employees = Personnel.objects.filter(id__in=employee_ids)
            payroll_data = []

            # Fetch the latest active statutory contribution rates
            sss_rate_obj = StatutoryContribution.objects.filter(contribution_type='SSS', is_active=True).first()
            philhealth_rate_obj = StatutoryContribution.objects.filter(contribution_type='PhilHealth', is_active=True).first()
            pagibig_rate_obj = StatutoryContribution.objects.filter(contribution_type='PagIBIG', is_active=True).first()

            for emp in selected_employees:
                try:
                    emp_details = EmploymentDetails.objects.get(personnel=emp)
                    basic_pay = emp_details.basic_salary or Decimal(0)
                    allowances = Decimal(request.POST.get(f'allowances_{emp.id}', '0'))
                    overtime_hours = Decimal(request.POST.get(f'overtime_hours_{emp.id}', '0'))
                    late_hours = Decimal(request.POST.get(f'late_hours_{emp.id}', '0'))

                    daily_rate = emp_details.basic_salary / Decimal(22) if emp_details.basic_salary else Decimal(0)
                    hourly_rate = daily_rate / Decimal(8)
                    overtime_rate = hourly_rate * Decimal(1.25) 

                    overtime_pay = overtime_hours * overtime_rate
                    late_deductions = late_hours * hourly_rate
                    gross_pay = basic_pay + allowances + overtime_pay

                    sss_deduction = calculate_statutory(gross_pay, sss_rate_obj)
                    philhealth_deduction = calculate_statutory(gross_pay, philhealth_rate_obj)
                    pagibig_deduction = calculate_statutory(gross_pay, pagibig_rate_obj)
                    tax = Decimal('0.00') # Placeholder
                    total_deductions = late_deductions + sss_deduction + philhealth_deduction + pagibig_deduction + tax
                    net_pay = gross_pay - total_deductions

                    payroll_data.append({
                        'employee_name': emp.name,
                        'employee_position': emp_details.position.position_name if emp_details.position else 'N/A',
                        'basic_pay': basic_pay,
                        'allowances': allowances,
                        'overtime_pay': overtime_pay,
                        'gross_pay': gross_pay,
                        'late_deductions': late_deductions,
                        'sss_deduction': sss_deduction,
                        'philhealth_deduction': philhealth_deduction,
                        'pagibig_deduction': pagibig_deduction,
                        'tax_deduction': tax,
                        'total_deductions': total_deductions,
                        'net_pay': net_pay,
                    })

                    # Save the payroll record to the database
                    Payroll.objects.create(
                        employee=emp,
                        period_start=start_date,
                        period_end=end_date,
                        gross_pay=gross_pay,
                        total_deductions=total_deductions,
                        net_pay=net_pay
                    )

                except EmploymentDetails.DoesNotExist:
                    continue

            context = {
                'step': 'result',
                'payroll_data': payroll_data,
                'start_date': start_date_str,
                'end_date': end_date_str,
            }
            return render(request, 'ui/payroll_computations.html', context)

    # Handle GET request for initial page load
    context = {
        'step': 'setup',
        'departments': Department.objects.all(),
    }
    return render(request, 'ui/payroll_computations.html', context)

def personnel_profile(request):
    return render(request, 'ui/personnel_profile.html')

def user_profile(request):
    return render(request, 'ui/user_profile.html')


def get_dashboard_profile_data(request):
    """API endpoint to get user profile data for dashboard"""
    user = request.user
    data = {
        'success': True,
        'full_name': f"{user.first_name} {user.last_name}" if hasattr(user, 'first_name') and hasattr(user, 'last_name') else user.username,
        'profile_image': '/static/ui/images/profile-img.jpg'  # Default image path
    }
    return JsonResponse(data)

def user_login(request):
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(request, username=username, password=password)
            if user is not None:
                login(request, user)
                return redirect('dashboard')
            else:
                messages.error(request, 'Invalid username or password.')
                return render(request, 'ui/login.html', {'form': form})
        else:
            messages.error(request, 'Invalid username or password.')
            return render(request, 'ui/login.html', {'form': form})
    else:
        form = AuthenticationForm()
    return render(request, 'ui/login.html', {'form': form})

def user_logout(request):
    logout(request)
    return redirect('login')

def create_account(request):
    if request.method == 'POST':
        first_name = request.POST.get('first_name')
        last_name = request.POST.get('last_name')
        pass # This function is incomplete

def edit_profile(request):
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect('user_profile')
    else:
        form = UserProfileForm(instance=request.user)
    return render(request, 'ui/edit_profile.html', {'form': form})

def forgot_password(request):
    return render(request, 'ui/forgot_password.html')

@login_required
def reports(request):
    employees = Personnel.objects.filter(is_archived=False).order_by('name')
    departments = Department.objects.all().order_by('name')
    
    context = {
        'employees': employees,
        'departments': departments,
        'user': request.user
    }
    return render(request, 'ui/reports.html', context)

@login_required
def generate_report_api(request):
    if request.method == 'GET':
        employee_id = request.GET.get('employee_id')
        department_id = request.GET.get('department_id')
        start_date_str = request.GET.get('start_date')
        end_date_str = request.GET.get('end_date')

        # Start with a base queryset
        payroll_data = Payroll.objects.select_related('employee').all()

        # Apply filters
        if employee_id and employee_id != 'all':
            payroll_data = payroll_data.filter(employee_id=employee_id)
        
        if department_id and department_id != 'all':
            payroll_data = payroll_data.filter(employee__employmentdetails__department_id=department_id)

        if start_date_str and end_date_str:
            try:
                start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
                end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
                payroll_data = payroll_data.filter(period_start__gte=start_date, period_end__lte=end_date)
            except (ValueError, TypeError):
                return JsonResponse({'error': 'Invalid date format. Use YYYY-MM-DD.'}, status=400)

        # Prepare data for JSON response
        report = []
        for payroll in payroll_data:
            report.append({
                'employee_name': payroll.employee.name,
                'employee_id': payroll.employee.employee_id,
                'pay_period': f"{payroll.period_start.strftime('%b %d, %Y')} - {payroll.period_end.strftime('%b %d, %Y')}",
                'gross_pay': f'{payroll.gross_pay:,.2f}',
                'deductions': f'{payroll.total_deductions:,.2f}',
                'net_pay': f'{payroll.net_pay:,.2f}',
            })
        
        # Summary Metrics
        total_payroll_cost = payroll_data.aggregate(total=models.Sum('gross_pay'))['total'] or 0
        total_employees_paid = payroll_data.values('employee_id').distinct().count()

        summary = {
            'total_payroll_cost': f'₱{total_payroll_cost:,.2f}',
            'total_employees_paid': total_employees_paid,
        }

        return JsonResponse({'payroll_summary': report, 'summary_metrics': summary})

    return JsonResponse({'error': 'Invalid request method'}, status=405)


@login_required
@require_POST
def generate_report_api(request):
    """
    API endpoint to generate report data based on filters.
    Updated to match the new frontend structure and provide accurate metrics.
    """
    try:
        data = json.loads(request.body)
        employee_id = data.get('employee')
        department_id = data.get('department')
        pay_period = data.get('pay_period')
        date_from_str = data.get('date_from')
        date_to_str = data.get('date_to')

        # Determine date range
        today = timezone.now().date()
        start_date, end_date = None, None

        if pay_period == 'current':
            if today.day <= 15:
                start_date = today.replace(day=1)
                end_date = today.replace(day=15)
            else:
                start_date = today.replace(day=16)
                end_date = (start_date.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        elif pay_period == 'previous':
            if today.day <= 15:
                first_of_this_month = today.replace(day=1)
                last_of_last_month = first_of_this_month - timedelta(days=1)
                start_date = last_of_last_month.replace(day=16)
                end_date = last_of_last_month
            else:
                start_date = today.replace(day=1)
                end_date = today.replace(day=15)
        elif pay_period == 'custom' and date_from_str and date_to_str:
            start_date = datetime.strptime(date_from_str, '%d/%m/%Y').date()
            end_date = datetime.strptime(date_to_str, '%d/%m/%Y').date()

        # Base queryset
        personnel_query = Personnel.objects.filter(is_archived=False)
        if employee_id and employee_id != 'all':
            personnel_query = personnel_query.filter(id=employee_id)
        if department_id and department_id != 'all':
            personnel_query = personnel_query.filter(employmentdetails__department__id=department_id)

        # Filter payrolls for the determined date range
        payrolls = Payroll.objects.select_related('employee', 'employee__employmentdetails__department')\
                                .filter(employee__in=personnel_query)
        if start_date and end_date:
            payrolls = payrolls.filter(end_date__gte=start_date, start_date__lte=end_date)

        # Calculate metrics
        total_payroll_cost = payrolls.aggregate(Sum('net_pay'))['net_pay__sum'] or 0
        employees_processed = payrolls.values('employee').distinct().count()

        # Calculate Attendance Rate
        attendance_records = Attendance.objects.filter(employee__in=personnel_query)
        if start_date and end_date:
            attendance_records = attendance_records.filter(date__range=[start_date, end_date])
        
        present_count = attendance_records.filter(status='Present').count()
        total_records = attendance_records.count()
        average_attendance = (present_count / total_records * 100) if total_records > 0 else 0

        # Calculate Pending Leaves
        leave_requests = LeaveRequest.objects.filter(employee__in=personnel_query, status='Pending')
        if start_date and end_date:
            # Filter leaves that overlap with the selected date range
            leave_requests = leave_requests.filter(start_date__lte=end_date, end_date__gte=start_date)
        pending_leaves_count = leave_requests.count()

        # Format payroll data for the table
        payroll_data = [
            {
                'name': p.employee.name,
                'id': p.employee.employmentdetails.employee_id if hasattr(p.employee, 'employmentdetails') else 'N/A',
                'period': f"{p.start_date.strftime('%b %d')} - {p.end_date.strftime('%b %d, %Y')}",
                'gross': f'₱{p.gross_pay:,.2f}',
                'deductions': f'₱{p.total_deductions:,.2f}',
                'net': f'₱{p.net_pay:,.2f}',
            }
            for p in payrolls.order_by('-end_date', 'employee__name')
        ]

        return JsonResponse({
            'summary': {
                'total_payroll_cost': f'₱{total_payroll_cost:,.2f}',
                'employees_processed': employees_processed,
                'average_attendance': f'{average_attendance:.1f}%',
                'pending_leaves': pending_leaves_count,
                # Placeholder change data
                'payroll_change': {'value': '+0.0%', 'status': 'neutral'},
                'hires_change': {'value': '+0 new hires', 'status': 'neutral'},
                'attendance_change': {'value': '0.0%', 'status': 'neutral'},
                'leaves_change': {'value': '0 new', 'status': 'neutral'},
            },
            'payroll_data': payroll_data
        })

    except Exception as e:
        logging.error(f"Error generating report API: {e}")
        return JsonResponse({'error': 'An error occurred while generating the report.'}, status=500)


    # Prepare the final response
    response_data = {
        'summary_metrics': {
            'total_payroll_cost': f'₱{total_payroll_cost:,.2f}',
            'total_employees_paid': total_employees_paid,
            'average_attendance': f'{average_attendance:.1f}%',
            'pending_leaves': pending_leaves,
        },
        'payroll_data': payroll_data_list,
    }

    return JsonResponse(response_data)

# Statutory Contributions Views
def statutory_contributions_list(request):
    try:
        contributions = StatutoryContribution.objects.all().order_by('contribution_type', '-effective_date')
        
        # Group contributions by type
        grouped_contributions = {}
        for contribution in contributions:
            if contribution.contribution_type not in grouped_contributions:
                grouped_contributions[contribution.contribution_type] = []
            grouped_contributions[contribution.contribution_type].append(contribution)
        
        context = {
            'grouped_contributions': grouped_contributions,
            'contribution_types': dict(StatutoryContribution.CONTRIBUTION_TYPE_CHOICES)
        }
    except Exception as e:
        # If there's an error (like model doesn't exist), show an empty page with a message
        context = {
            'error_message': 'The Statutory Contributions module is currently being set up. Please run migrations to complete the setup.',
            'grouped_contributions': {},
            'contribution_types': {}
        }
    
    return render(request, 'ui/statutory_contributions_list.html', context)

def statutory_contribution_add(request):
    try:
        if request.method == 'POST':
            contribution_type = request.POST.get('contribution_type')
            employee_share = request.POST.get('employee_share')
            employer_share = request.POST.get('employer_share')
            description = request.POST.get('description')
            effective_date = request.POST.get('effective_date')
            
            # Create new contribution
            contribution = StatutoryContribution(
                contribution_type=contribution_type,
                employee_share=employee_share,
                employer_share=employer_share,
                description=description,
                effective_date=effective_date,
                is_active=True
            )
            contribution.save()
            
            # Redirect to list view
            return redirect('statutory_contributions_list')
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(request, 'Unable to add contribution. Please run migrations first.')
    
    # If GET request or error, redirect to list view
    return redirect('statutory_contributions_list')

def statutory_contribution_edit(request, contribution_id):
    try:
        contribution = StatutoryContribution.objects.get(id=contribution_id)
        
        if request.method == 'POST':
            contribution.employee_share = request.POST.get('employee_share')
            contribution.employer_share = request.POST.get('employer_share')
            contribution.description = request.POST.get('description')
            contribution.effective_date = request.POST.get('effective_date')
            contribution.is_active = request.POST.get('is_active') == 'on'
            contribution.save()
            
            return redirect('statutory_contributions_list')
        
        # If GET request, just redirect to list view with modal
        return redirect('statutory_contributions_list')
        
    except StatutoryContribution.DoesNotExist:
        messages.error(request, 'Contribution not found.')
        return redirect('statutory_contributions_list')
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(request, 'Unable to edit contribution. Please run migrations first.')
        return redirect('statutory_contributions_list')

def statutory_contribution_delete(request, contribution_id):
    try:
        contribution = StatutoryContribution.objects.get(id=contribution_id)
        contribution.delete()
    except StatutoryContribution.DoesNotExist:
        messages.error(request, 'Contribution not found.')
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(request, 'Unable to delete contribution. Please run migrations first.')
    
    return redirect('statutory_contributions_list')

def download_attendance_template(request):
    """Serve the attendance template file for download"""
    template_path = os.path.join(settings.BASE_DIR, 'ui', 'static', 'ui', 'templates', 'attendance_template.xlsx')
    
    if os.path.exists(template_path):
        response = FileResponse(open(template_path, 'rb'))
        response['Content-Disposition'] = 'attachment; filename="attendance_template.xlsx"'
        return response
    else:
        # If template doesn't exist, generate it first
        from django.core.management import call_command
        call_command('create_attendance_template')
        
        if os.path.exists(template_path):
            response = FileResponse(open(template_path, 'rb'))
            response['Content-Disposition'] = 'attachment; filename="attendance_template.xlsx"'
            return response
        else:
            return HttpResponse("Template file could not be generated.", status=500)

@csrf_exempt
def clear_attendance(request):
    """Clear all attendance records from the database"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Only POST method is allowed'}, status=405)
    
    try:
        # Delete all attendance records
        deleted_count = Attendance.objects.all().delete()[0]
        
        # Return success message
        request.session['upload_success'] = f'Successfully cleared {deleted_count} attendance records.'
        return redirect('attendance')
    except Exception as e:
        request.session['upload_error'] = f'Error clearing attendance records: {str(e)}'
        return redirect('attendance')

def payroll_calendar(request):
    return render(request, 'ui/payroll_calendar.html', {'user': request.user})

def export_payroll_to_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter
    """Export payroll data to Excel"""
    # Get payroll data from session
    payroll_data = request.session.get('computed_payroll', [])
    if not payroll_data:
        messages.error(request, 'No payroll data found to export')
        return redirect('payroll_computations')
    
    # Create a new workbook and select the active worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Payroll Summary"
    
    # Define styles
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4F81BD", end_color="4F81BD", fill_type="solid")
    border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )
    
    # Add headers
    headers = [
        'Employee', 'Basic Pay', 'Allowances', 'Overtime', 'Late',
        'Gross Pay', 'SSS', 'PhilHealth', 'Pag-IBIG', 'Tax',
        'Total Deductions', 'Net Pay', 'Status'
    ]
    
    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal='center')
    
    # Add data rows
    for row_num, item in enumerate(payroll_data, 2):
        ws.cell(row=row_num, column=1, value=item.get('employee_name', ''))
        ws.cell(row=row_num, column=2, value=float(item.get('basic_pay', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=3, value=float(item.get('allowances', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=4, value=float(item.get('overtime_pay', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=5, value=float(item.get('late_deduction', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=6, value=float(item.get('gross_pay', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=7, value=float(item.get('sss', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=8, value=float(item.get('philhealth', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=9, value=float(item.get('pagibig', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=10, value=float(item.get('tax', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=11, value=float(item.get('total_deductions', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=12, value=float(item.get('net_pay', 0))).number_format = '#,##0.00'
        ws.cell(row=row_num, column=13, value=item.get('status', ''))
    
    # Auto-size columns
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter
        for cell in col:
            try:
                if len(str(cell.value)) > max_length:
                    max_length = len(str(cell.value))
            except:
                pass
        adjusted_width = (max_length + 2) * 1.2
        ws.column_dimensions[column].width = adjusted_width if adjusted_width > 10 else 10
    
    # Create response
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    filename = f'payroll_summary_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    response['Content-Disposition'] = f'attachment; filename={filename}'
    
    # Save the workbook to the response
    wb.save(response)
    return response

# --- Employee List with Archive/Restore/Delete ---
def employee_list(request):
    show_archived = request.GET.get('archived', '0') == '1'
    
    # Get employees from EmploymentDetails with proper filtering on personnel__is_archived
    if show_archived:
        employees = EmploymentDetails.objects.select_related('personnel', 'position', 'department').filter(personnel__is_archived=True).order_by('personnel__name')
    else:
        employees = EmploymentDetails.objects.select_related('personnel', 'position', 'department').filter(personnel__is_archived=False).order_by('personnel__name')
    
    # Get all departments for the dropdown (needed for consistency with add_employees view)
    departments = Department.objects.all().order_by('name')
    
    return render(request, 'ui/add_employees.html', {
        'employees': employees, 
        'departments': departments,
        'show_archived': show_archived, 
        'user': request.user
    })

@require_POST
def archive_employee(request, personnel_id):
    print(f"Archive request received for employee ID: {personnel_id}")
    try:
        # Get the employee regardless of current archive status
        personnel = Personnel.objects.get(id=personnel_id)
        print(f"Found employee: {personnel.name} (ID: {personnel_id}), current is_archived: {personnel.is_archived}")
        
        # Update the archive status and save
        personnel.is_archived = True
        personnel.save(update_fields=['is_archived'])
        
        # Log the action
        print(f"Employee {personnel.name} (ID: {personnel_id}) has been archived.")
        
        response_data = {
            'success': True,
            'message': f'Successfully archived {personnel.name}.'
        }
        print(f"Returning success response: {response_data}")
        return JsonResponse(response_data)
        
    except Personnel.DoesNotExist as e:
        error_msg = f'Employee with ID {personnel_id} not found.'
        print(error_msg)
        return JsonResponse(
            {'success': False, 'error': error_msg},
            status=404
        )
    except Exception as e:
        import traceback
        error_msg = f'Error archiving employee: {str(e)}\n{traceback.format_exc()}'
        print(error_msg)
        return JsonResponse(
            {'success': False, 'error': 'An error occurred while archiving the employee. Please try again.'},
            status=500
        )

def restore_employee(request, personnel_id):
    try:
        personnel = Personnel.objects.get(id=personnel_id)
        personnel.is_archived = False
        personnel.save(update_fields=['is_archived'])
        # Log the action
        print(f"Employee {personnel.name} (ID: {personnel_id}) has been restored.")
        
        if request.method == 'POST':
            return JsonResponse({
                'success': True,
                'message': f'Successfully restored {personnel.name}.'
            })
        
        # For GET requests, redirect back to the employee page
        return redirect('manage_employees')

    except Personnel.DoesNotExist:
        if request.method == 'POST':
            return JsonResponse(
                {'success': False, 'error': 'Employee not found.'},
                status=404
            )
        return redirect('manage_employees') # Or render an error page

    except Exception as e:
        error_msg = f'Error restoring employee: {str(e)}'
        print(error_msg)
        if request.method == 'POST':
            return JsonResponse(
                {'success': False, 'error': error_msg},
                status=500
            )
        return redirect('manage_employees') # Or render an error page

@require_POST
def delete_employee(request, personnel_id):
    try:
        # Get the employee, must be archived to be deleted
        personnel = Personnel.objects.get(id=personnel_id, is_archived=True)
        employee_name = personnel.name
        
        # Delete the employee
        personnel.delete()
        
        # Log the action
        print(f"Employee {employee_name} (ID: {personnel_id}) has been permanently deleted.")
        
        return JsonResponse({
            'success': True,
            'message': f'Successfully deleted {employee_name}.'
        })
    except Personnel.DoesNotExist:
        return JsonResponse(
            {'success': False, 'error': 'Employee not found or not archived.'},
            status=404
        )
    except Exception as e:
        error_msg = f'Error deleting employee: {str(e)}'
        print(error_msg)
        return JsonResponse(
            {'success': False, 'error': error_msg},
            status=500
        )

# Shift Management Views
def shift_list(request):
    shifts = Shift.objects.all().order_by('name')
    return render(request, 'ui/shift_list.html', {
        'shifts': shifts,
        'user': request.user
    })

def shift_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        start_time = request.POST.get('start_time')
        end_time = request.POST.get('end_time')
        break_duration = request.POST.get('break_duration', 60)
        is_night_shift = request.POST.get('is_night_shift') == 'true'
        description = request.POST.get('description')
        
        shift = Shift(
            name=name,
            start_time=start_time,
            end_time=end_time,
            break_duration=break_duration,
            is_night_shift=is_night_shift,
            description=description
        )
        shift.save()
        
        messages.success(request, f'Shift "{name}" added successfully.')
        return redirect('shift_list')
    
    return redirect('shift_list')

def shift_edit(request, shift_id):
    try:
        shift = Shift.objects.get(id=shift_id)
        
        if request.method == 'POST':
            shift.name = request.POST.get('name')
            shift.start_time = request.POST.get('start_time')
            shift.end_time = request.POST.get('end_time')
            shift.break_duration = request.POST.get('break_duration', 60)
            shift.is_night_shift = request.POST.get('is_night_shift') == 'true'
            shift.description = request.POST.get('description')
            shift.save()
            
            # Update all departments using this shift for backward compatibility
            departments = Department.objects.filter(shift=shift)
            for dept in departments:
                dept.shift_start = shift.start_time
                dept.shift_end = shift.end_time
                dept.save()
            
            messages.success(request, f'Shift "{shift.name}" updated successfully.')
            return redirect('shift_list')
        
        # If GET request, return shift details as JSON
        return JsonResponse({
            'id': shift.id,
            'name': shift.name,
            'start_time': shift.start_time.strftime('%H:%M'),
            'end_time': shift.end_time.strftime('%H:%M'),
            'break_duration': shift.break_duration,
            'is_night_shift': shift.is_night_shift,
            'description': shift.description
        })
        
    except Shift.DoesNotExist:
        if request.method == 'GET':
            return JsonResponse({'error': 'Shift not found'}, status=404)
        messages.error(request, 'Shift not found.')
        return redirect('shift_list')

def shift_delete(request, shift_id):
    try:
        shift = Shift.objects.get(id=shift_id)
        name = shift.name
        
        # Update departments using this shift
        departments = Department.objects.filter(shift=shift)
        for dept in departments:
            dept.shift = None
            dept.shift_start = None
            dept.shift_end = None
            dept.save()
        
        shift.delete()
        messages.success(request, f'Shift "{name}" deleted successfully.')
    except Shift.DoesNotExist:
        messages.error(request, 'Shift not found.')
    
    return redirect('shift_list')

def file_maintenance_dashboard(request):
    return render(request, 'ui/file_maintenance_dashboard.html', {'user': request.user})

# Department Maintenance Views
def department_list(request):
    departments = Department.objects.all().order_by('name')
    employees = Personnel.objects.all().order_by('name')
    shifts = Shift.objects.all().order_by('name')
    return render(request, 'ui/department_list.html', {
        'departments': departments,
        'employees': employees,
        'shifts': shifts,
        'user': request.user
    })

def department_add(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        department_head_id = request.POST.get('department_head')
        shift_id = request.POST.get('shift')
        payroll_frequency = request.POST.get('payroll_frequency')
        
        department = Department(name=name)
        
        if department_head_id:
            try:
                department_head = Personnel.objects.get(id=department_head_id)
                department.department_head = department_head
            except Personnel.DoesNotExist:
                pass
        
        if shift_id:
            try:
                shift = Shift.objects.get(id=shift_id)
                department.shift = shift
                # For backward compatibility
                department.shift_start = shift.start_time
                department.shift_end = shift.end_time
            except Shift.DoesNotExist:
                pass

        if payroll_frequency:
            department.payroll_frequency = payroll_frequency
        
        department.save()
        messages.success(request, f'Department "{name}" added successfully.')
        return redirect('department_list')
    
    return redirect('department_list')

def department_edit(request, dept_id):
    try:
        department = Department.objects.get(id=dept_id)
        
        if request.method == 'POST':
            name = request.POST.get('name')
            department_head_id = request.POST.get('department_head')
            shift_id = request.POST.get('shift')
            payroll_frequency = request.POST.get('payroll_frequency')
            
            department.name = name
            
            if department_head_id:
                try:
                    department_head = Personnel.objects.get(id=department_head_id)
                    department.department_head = department_head
                except Personnel.DoesNotExist:
                    department.department_head = None
            else:
                department.department_head = None
                
            if shift_id:
                try:
                    shift = Shift.objects.get(id=shift_id)
                    department.shift = shift
                    # For backward compatibility
                    department.shift_start = shift.start_time
                    department.shift_end = shift.end_time
                except Shift.DoesNotExist:
                    department.shift = None
                    department.shift_start = None
                    department.shift_end = None
            else:
                department.shift = None
                department.shift_start = None
                department.shift_end = None

            if payroll_frequency:
                department.payroll_frequency = payroll_frequency
            else:
                department.payroll_frequency = None
            
            department.save()
            messages.success(request, f'Department "{name}" updated successfully.')
            return redirect('department_list')
    except Department.DoesNotExist:
        messages.error(request, 'Department not found.')
        
    return redirect('department_list')

def department_delete(request, dept_id):
    try:
        department = Department.objects.get(id=dept_id)
        name = department.name
        department.delete()
        messages.success(request, f'Department "{name}" deleted successfully.')
    except Department.DoesNotExist:
        messages.error(request, 'Department not found.')
    
    return redirect('department_list')

# Employee Maintenance Views
def employee_maintenance(request):
    # Get all employees with pagination
    employees_list = Personnel.objects.all().order_by('name')
    
    # Add department and position information
    for employee in employees_list:
        try:
            employment_details = EmploymentDetails.objects.get(personnel=employee)
            employee.department = employment_details.department
            employee.position = employment_details.position
            employee.status = employment_details.status
        except EmploymentDetails.DoesNotExist:
            employee.department = None
            employee.position = None
            employee.status = None
    
    # Pagination
    paginator = Paginator(employees_list, 10)  # Show 10 employees per page
    page = request.GET.get('page')
    
    try:
        employees = paginator.page(page)
    except PageNotAnInteger:
        # If page is not an integer, deliver first page
        employees = paginator.page(1)
    except EmptyPage:
        # If page is out of range, deliver last page of results
        employees = paginator.page(paginator.num_pages)
    
    context = {
        'employees': employees,
        'user': request.user
    }
    
    return render(request, 'ui/employee_maintenance.html', context)

def employee_add(request):
    if request.method == 'POST':
        # Get form data
        name = request.POST.get('name')
        employee_id = request.POST.get('employee_id')
        birthdate = request.POST.get('birthdate')
        birth_place = request.POST.get('birth_place')
        present_address = request.POST.get('present_address')
        provincial_address = request.POST.get('provincial_address')
        marital_status = request.POST.get('marital_status')
        spouse_name = request.POST.get('spouse_name')
        
        # Employment details
        department_id = request.POST.get('department')
        position_id = request.POST.get('position')
        status = request.POST.get('status')
        date_hired = request.POST.get('date_hired')
        latest_evaluation = request.POST.get('latest_evaluation')
        basic_salary = request.POST.get('basic_salary')
        shift_id = request.POST.get('shift')
        biometrics_id = request.POST.get('biometrics_id')
        
        # Get department object if ID is provided
        department = None
        if department_id:
            try:
                # Try to convert to integer for ID lookup
                department_id_int = int(department_id)
                department = Department.objects.get(id=department_id_int)
            except (ValueError, Department.DoesNotExist):
                # If conversion fails or department doesn't exist, pass
                pass
        
        # Validate required fields
        if not name:
            messages.error(request, 'Employee name is required.')
            return redirect('employee_add')
        
        if not basic_salary:
            messages.error(request, 'Salary rate is required.')
            return redirect('employee_add')
        
        # Auto-generate employee ID if not provided
        if not employee_id:
            # New format: [DeptCode][YY][MM]-[###]
            now = timezone.now()
            year_month = now.strftime('%y%m')
            
            # Get department code (first letter of department name)
            dept_code = 'X'  # Default if no department
            if department_id:
                try:
                    department = Department.objects.get(id=department_id)
                    # Use first letter of department name
                    dept_code = department.name[0].upper()
                    
                    # Check for duplicates and use first two letters if needed
                    other_depts = Department.objects.filter(name__startswith=department.name[0])
                    if other_depts.count() > 1 and len(department.name) > 1:
                        dept_code = department.name[:2].upper()
                except Department.DoesNotExist:
                    pass
            
            prefix = f"{dept_code}{year_month}"
            # Count existing employees with this prefix for the month
            existing = Personnel.objects.filter(employee_id__startswith=prefix).count()
            sequence = f"{existing + 1:03d}"
            employee_id = f"{prefix}-{sequence}"
        
        # Create Personnel record
        personnel = Personnel(
            name=name,
            employee_id=employee_id,
            birthdate=birthdate if birthdate else None,
            birth_place=birth_place,
            present_address=present_address,
            provincial_address=provincial_address,
            marital_status=marital_status,
            spouse_name=spouse_name
        )
        personnel.save()
        
        # Create EmploymentDetails record
        try:
            department = Department.objects.get(id=department_id) if department_id else None
        except Department.DoesNotExist:
            department = None
            
        try:
            position = Position.objects.get(id=position_id) if position_id else None
        except Position.DoesNotExist:
            position = None
            
        try:
            shift = Shift.objects.get(id=shift_id) if shift_id else None
        except Shift.DoesNotExist:
            shift = None
        
        employment_details = EmploymentDetails(
            personnel=personnel,
            department=department,
            position=position,
            status=status,
            date_hired=date_hired if date_hired else None,
            latest_evaluation=latest_evaluation if latest_evaluation else None,
            basic_salary=basic_salary,
            biometrics_id=biometrics_id,
            shift=shift
        )
        employment_details.save()
        
        messages.success(request, f'Employee "{name}" added successfully with ID: {employee_id}')
        return redirect('employee_maintenance')
    
    # GET request - show form
    departments = Department.objects.all().order_by('name')
    positions = Position.objects.all().order_by('position_name')
    shifts = Shift.objects.all().order_by('name')
    
    context = {
        'departments': departments,
        'positions': positions,
        'shifts': shifts,
        'user': request.user
    }
    
    return render(request, 'ui/employee_form.html', context)

def employee_edit(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
    except Personnel.DoesNotExist:
        messages.error(request, 'Employee not found.')
        return redirect('employee_maintenance')
    
    try:
        employment_details = EmploymentDetails.objects.get(personnel=employee)
    except EmploymentDetails.DoesNotExist:
        employment_details = None
    
    if request.method == 'POST':
        # Get form data
        name = request.POST.get('name')
        employee_id_new = request.POST.get('employee_id')  # Allow editing employee ID
        birthdate = request.POST.get('birthdate')
        birth_place = request.POST.get('birth_place')
        present_address = request.POST.get('present_address')
        provincial_address = request.POST.get('provincial_address')
        marital_status = request.POST.get('marital_status')
        spouse_name = request.POST.get('spouse_name')
        
        # Employment details
        department_id = request.POST.get('department')
        position_id = request.POST.get('position')
        status = request.POST.get('status')
        date_hired = request.POST.get('date_hired')
        latest_evaluation = request.POST.get('latest_evaluation')
        basic_salary = request.POST.get('basic_salary')
        shift_id = request.POST.get('shift')
        biometrics_id = request.POST.get('biometrics_id')
        
        # Validate required fields
        if not name:
            messages.error(request, 'Employee name is required.')
            return redirect('employee_edit', employee_id=employee_id)
        
        if not basic_salary:
            messages.error(request, 'Salary rate is required.')
            return redirect('employee_edit', employee_id=employee_id)
        
        # Update Personnel record
        employee.name = name
        # Auto-generate employee ID if blank or empty (edit mode)
        if not employee_id_new or not employee_id_new.strip():
            # New format: [DeptCode][YY][MM]-[###]
            now = timezone.now()
            year_month = now.strftime('%y%m')
            
            # Get department code (first letter of department name)
            dept_code = 'X'  # Default if no department
            if department_id:
                try:
                    department = Department.objects.get(id=department_id)
                    # Use first letter of department name
                    dept_code = department.name[0].upper()
                    
                    # Check for duplicates and use first two letters if needed
                    other_depts = Department.objects.filter(name__startswith=department.name[0])
                    if other_depts.count() > 1 and len(department.name) > 1:
                        dept_code = department.name[:2].upper()
                except Department.DoesNotExist:
                    pass
            
            prefix = f"{dept_code}{year_month}"
            # Count existing employees with this prefix for the month
            existing = Personnel.objects.filter(employee_id__startswith=prefix).exclude(id=employee.id).count()
            sequence = f"{existing + 1:03d}"
            employee.employee_id = f"{prefix}-{sequence}"
        else:
            employee.employee_id = employee_id_new
        employee.birthdate = birthdate if birthdate else None
        employee.birth_place = birth_place
        employee.present_address = present_address
        employee.provincial_address = provincial_address
        employee.marital_status = marital_status
        employee.spouse_name = spouse_name
        employee.save()
        
        # Update or create EmploymentDetails record
        try:
            department = Department.objects.get(id=department_id) if department_id else None
        except Department.DoesNotExist:
            department = None
            
        try:
            position = Position.objects.get(id=position_id) if position_id else None
        except Position.DoesNotExist:
            position = None
            
        try:
            shift = Shift.objects.get(id=shift_id) if shift_id else None
        except Shift.DoesNotExist:
            shift = None
        
        if employment_details:
            employment_details.department = department
            employment_details.position = position
            employment_details.status = status
            employment_details.date_hired = date_hired if date_hired else None
            employment_details.latest_evaluation = latest_evaluation if latest_evaluation else None
            employment_details.basic_salary = basic_salary
            employment_details.biometrics_id = biometrics_id
            employment_details.shift = shift
            employment_details.save()
        else:
            employment_details = EmploymentDetails(
                personnel=employee,
                department=department,
                position=position,
                status=status,
                date_hired=date_hired if date_hired else None,
                latest_evaluation=latest_evaluation if latest_evaluation else None,
                basic_salary=basic_salary,
                biometrics_id=biometrics_id,
                shift=shift
            )
            employment_details.save()
        
        messages.success(request, f'Employee "{name}" updated successfully.')
        return redirect('employee_maintenance')
    
    # GET request - show form with data
    departments = Department.objects.all().order_by('name')
    positions = Position.objects.all().order_by('position_name')
    shifts = Shift.objects.all().order_by('name')
    
    context = {
        'employee': employee,
        'employment_details': employment_details,
        'departments': departments,
        'positions': positions,
        'shifts': shifts,
        'user': request.user
    }
    
    return render(request, 'ui/employee_form.html', context)

def employee_view(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
    except Personnel.DoesNotExist:
        messages.error(request, 'Employee not found.')
        return redirect('employee_maintenance')
    
    try:
        employment_details = EmploymentDetails.objects.get(personnel=employee)
    except EmploymentDetails.DoesNotExist:
        employment_details = None
    
    context = {
        'employee': employee,
        'employment_details': employment_details,
        'user': request.user
    }
    
    return render(request, 'ui/employee_view.html', context)

def employee_delete(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
        name = employee.name
        employee.delete()  # This will cascade delete related records
        messages.success(request, f'Employee "{name}" deleted successfully.')
    except Personnel.DoesNotExist:
        messages.error(request, 'Employee not found.')
    
    return redirect('employee_maintenance')


# Position Management Views
def position_list(request):
    positions = Position.objects.all().order_by('position_name')
    departments = Department.objects.all().order_by('name')
    return render(request, 'ui/position_list.html', {
        'positions': positions,
        'departments': departments,
        'user': request.user
    })

def position_add(request):
    if request.method == 'POST':
        position_name = request.POST.get('position_name')
        description = request.POST.get('description')
        department_id = request.POST.get('department')
        
        # Get department if specified
        department = None
        if department_id:
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                pass
        
        position = Position(
            position_name=position_name,
            description=description,
            department=department
        )
        position.save()
        
        messages.success(request, f'Position "{position_name}" added successfully.')
        return redirect('position_list')
    
    return redirect('position_list')

def position_edit(request, position_id):
    try:
        position = Position.objects.get(id=position_id)
    except Position.DoesNotExist:
        messages.error(request, 'Position not found.')
        return redirect('position_list')
    
    if request.method == 'POST':
        position_name = request.POST.get('position_name')
        description = request.POST.get('description')
        department_id = request.POST.get('department')
        
        # Get department if specified
        department = None
        if department_id:
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                pass
        
        position.position_name = position_name
        position.description = description
        position.department = department
        position.save()
        
        messages.success(request, f'Position "{position_name}" updated successfully.')
        return redirect('position_list')
    
    return redirect('position_list')

def position_delete(request, position_id):
    try:
        position = Position.objects.get(id=position_id)
        name = position.position_name
        
        # Check if position is in use by any employees
        if EmploymentDetails.objects.filter(position=position).exists():
            messages.error(request, f'Cannot delete position "{name}" because it is assigned to employees.')
            return redirect('position_list')
        
        position.delete()
        messages.success(request, f'Position "{name}" deleted successfully.')
    except Position.DoesNotExist:
        messages.error(request, 'Position not found.')
    
    return redirect('position_list')