import datetime
import re
import io
import logging
import base64
import subprocess
import os
from pathlib import Path
from django.shortcuts import render, redirect, get_object_or_404
from django.core.paginator import Paginator, PageNotAnInteger, EmptyPage
from django.contrib import messages
from .models import (
    Personnel,
    EmploymentDetails,
    Dependent,
    Parent,
    Education,
    EmploymentHistory,
    Identification,
    Position,
    Attendance,
    Department,
    Shift,
    StatutoryContribution,
    CompanyDeduction,
    CustomUser,
    Event,
    Payroll,
    LeaveRequest,
    Holiday,
    ReferenceTable,
    ActivityLog,
    Notification,
)
from django.utils import timezone
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt, ensure_csrf_cookie
from django.views.decorators.http import require_POST
import json
import calendar
from datetime import date, timedelta
from django.contrib.auth.hashers import make_password

from django.contrib.auth.decorators import login_required

from django.contrib.auth import authenticate, login, logout


from django.views.decorators.http import require_GET
from django.db import transaction
from django.core.files.base import ContentFile

# Initialize logger
logger = logging.getLogger(__name__)


# ===================== Notifications Helpers & APIs =====================
def _create_notification_for_hr(
    verb,
    description="",
    url=None,
    target_model=None,
    target_id=None,
    actor=None,
    metadata=None,
):
    """Create a notification for all HR/Admin users"""
    try:
        recipients = CustomUser.objects.filter(role__in=["hr", "admin"], is_active=True)
        notif_list = []
        for recipient in recipients:
            notif_list.append(
                Notification(
                    recipient=recipient,
                    actor=actor,
                    verb=verb,
                    description=description,
                    url=url,
                    target_model=target_model,
                    target_id=target_id,
                    metadata=metadata or {},
                )
            )
        if notif_list:
            Notification.objects.bulk_create(notif_list)
    except Exception as e:
        logging.error(f"Failed to create notifications: {e}")


@login_required
@require_GET
def notifications_list(request):
    """Return notifications for the current HR/Admin user with unread count"""
    if request.user.role not in ["hr", "admin"]:
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)

    unread_only = request.GET.get("unread_only") == "1"
    limit = int(request.GET.get("limit", 20))

    qs = Notification.objects.filter(recipient=request.user)
    if unread_only:
        qs = qs.filter(read_at__isnull=True)

    qs = qs.order_by("-created_at")[:limit]

    unread_count = Notification.objects.filter(
        recipient=request.user, read_at__isnull=True
    ).count()

    items = []
    for n in qs:
        items.append(
            {
                "id": n.id,
                "verb": n.verb,
                "description": n.description,
                "url": n.url or "",
                "created_at": n.created_at.strftime("%Y-%m-%d %H:%M:%S"),
                "is_read": n.read_at is not None,
                "actor": getattr(n.actor, "username", None),
                "metadata": n.metadata or {},
            }
        )

    return JsonResponse(
        {"success": True, "unread_count": unread_count, "notifications": items}
    )


@login_required
@require_POST
def notification_mark_read(request, pk):
    if request.user.role not in ["hr", "admin"]:
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)
    try:
        n = Notification.objects.get(id=pk, recipient=request.user)
        n.mark_read()
        return JsonResponse({"success": True})
    except Notification.DoesNotExist:
        return JsonResponse({"success": False, "error": "Not found"}, status=404)


@login_required
@require_POST
def notification_mark_unread(request, pk):
    if request.user.role not in ["hr", "admin"]:
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)
    try:
        n = Notification.objects.get(id=pk, recipient=request.user)
        n.mark_unread()
        return JsonResponse({"success": True})
    except Notification.DoesNotExist:
        return JsonResponse({"success": False, "error": "Not found"}, status=404)


@login_required
@require_POST
def notifications_mark_all_read(request):
    if request.user.role not in ["hr", "admin"]:
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)
    Notification.objects.filter(recipient=request.user, read_at__isnull=True).update(
        read_at=timezone.now()
    )
    return JsonResponse({"success": True})


def log_user_activity(
    user, action, description, target_model=None, target_id=None, request=None
):
    """Utility function to log user activities"""
    try:
        ip_address = None
        user_agent = None

        if request:
            # Get IP address
            x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
            if x_forwarded_for:
                ip_address = x_forwarded_for.split(",")[0]
            else:
                ip_address = request.META.get("REMOTE_ADDR")

            # Get user agent
            user_agent = request.META.get("HTTP_USER_AGENT", "")

        ActivityLog.objects.create(
            user=user,
            action=action,
            description=description,
            target_model=target_model,
            target_id=target_id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
    except Exception as e:
        # Log the error but don't break the main functionality
        import logging

        logging.error(f"Failed to log user activity: {e}")


def generate_department_code(department_name):
    """
    Generate department code abbreviation from department name.
    Examples:
    - Information Technology -> IT
    - Human Resources -> HR
    - Sales -> SA
    - Accounting -> AC
    """
    name = department_name.upper().strip()

    # Common department abbreviations
    dept_abbreviations = {
        "INFORMATION TECHNOLOGY": "IT",
        "HUMAN RESOURCES": "HR",
        "ACCOUNTING": "AC",
        "FINANCE": "FN",
        "SALES": "SA",
        "MARKETING": "MK",
        "OPERATIONS": "OP",
        "PRODUCTION": "PR",
        "QUALITY ASSURANCE": "QA",
        "RESEARCH AND DEVELOPMENT": "RD",
        "CUSTOMER SERVICE": "CS",
        "ADMINISTRATION": "AD",
        "PURCHASING": "PU",
        "DELIVERY": "DL",
        "MANAGEMENT": "MG",
        "MAINTENANCE": "MT",
        "SECURITY": "SC",
        "WAREHOUSE": "WH",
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
        return "".join(word[0] for word in words[:2])
    else:
        return name[:2] if len(name) >= 2 else name


def generate_position_code(position_name):
    """
    Generate position code abbreviation from position name.
    Handles special characters and creates meaningful abbreviations.
    Examples:
    - Software Developer -> SD
    - Sales & Marketing Executives -> SME
    - Human Resources Manager -> HM
    - Quality Assurance/Testing -> QAT
    """
    # Clean the position name - remove special characters and normalize
    import re

    name = position_name.upper().strip()

    # Remove special characters and replace with spaces
    name = re.sub(r"[&/\-.,;:()[\]{}|\\~`!@#$%^*+=<>?]", " ", name)
    # Clean up multiple spaces
    name = re.sub(r"\s+", " ", name).strip()

    # Common position abbreviations (including cleaned versions)
    position_abbreviations = {
        "SOFTWARE DEVELOPER": "SD",
        "SOFTWARE ENGINEER": "SE",
        "SYSTEM ADMINISTRATOR": "SA",
        "DATABASE ADMINISTRATOR": "DA",
        "WEB DEVELOPER": "WD",
        "MOBILE DEVELOPER": "MD",
        "HUMAN RESOURCES MANAGER": "HM",
        "HR SPECIALIST": "HS",
        "RECRUITER": "RC",
        "ACCOUNTANT": "AC",
        "ACCOUNTING CLERK": "CL",
        "BOOKKEEPER": "BK",
        "FINANCIAL ANALYST": "FA",
        "SALES REPRESENTATIVE": "SR",
        "SALES MANAGER": "SM",
        "SALES MARKETING EXECUTIVES": "SME",  # Fixed: Sales & Marketing Executives
        "SALES MARKETING EXECUTIVE": "SME",
        "SALES AND MARKETING EXECUTIVE": "SME",
        "SALES AND MARKETING EXECUTIVES": "SME",
        "MARKETING SPECIALIST": "MS",
        "MARKETING MANAGER": "MM",
        "MARKETING EXECUTIVE": "ME",
        "CUSTOMER SERVICE REPRESENTATIVE": "CR",
        "CUSTOMER SERVICE MANAGER": "CM",
        "OPERATIONS MANAGER": "OM",
        "PRODUCTION SUPERVISOR": "PS",
        "QUALITY ASSURANCE SPECIALIST": "QS",
        "QUALITY ASSURANCE TESTING": "QAT",
        "QUALITY ASSURANCE TESTER": "QAT",
        "ADMINISTRATIVE ASSISTANT": "AA",
        "EXECUTIVE ASSISTANT": "EA",
        "OFFICE MANAGER": "OF",
        "GENERAL MANAGER": "GM",
        "PROJECT MANAGER": "PM",
        "TEAM LEADER": "TL",
        "SUPERVISOR": "SV",
        "COORDINATOR": "CO",
        "ANALYST": "AN",
        "SPECIALIST": "SP",
        "TECHNICIAN": "TC",
        "ENGINEER": "EN",
        "DEVELOPER": "DV",
        "MANAGER": "MG",
        "ASSISTANT": "AS",
        "CLERK": "CK",
        "OFFICER": "OF",
        "EXECUTIVE": "EX",
        "DIRECTOR": "DR",
        "VICE PRESIDENT": "VP",
        "PRESIDENT": "PR",
        "CHIEF EXECUTIVE OFFICER": "CEO",
        "CHIEF TECHNOLOGY OFFICER": "CTO",
        "CHIEF FINANCIAL OFFICER": "CFO",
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
    words = [
        word for word in name.split() if len(word) > 1
    ]  # Filter out single letters

    if len(words) >= 3:
        # For 3+ words, use first letter of first 3 words
        return "".join(word[0] for word in words[:3])
    elif len(words) == 2:
        # For 2 words, use first letter of each
        return "".join(word[0] for word in words[:2])
    elif len(words) == 1:
        # For single word, use first 2-3 letters
        word = words[0]
        if len(word) >= 3:
            return word[:3]
        else:
            return word[:2] if len(word) >= 2 else word
    else:
        # Fallback for edge cases
        return "GEN"


from django.contrib.auth.forms import AuthenticationForm
from .forms import UserProfileForm, EventForm
from .models import CustomUser
from django.db import connections, transaction, models
from django.db.models import Sum, Q, Count
from django.db.models.functions import TruncMonth
from django.views.decorators.http import require_POST
from django.contrib.auth.models import User
from django.http import HttpResponse, FileResponse
import os
from django.conf import settings
from django.contrib.auth import authenticate, login as auth_login
from django.contrib.auth import get_user_model
from datetime import datetime, time, timedelta, date
from django.views.decorators.http import require_POST
import logging


@login_required
@require_POST
def archive_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.is_archived = True
        personnel.save()
        return JsonResponse(
            {"success": True, "message": "Employee archived successfully."}
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
@require_POST
def restore_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.is_archived = False
        personnel.save()
        return JsonResponse(
            {"success": True, "message": "Employee restored successfully."}
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
@require_POST
def delete_employee(request, personnel_id):
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        personnel.delete()
        return JsonResponse(
            {"success": True, "message": "Employee permanently deleted."}
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


from django.db.models import Sum
from django.urls import reverse, reverse_lazy
from django.http import JsonResponse
import holidays

# Use the custom user model
CustomUser = get_user_model()


def create_employee_system_account(
    personnel, first_name=None, middle_name=None, last_name=None
):
    """
    Create a system account for an employee with default credentials.

    Args:
        personnel: Personnel instance
        first_name: Employee's first name (optional, will parse from personnel.name if not provided)
        middle_name: Employee's middle name (optional)
        last_name: Employee's last name (optional, will parse from personnel.name if not provided)

    Returns:
        CustomUser instance or None if creation failed
    """
    try:
        # Skip if account already exists
        if personnel.system_account:
            return personnel.system_account

        # Use provided names or parse from personnel.name as fallback
        if not first_name or not last_name:
            # Parse the employee name to get first and last name (fallback)
            name_parts = personnel.name.strip().split()
            if len(name_parts) >= 2:
                first_name = first_name or name_parts[0]
                last_name = last_name or " ".join(
                    name_parts[1:]
                )  # Handle multiple last names
            else:
                first_name = first_name or personnel.name
                last_name = last_name or ""

        # Clean up the names
        first_name = first_name.strip() if first_name else ""
        middle_name = middle_name.strip() if middle_name else ""
        last_name = last_name.strip() if last_name else ""

        # Generate username from employee ID or name
        if personnel.employee_id:
            username = personnel.employee_id.lower().replace("-", "_")
        else:
            # Fallback to name-based username
            username = f"{first_name.lower()}_{last_name.lower().replace(' ', '_')}"

        # Ensure username is unique
        base_username = username
        counter = 1
        while CustomUser.objects.filter(username=username).exists():
            username = f"{base_username}_{counter}"
            counter += 1

        # Generate default password: lastname_12345 (all lowercase)
        if last_name:
            default_password = f"{last_name.lower().replace(' ', '_')}_12345"
        else:
            default_password = f"{first_name.lower()}_12345"

        # Create the system account
        system_account = CustomUser.objects.create(
            username=username,
            first_name=first_name,
            middle_name=middle_name,
            last_name=last_name,
            role="employee",  # Default role
            is_active=True,  # Active by default for immediate testing
            is_staff=False,
        )

        # Set the password
        system_account.set_password(default_password)
        system_account.save()

        # Link the account to the personnel record
        personnel.system_account = system_account
        personnel.save()

        logging.info(
            f"Created system account for {personnel.name} with username: {username}"
        )
        return system_account

    except Exception as e:
        logging.error(f"Failed to create system account for {personnel.name}: {str(e)}")
        return None


@login_required
def get_positions_for_department(request, department_id):
    """
    API endpoint to get a list of positions for a given department.
    Returns a JSON response.
    """
    try:
        department = Department.objects.get(id=department_id)
    except Department.DoesNotExist:
        return JsonResponse({"error": "Department not found"}, status=404)

    positions = Position.objects.filter(department=department).order_by("position_name")

    positions_data = list(positions.values("id", "position_name"))

    return JsonResponse({"positions": positions_data})


def get_date(req_day):
    if req_day:
        year, month = (int(x) for x in req_day.split("-"))
        return date(year, month, day=1)
    return date.today()


def prev_month(d):
    first = d.replace(day=1)
    prev_month_date = first - timedelta(days=1)
    return f"month={prev_month_date.year}-{prev_month_date.month:02d}"


def next_month(d):
    days_in_month = calendar.monthrange(d.year, d.month)[1]
    last = d.replace(day=days_in_month)
    next_month_date = last + timedelta(days=1)
    return f"month={next_month_date.year}-{next_month_date.month:02d}"


def _get_payroll_events(year, month):
    """Helper to generate fixed bi-weekly payroll events for a given month and year."""
    events_map = {}
    _, num_days = calendar.monthrange(year, month)

    # Payday on the 15th and last day
    payday1_date = date(year, month, 15)
    events_map[payday1_date] = Event(
        title="Payday", date=payday1_date, event_type="payday"
    )
    payday2_date = date(year, month, num_days)
    if payday2_date not in events_map:
        events_map[payday2_date] = Event(
            title="Payday", date=payday2_date, event_type="payday"
        )

    # Cutoff on the 13th and 28th
    cutoff1_date = date(year, month, 13)
    events_map[cutoff1_date] = Event(
        title="Cutoff", date=cutoff1_date, event_type="cutoff"
    )
    if num_days >= 28:
        cutoff2_date = date(year, month, 28)
        if cutoff2_date not in events_map:
            events_map[cutoff2_date] = Event(
                title="Cutoff", date=cutoff2_date, event_type="cutoff"
            )

    return events_map


@login_required
@require_POST
def add_calendar_event(request):
    try:
        # Handle both JSON and FormData
        if request.content_type == "application/json":
            data = json.loads(request.body)
            event_type = data.get("type")
            date_str = data.get("date")
            title = data.get("title", "")
        else:
            # Handle FormData from JavaScript
            event_type = request.POST.get("event_type")
            date_str = request.POST.get("date")
            title = request.POST.get("title", "")

        # Debug logging
        logging.info(
            f"Received event data - type: {event_type}, date: {date_str}, title: {title}"
        )
        logging.info(f"Request POST data: {dict(request.POST)}")
        logging.info(f"Content type: {request.content_type}")

        if not all([event_type, date_str]):
            return JsonResponse(
                {"status": "error", "message": "Missing required fields."}, status=400
            )

        if event_type not in ["payday", "cutoff", "custom"]:
            return JsonResponse(
                {"status": "error", "message": "Invalid event type."}, status=400
            )

        if event_type == "custom" and not title:
            return JsonResponse(
                {"status": "error", "message": "Title is required for custom events."},
                status=400,
            )

        title = {"payday": "Payday", "cutoff": "Cutoff"}.get(event_type, title)

        # Handle multiple date formats
        event_date = None
        date_formats = ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"]
        for fmt in date_formats:
            try:
                event_date = datetime.strptime(date_str, fmt).date()
                logging.info(
                    f"Successfully parsed date {date_str} with format {fmt} to {event_date}"
                )
                break
            except ValueError:
                continue

        if not event_date:
            logging.error(f"Failed to parse date: {date_str}")
            return JsonResponse(
                {"status": "error", "message": f"Invalid date format: {date_str}"},
                status=400,
            )

        if event_type in ["payday", "cutoff"]:
            # For payday/cutoff, find an existing event of the same type for the month and update it.
            # If none exists, create a new one.
            existing_event = Event.objects.filter(
                event_type=event_type,
                date__year=event_date.year,
                date__month=event_date.month,
            ).first()

            if existing_event:
                existing_event.date = event_date
                existing_event.save()
            else:
                Event.objects.create(
                    event_type=event_type, title=title, date=event_date
                )

        elif event_type == "custom":
            # For custom events, always create a new one.
            Event.objects.create(event_type="custom", title=title, date=event_date)

        return JsonResponse(
            {"status": "success", "message": "Event added successfully."}
        )

    except json.JSONDecodeError:
        return JsonResponse({"status": "error", "message": "Invalid JSON."}, status=400)
    except Exception as e:
        logging.error(f"Error adding calendar event: {e}")
        return JsonResponse(
            {"status": "error", "message": "An unexpected error occurred."}, status=500
        )


@login_required
@require_POST
def update_special_day(request):
    try:
        date_str = request.POST.get("date")
        day_type = request.POST.get("type")  # 'payday', 'cutoff', or 'clear'

        if not date_str:
            return JsonResponse(
                {"status": "error", "message": "Date not provided."}, status=400
            )

        target_date = datetime.strptime(date_str, "%Y-%m-%d").date()

        if day_type == "clear":
            # Remove any custom events on this date
            Event.objects.filter(
                date=target_date, event_type__in=["payday", "cutoff", "holiday"]
            ).delete()

            # Also remove any "removed_" events for this date (in case it was previously cleared)
            Event.objects.filter(
                date=target_date, event_type__in=["removed_payday", "removed_cutoff"]
            ).delete()

            # Check if this date has default payroll events that need to be hidden
            default_events = _get_payroll_events(target_date.year, target_date.month)
            if target_date in default_events:
                default_event = default_events[target_date]
                # Create a removal event to hide the default
                Event.objects.create(
                    date=target_date,
                    event_type="removed_" + default_event.event_type,
                    title="Removed",
                )

            return JsonResponse(
                {"status": "success", "message": "Designation cleared."}
            )
        else:
            # This is the old "Set as Payday/Cutoff" functionality
            # We'll keep it but improve it to prevent duplicates

            # Remove any existing custom events of the same type for this month
            existing_custom_events = Event.objects.filter(
                event_type=day_type,
                date__year=target_date.year,
                date__month=target_date.month,
            )

            # Also remove any "removed_" events of the same type for this month
            Event.objects.filter(
                event_type="removed_" + day_type,
                date__year=target_date.year,
                date__month=target_date.month,
            ).delete()

            # Clear any existing designation on the target date
            Event.objects.filter(
                date=target_date, event_type__in=["payday", "cutoff"]
            ).delete()

            # For each existing custom event, if it was overriding a default date,
            # we need to restore the default by removing the custom event
            for existing_event in existing_custom_events:
                existing_date = existing_event.date
                # Check if this was overriding a default date
                default_events = _get_payroll_events(
                    existing_date.year, existing_date.month
                )
                if (
                    existing_date in default_events
                    and default_events[existing_date].event_type == day_type
                ):
                    # This custom event was overriding a default - just delete it to restore default
                    pass
                else:
                    # This was a completely custom date - create removal event
                    Event.objects.create(
                        date=existing_date,
                        event_type="removed_" + day_type,
                        title="Removed",
                    )

            # Delete the existing custom events
            existing_custom_events.delete()

            # Create the new event on the target date
            Event.objects.create(
                date=target_date,
                event_type=day_type,
                title="Payday" if day_type == "payday" else "Cutoff",
            )
            return JsonResponse(
                {"status": "success", "message": f"Date set as {day_type}."}
            )

    except Exception as e:
        logging.error(f"Error in update_special_day: {e}")
        return JsonResponse(
            {"status": "error", "message": "An unexpected error occurred."}, status=500
        )


@login_required
def get_payroll_dates(request):
    """Get existing payroll dates for a specific month"""
    try:
        year = int(request.GET.get("year", datetime.now().year))
        month = int(request.GET.get("month", datetime.now().month))

        # Get all payroll events (both default and custom) for the month
        events_map = _get_payroll_events(year, month)

        # Get all user-defined events from DB
        user_events = Event.objects.filter(date__year=year, date__month=month)

        # Handle removed events - filter out default events that have been removed
        removed_events = {}
        for event in user_events:
            if event.event_type.startswith("removed_"):
                original_type = event.event_type.replace("removed_", "")
                removed_events[event.date] = original_type
            elif event.event_type in ["payday", "cutoff"]:
                # Override with custom payroll events
                events_map[event.date] = event

        # Remove default events that have been marked as removed
        for removed_date, removed_type in removed_events.items():
            if (
                removed_date in events_map
                and events_map[removed_date].event_type == removed_type
            ):
                del events_map[removed_date]

        # Separate paydays and cutoffs
        paydays = []
        cutoffs = []

        for event_date, event in events_map.items():
            if event.event_type == "payday":
                paydays.append(
                    {
                        "date": event_date.strftime("%Y-%m-%d"),
                        "day": event_date.day,
                        "display": f"{event_date.strftime('%B %d, %Y')} (Day {event_date.day})",
                    }
                )
            elif event.event_type == "cutoff":
                cutoffs.append(
                    {
                        "date": event_date.strftime("%Y-%m-%d"),
                        "day": event_date.day,
                        "display": f"{event_date.strftime('%B %d, %Y')} (Day {event_date.day})",
                    }
                )

        # Sort by day
        paydays.sort(key=lambda x: x["day"])
        cutoffs.sort(key=lambda x: x["day"])

        return JsonResponse(
            {"status": "success", "paydays": paydays, "cutoffs": cutoffs}
        )

    except Exception as e:
        logging.error(f"Error in get_payroll_dates: {e}")
        return JsonResponse(
            {"status": "error", "message": "Failed to get payroll dates."}, status=500
        )


@login_required
@require_POST
def move_payroll_date(request):
    """Move a payroll date from one day to another"""
    try:
        source_date_str = request.POST.get("source_date")
        target_date_str = request.POST.get("target_date")
        event_type = request.POST.get("event_type")  # 'payday' or 'cutoff'

        if not all([source_date_str, target_date_str, event_type]):
            return JsonResponse(
                {"status": "error", "message": "Missing required parameters."},
                status=400,
            )

        source_date = datetime.strptime(source_date_str, "%Y-%m-%d").date()
        target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()

        # Validate event type
        if event_type not in ["payday", "cutoff"]:
            return JsonResponse(
                {"status": "error", "message": "Invalid event type."}, status=400
            )

        # Check if source and target are in the same month
        if (
            source_date.month != target_date.month
            or source_date.year != target_date.year
        ):
            return JsonResponse(
                {
                    "status": "error",
                    "message": "Can only move dates within the same month.",
                },
                status=400,
            )

        # Check if target date is a default payroll date
        default_events = _get_payroll_events(target_date.year, target_date.month)
        is_default_target = (
            target_date in default_events
            and default_events[target_date].event_type == event_type
        )

        # Check if there's a custom event for the source date
        existing_event = Event.objects.filter(
            date=source_date, event_type=event_type
        ).first()

        if existing_event:
            # Moving an existing custom event
            if is_default_target:
                # Moving back to a default date - just delete the custom event and any removal events
                existing_event.delete()
                # Remove any removal events on the target date to restore the default
                Event.objects.filter(
                    date=target_date, event_type="removed_" + event_type
                ).delete()
            else:
                # Moving to a non-default date - remove any existing events on target and move
                Event.objects.filter(
                    date=target_date, event_type__in=["payday", "cutoff"]
                ).delete()
                existing_event.date = target_date
                existing_event.save()
        else:
            # Moving from a default date
            default_events_source = _get_payroll_events(
                source_date.year, source_date.month
            )
            is_default_source = (
                source_date in default_events_source
                and default_events_source[source_date].event_type == event_type
            )

            if is_default_target:
                # Moving from one default date to another default date
                # This shouldn't happen in normal UI flow, but handle it gracefully
                return JsonResponse(
                    {
                        "status": "error",
                        "message": "Cannot move between default dates.",
                    },
                    status=400,
                )
            else:
                # Moving from default to custom date
                # Remove any existing events on target date
                Event.objects.filter(
                    date=target_date, event_type__in=["payday", "cutoff"]
                ).delete()

                # Create a new custom event on the target date
                Event.objects.create(
                    date=target_date,
                    event_type=event_type,
                    title="Payday" if event_type == "payday" else "Cutoff",
                )

                # If moving from a default date, create a "removal" event to hide the default
                if is_default_source:
                    Event.objects.create(
                        date=source_date,
                        event_type="removed_" + event_type,
                        title="Removed",
                    )

        return JsonResponse(
            {
                "status": "success",
                "message": f"{event_type.title()} moved from {source_date.strftime('%B %d')} to {target_date.strftime('%B %d')}.",
            }
        )

    except Exception as e:
        logging.error(f"Error in move_payroll_date: {e}")
        return JsonResponse(
            {"status": "error", "message": "Failed to move payroll date."}, status=500
        )


@login_required
@require_POST
def restore_payroll_defaults(request):
    """Restore payroll dates to their default configuration"""
    try:
        year = int(request.POST.get("year", datetime.now().year))
        month = int(request.POST.get("month", datetime.now().month))

        # Remove all custom payroll events for the specified month
        Event.objects.filter(
            date__year=year,
            date__month=month,
            event_type__in=["payday", "cutoff", "removed_payday", "removed_cutoff"],
        ).delete()

        return JsonResponse(
            {
                "status": "success",
                "message": f"Payroll dates restored to defaults for {datetime(year, month, 1).strftime('%B %Y')}.",
            }
        )

    except Exception as e:
        logging.error(f"Error in restore_payroll_defaults: {e}")
        return JsonResponse(
            {"status": "error", "message": "Failed to restore payroll defaults."},
            status=500,
        )


@login_required
def employee_attendance(request):
    """Employee attendance page view"""
    if request.user.role != "employee":
        messages.error(request, "Access denied. Employee access required.")
        return redirect("login")

    try:
        # Get employee's personnel record
        personnel = Personnel.objects.get(system_account=request.user)
    except Personnel.DoesNotExist:
        messages.error(request, "Personnel record not found. Please contact HR.")
        return redirect("login")

    # Get current date and month info - use local time
    today = timezone.localtime(timezone.now()).date()
    current_month_start = today.replace(day=1)

    # Get attendance data for current month
    current_month_attendance = Attendance.objects.filter(
        personnel=personnel, date__gte=current_month_start, date__lte=today
    ).order_by("-date")

    # Calculate attendance statistics
    total_present = current_month_attendance.filter(status="present").count()
    total_late = current_month_attendance.filter(status="late").count()
    total_absent = current_month_attendance.filter(status="absent").count()
    total_overtime_hours = (
        current_month_attendance.aggregate(total_ot=models.Sum("overtime_hours"))[
            "total_ot"
        ]
        or 0
    )

    # Get employee's shift and department information
    shift_info = None
    department_name = "Not Assigned"
    try:
        employment_details = EmploymentDetails.objects.get(personnel=personnel)
        if employment_details.department:
            department_name = employment_details.department.name
            if employment_details.department.shift:
                shift_info = employment_details.department.shift
    except EmploymentDetails.DoesNotExist:
        pass

    context = {
        "user": request.user,
        "personnel": personnel,
        "today": today,
        "shift_info": shift_info,
        "department_name": department_name,
        "attendance_records": current_month_attendance,
        "attendance_stats": {
            "present_days": total_present,
            "late_arrivals": total_late,
            "absent_days": total_absent,
            "overtime_hours": total_overtime_hours,
        },
        "current_month_name": today.strftime("%B"),
    }

    return render(request, "ui/employee_attendance.html", context)


@login_required
def get_employee_upcoming_dates(request):
    """Get upcoming cutoff and payday dates for employee dashboard"""
    try:
        today = timezone.localtime(timezone.now()).date()

        # Get all upcoming cutoff and payday events
        upcoming_cutoffs = []
        upcoming_paydays = []

        # Check each month for the next 6 months
        current_date = today
        months_checked = 0

        while months_checked < 6 and (not upcoming_cutoffs or not upcoming_paydays):
            year = current_date.year
            month = current_date.month

            # Get payroll events for this month
            events_map = _get_payroll_events(year, month)

            # Add custom events from database
            custom_events = Event.objects.filter(
                date__year=year, date__month=month, event_type__in=["payday", "cutoff"]
            )

            for event in custom_events:
                events_map[event.date] = event

            # Remove events that have been marked as removed
            removed_events = Event.objects.filter(
                date__year=year,
                date__month=month,
                event_type__in=["removed_payday", "removed_cutoff"],
            )

            removed_map = {}
            for removed in removed_events:
                removed_type = removed.event_type.replace("removed_", "")
                removed_map[removed.date] = removed_type

            # Remove default events that have been marked as removed
            for removed_date, removed_type in removed_map.items():
                if (
                    removed_date in events_map
                    and events_map[removed_date].event_type == removed_type
                ):
                    del events_map[removed_date]

            # Filter events that are in the future
            for event_date, event in events_map.items():
                if event_date >= today:
                    if event.event_type == "cutoff" and not upcoming_cutoffs:
                        days_left = (event_date - today).days
                        upcoming_cutoffs.append(
                            {
                                "date": event_date,
                                "formatted_date": event_date.strftime("%b %d"),
                                "full_date": event_date.strftime("%B %d, %Y"),
                                "days_left": days_left,
                                "days_left_text": f"{days_left} day{'s' if days_left != 1 else ''} left"
                                if days_left > 0
                                else "Today",
                            }
                        )
                    elif event.event_type == "payday" and not upcoming_paydays:
                        days_left = (event_date - today).days
                        upcoming_paydays.append(
                            {
                                "date": event_date,
                                "formatted_date": event_date.strftime("%b %d"),
                                "full_date": event_date.strftime("%B %d, %Y"),
                                "days_left": days_left,
                                "days_left_text": f"{days_left} day{'s' if days_left != 1 else ''} left"
                                if days_left > 0
                                else "Today",
                            }
                        )

            # Move to next month
            if month == 12:
                current_date = current_date.replace(year=year + 1, month=1, day=1)
            else:
                current_date = current_date.replace(month=month + 1, day=1)
            months_checked += 1

        # Ensure we have at least one of each type (fallback to defaults if needed)
        if not upcoming_cutoffs:
            # Calculate next default cutoff (13th or 28th)
            next_cutoff_13 = (
                today.replace(day=13)
                if today.day < 13
                else (today.replace(day=28) if today.day < 28 else None)
            )
            if not next_cutoff_13 or next_cutoff_13 <= today:
                # Move to next month
                if today.month == 12:
                    next_cutoff_13 = date(today.year + 1, 1, 13)
                else:
                    next_cutoff_13 = date(today.year, today.month + 1, 13)

            days_left = (next_cutoff_13 - today).days
            upcoming_cutoffs.append(
                {
                    "date": next_cutoff_13,
                    "formatted_date": next_cutoff_13.strftime("%b %d"),
                    "full_date": next_cutoff_13.strftime("%B %d, %Y"),
                    "days_left": days_left,
                    "days_left_text": f"{days_left} day{'s' if days_left != 1 else ''} left"
                    if days_left > 0
                    else "Today",
                }
            )

        if not upcoming_paydays:
            # Calculate next default payday (15th or last day of month)
            next_payday_15 = today.replace(day=15) if today.day < 15 else None
            if not next_payday_15 or next_payday_15 <= today:
                # Try last day of current month
                import calendar

                last_day = calendar.monthrange(today.year, today.month)[1]
                next_payday_last = today.replace(day=last_day)
                if next_payday_last <= today:
                    # Move to next month (15th)
                    if today.month == 12:
                        next_payday_15 = date(today.year + 1, 1, 15)
                    else:
                        next_payday_15 = date(today.year, today.month + 1, 15)
                else:
                    next_payday_15 = next_payday_last

            days_left = (next_payday_15 - today).days
            upcoming_paydays.append(
                {
                    "date": next_payday_15,
                    "formatted_date": next_payday_15.strftime("%b %d"),
                    "full_date": next_payday_15.strftime("%B %d, %Y"),
                    "days_left": days_left,
                    "days_left_text": f"{days_left} day{'s' if days_left != 1 else ''} left"
                    if days_left > 0
                    else "Today",
                }
            )

        return JsonResponse(
            {
                "status": "success",
                "next_cutoff": upcoming_cutoffs[0] if upcoming_cutoffs else None,
                "next_payday": upcoming_paydays[0] if upcoming_paydays else None,
                "current_date": today.strftime("%Y-%m-%d"),
            }
        )

    except Exception as e:
        logging.error(f"Error in get_employee_upcoming_dates: {e}")
        return JsonResponse(
            {"status": "error", "message": "Failed to fetch upcoming dates"}, status=500
        )


@login_required
def employee_payroll(request):
    """Employee payroll page view"""
    if request.user.role != "employee":
        messages.error(request, "Access denied. Employee access required.")
        return redirect("login")

    try:
        # Get employee's personnel record
        personnel = Personnel.objects.get(system_account=request.user)
    except Personnel.DoesNotExist:
        messages.error(request, "Personnel record not found. Please contact HR.")
        return redirect("login")

    # Get current date for payroll period calculation
    today = timezone.localtime(timezone.now()).date()

    # Determine current pay period (13th/28th cutoff system)
    if today.day <= 15:
        # First half of month
        period_start = today.replace(day=1)
        period_end = today.replace(day=15)
    else:
        # Second half of month
        period_start = today.replace(day=16)
        # Get last day of month
        if today.month == 12:
            next_month = today.replace(year=today.year + 1, month=1, day=1)
        else:
            next_month = today.replace(month=today.month + 1, day=1)
        period_end = next_month - timedelta(days=1)

    # Get current payroll record
    try:
        current_payroll = Payroll.objects.get(
            employee=personnel, period_start=period_start, period_end=period_end
        )
    except Payroll.DoesNotExist:
        # Create a placeholder if no payroll record exists
        current_payroll = {
            "period_start": period_start,
            "period_end": period_end,
            "gross_pay": 0,
            "sss_contribution": 0,
            "philhealth_contribution": 0,
            "pagibig_contribution": 0,
            "st_peter_benefit": 0,
            "late_deduction": 0,
            "other_deductions": 0,
            "total_deductions": 0,
            "net_pay": 0,
            "status": "PENDING",
        }

    # Get payroll history (last 6 months)
    six_months_ago = today - timedelta(days=180)
    payroll_history = (
        Payroll.objects.filter(employee=personnel, period_start__gte=six_months_ago)
        .exclude(period_start=period_start, period_end=period_end)
        .order_by("-period_start")[:10]
    )

    context = {
        "user": request.user,
        "personnel": personnel,
        "current_payroll": current_payroll,
        "payroll_history": payroll_history,
        "today": today,
    }

    return render(request, "ui/employee_payroll.html", context)


@login_required
def get_employee_attendance_data(request):
    """Get employee attendance data for the table"""
    if request.user.role != "employee":
        return JsonResponse({"error": "Access denied"}, status=403)

    try:
        # Get employee's personnel record
        personnel = Personnel.objects.get(system_account=request.user)

        # Get date range (default to current month) - use local time
        today = timezone.localtime(timezone.now()).date()
        month = int(request.GET.get("month", today.month))
        year = int(request.GET.get("year", today.year))

        # Calculate month start and end
        month_start = date(year, month, 1)
        if month == 12:
            month_end = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            month_end = date(year, month + 1, 1) - timedelta(days=1)

        # Get attendance records for the month
        attendance_records = Attendance.objects.filter(
            personnel=personnel, date__gte=month_start, date__lte=month_end
        ).order_by("-date")

        # Format data for the table
        records_data = []
        for record in attendance_records:
            # Calculate total hours worked
            total_hours = 0
            if record.time_in_1 and record.time_out_1:
                time_in = datetime.combine(record.date, record.time_in_1)
                time_out = datetime.combine(record.date, record.time_out_1)
                if record.time_out_1 < record.time_in_1:  # Next day checkout
                    time_out += timedelta(days=1)
                total_hours = (time_out - time_in).total_seconds() / 3600

            # Format times
            time_in_str = (
                record.time_in_1.strftime("%I:%M %p") if record.time_in_1 else "—"
            )
            time_out_str = (
                record.time_out_1.strftime("%I:%M %p") if record.time_out_1 else "—"
            )

            records_data.append(
                {
                    "date": record.date.strftime("%b %d"),
                    "day": record.date.strftime("%A"),
                    "time_in": time_in_str,
                    "time_out": time_out_str,
                    "status": record.status,
                    "hours": f"{total_hours:.1f}" if total_hours > 0 else "0.0",
                    "overtime": f"{record.overtime_hours:.1f}"
                    if record.overtime_hours
                    else "0.0",
                }
            )

        return JsonResponse(
            {"status": "success", "records": records_data, "month": month, "year": year}
        )

    except Personnel.DoesNotExist:
        return JsonResponse({"error": "Personnel record not found"}, status=404)
    except Exception as e:
        logging.error(f"Error in get_employee_attendance_data: {e}")
        return JsonResponse({"error": "Failed to fetch attendance data"}, status=500)


@login_required
@require_POST
def delete_event(request, event_id):
    try:
        event = Event.objects.get(id=event_id, event_type="custom")
        event.delete()
        return JsonResponse(
            {"status": "success", "message": "Event deleted successfully."}
        )
    except Event.DoesNotExist:
        return JsonResponse(
            {"status": "error", "message": "Event not found."}, status=404
        )
    except Exception as e:
        return JsonResponse({"status": "error", "message": str(e)}, status=500)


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
                if isinstance(event_date := getattr(event, "date", None), date):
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
            css_classes += " today"

        # Add background highlight classes based on event types
        if "payday" in event_types:
            css_classes += " cell-payday"
        if "cutoff" in event_types:
            css_classes += " cell-cutoff"
        if "holiday" in event_types:
            css_classes += " cell-holiday"
        if "custom" in event_types:
            css_classes += " cell-custom"

        # Start building the cell HTML
        res = f'<td class="{css_classes}" data-date="{self.year}-{self.month:02d}-{day:02d}">'
        res += f'<div class="day-number">{day}</div>'

        # Add event labels
        for event in sorted(day_events, key=lambda e: e.date):
            delete_icon = (
                f'<span class="delete-event" data-event-id="{event.id}">&times;</span>'
                if event.event_type == "custom"
                else ""
            )
            res += f'<div class="event-label {event.event_type}">{event.title}{delete_icon}</div>'

        res += "</td>"
        return res

    def formatmonth(self, withyear=True):
        return super().formatmonth(self.year, self.month, withyear)


@login_required
def dashboard(request):
    user = request.user

    if user.role in ["admin", "hr"]:
        current_date = get_date(request.GET.get("month", None))
        year, month = current_date.year, current_date.month

        # 1. Get base payroll events
        events_map = _get_payroll_events(year, month)

        # 2. Add Philippine Holidays (can be overridden by custom events)
        for holiday_date, holiday_name in holidays.PH(years=year).items():
            if holiday_date.year == year and holiday_date.month == month:
                events_map.setdefault(
                    holiday_date,
                    Event(title=holiday_name, event_type="holiday", date=holiday_date),
                )

        # 3. Get all user-defined events from DB
        user_events = Event.objects.filter(date__year=year, date__month=month)

        # 4. Handle removed events - filter out default events that have been removed
        removed_events = {}
        for event in user_events:
            if event.event_type.startswith("removed_"):
                original_type = event.event_type.replace("removed_", "")
                removed_events[event.date] = original_type
                # Don't add the removal event itself to the calendar
                continue
            else:
                # Add regular user events (will override defaults and holidays)
                events_map[event.date] = event

        # 5. Remove default events that have been marked as removed
        for removed_date, removed_type in removed_events.items():
            if (
                removed_date in events_map
                and events_map[removed_date].event_type == removed_type
            ):
                del events_map[removed_date]

        all_events_list = list(events_map.values())

        # Pass event objects to the calendar
        cal = EventCalendar(events=all_events_list, year=year, month=month).formatmonth(
            withyear=True
        )

        # Prepare data for dropdowns
        years_range = range(datetime.now().year - 5, datetime.now().year + 5)
        months_list = [(i, datetime(2000, i, 1).strftime("%B")) for i in range(1, 13)]

        # Attendance Rate (today) for admin/hr dashboard
        today = timezone.localtime(timezone.now()).date()
        # Employees considered scheduled: active personnel with any assigned shift either via EmploymentDetails.shift or Department.shift
        scheduled_qs = (
            Personnel.objects.filter(is_archived=False, employmentdetails__isnull=False)
            .filter(
                models.Q(employmentdetails__shift__isnull=False)
                | models.Q(employmentdetails__department__shift__isnull=False)
            )
            .distinct()
        )

        total_scheduled = scheduled_qs.count()
        present_personnel_ids = (
            Attendance.objects.filter(
                date=today,
                personnel__in=scheduled_qs,
                status__in=["present", "late", "half_day"],
            )
            .values_list("personnel_id", flat=True)
            .distinct()
        )
        present_count = len(list(present_personnel_ids))
        attendance_percentage = (
            round((present_count / total_scheduled) * 100, 2)
            if total_scheduled > 0
            else 0
        )

        context = {
            "years_range": years_range,
            "months_list": months_list,
            "current_month_number": month,
            "user_first_name": user.first_name,
            "calendar": cal,
            "prev_month_url": prev_month(current_date),
            "next_month_url": next_month(current_date),
            "today_url": reverse("dashboard"),
            "current_month_name": current_date.strftime("%B"),
            "current_year": year,
            "user": user,
            "total_employees": Personnel.objects.filter(is_archived=False).count(),
            "attendance_percentage": attendance_percentage,
            "pending_payrolls": 0,  # Simplified
            "events_json": json.dumps(
                [
                    {"title": e.title, "date": e.date.isoformat(), "type": e.event_type}
                    for e in all_events_list
                ]
            ),
        }
        return render(request, "ui/dashboard.html", context)

    elif user.role == "employee":
        # Get employee's personnel record
        try:
            personnel = Personnel.objects.get(system_account=user)
        except Personnel.DoesNotExist:
            messages.error(request, "Personnel record not found. Please contact HR.")
            return redirect("login")

        # Get current date and month info - use local time
        today = timezone.localtime(timezone.now()).date()
        current_month_start = today.replace(day=1)

        # Get attendance data for current month
        current_month_attendance = Attendance.objects.filter(
            personnel=personnel, date__gte=current_month_start, date__lte=today
        )

        # Calculate attendance statistics
        total_present = current_month_attendance.filter(status="present").count()
        total_late = current_month_attendance.filter(status="late").count()
        total_absent = current_month_attendance.filter(status="absent").count()
        total_overtime_hours = (
            current_month_attendance.aggregate(total_ot=models.Sum("overtime_hours"))[
                "total_ot"
            ]
            or 0
        )

        # Check if employee is currently clocked in (has time_in but no time_out today)
        today_attendance = current_month_attendance.filter(date=today).first()
        is_clocked_in = False
        if today_attendance:
            # Check if any time_in exists without corresponding time_out
            if (
                (today_attendance.time_in_1 and not today_attendance.time_out_1)
                or (today_attendance.time_in_2 and not today_attendance.time_out_2)
                or (today_attendance.time_in_3 and not today_attendance.time_out_3)
            ):
                is_clocked_in = True

        # Get recent payroll information
        recent_payroll = (
            Payroll.objects.filter(employee=personnel).order_by("-created_at").first()
        )

        # Get employee status to determine leave eligibility
        employee_status = None
        try:
            employment_details = EmploymentDetails.objects.get(personnel=personnel)
            employee_status = employment_details.status
        except EmploymentDetails.DoesNotExist:
            employee_status = None

        # Get leave balance - Only Regular employees have leave benefits
        # Probationary and Contractual employees do not have leave credits
        leave_balance = None
        if employee_status == "Regular":
            current_year = today.year
            used_vacation = LeaveRequest.objects.filter(
                employee=personnel,
                leave_type="Vacation",
                status="Approved",
                start_date__year=current_year,
            ).count()
            used_sick = LeaveRequest.objects.filter(
                employee=personnel,
                leave_type="Sick",
                status="Approved",
                start_date__year=current_year,
            ).count()

            leave_balance = {
                "vacation": max(0, 5 - used_vacation),
                "sick": max(0, 5 - used_sick),
            }

        # Get upcoming important dates (next cutoff and payday) - now dynamic
        upcoming_events = []

        # Get the next cutoff and payday using the same logic as the API
        current_date = today
        months_checked = 0
        next_cutoff = None
        next_payday = None

        while months_checked < 6 and (not next_cutoff or not next_payday):
            year = current_date.year
            month = current_date.month

            # Get payroll events for this month
            events_map = _get_payroll_events(year, month)

            # Add custom events from database
            custom_events = Event.objects.filter(
                date__year=year, date__month=month, event_type__in=["payday", "cutoff"]
            )

            for event in custom_events:
                events_map[event.date] = event

            # Remove events that have been marked as removed
            removed_events = Event.objects.filter(
                date__year=year,
                date__month=month,
                event_type__in=["removed_payday", "removed_cutoff"],
            )

            removed_map = {}
            for removed in removed_events:
                removed_type = removed.event_type.replace("removed_", "")
                removed_map[removed.date] = removed_type

            # Remove default events that have been marked as removed
            for removed_date, removed_type in removed_map.items():
                if (
                    removed_date in events_map
                    and events_map[removed_date].event_type == removed_type
                ):
                    del events_map[removed_date]

            # Filter events that are in the future and get the first of each type
            for event_date, event in sorted(events_map.items()):
                if event_date >= today:
                    if event.event_type == "cutoff" and not next_cutoff:
                        next_cutoff = event
                    elif event.event_type == "payday" and not next_payday:
                        next_payday = event

            # Move to next month
            if month == 12:
                current_date = current_date.replace(year=year + 1, month=1, day=1)
            else:
                current_date = current_date.replace(month=month + 1, day=1)
            months_checked += 1

        # Add found events to upcoming_events list
        if next_cutoff:
            upcoming_events.append(next_cutoff)
        if next_payday:
            upcoming_events.append(next_payday)

        # Get recent notifications (leave requests status, etc.)
        recent_leave_requests = LeaveRequest.objects.filter(
            employee=personnel
        ).order_by("-date_requested")[:3]

        # Create notification-like data
        notifications = []
        for leave_req in recent_leave_requests:
            if leave_req.status == "Approved":
                notifications.append(
                    {
                        "message": f"Your {leave_req.leave_type.lower()} leave request has been approved.",
                        "type": "success",
                        "time_ago": "2 hours ago",  # Simplified
                    }
                )
            elif leave_req.status == "Pending":
                notifications.append(
                    {
                        "message": f"Your {leave_req.leave_type.lower()} leave request is pending approval.",
                        "type": "info",
                        "time_ago": "1 day ago",  # Simplified
                    }
                )

        # Add some sample notifications
        if not notifications:
            notifications = [
                {
                    "message": "Payroll is ready for viewing.",
                    "type": "info",
                    "time_ago": "1 day ago",
                },
                {
                    "message": "Team meeting at 2 PM today.",
                    "type": "warning",
                    "time_ago": "3 hours ago",
                },
            ]

        # Get employee's shift and department information
        # Priority: Individual shift assignment > Department shift
        shift_info = None
        department_name = "Not Assigned"
        if not employee_status:  # If not already fetched above
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                employee_status = employment_details.status
                if employment_details.department:
                    department_name = employment_details.department.name
                # Check individual shift assignment first (higher priority)
                if employment_details.shift:
                    shift_info = employment_details.shift
                # Fall back to department shift if no individual assignment
                elif (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    shift_info = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass
        else:
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                if employment_details.department:
                    department_name = employment_details.department.name
                # Check individual shift assignment first (higher priority)
                if employment_details.shift:
                    shift_info = employment_details.shift
                # Fall back to department shift if no individual assignment
                elif (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    shift_info = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass

        # Get recent biometric/attendance logs (last 5 days with attendance)
        # Note: Using time_in_1 since the model has time_in_1, time_in_2, time_in_3
        recent_biometric_logs = (
            Attendance.objects.filter(personnel=personnel)
            .exclude(time_in_1__isnull=True)
            .order_by("-date")[:5]
        )

        context = {
            "user": user,
            "personnel": personnel,
            "employee_status": employee_status,
            "today": today,
            "is_clocked_in": is_clocked_in,
            "shift_info": shift_info,
            "department_name": department_name,
            "attendance_stats": {
                "present_days": total_present,
                "late_arrivals": total_late,
                "absent_days": total_absent,
                "overtime_hours": total_overtime_hours,
            },
            "recent_payroll": recent_payroll,
            "leave_balance": leave_balance,
            "upcoming_events": upcoming_events,
            "notifications": notifications,
            "current_month_name": today.strftime("%B"),
            "recent_biometric_logs": recent_biometric_logs,
        }

        return render(request, "ui/employee_dashboard.html", context)

    return redirect("login")


# ============================================================================
# EMPLOYEE FINGERPRINT FUNCTIONS
# ============================================================================

# Import the simple WebSocket client
try:
    from .fingerprint_websocket_simple import (
        capture_fingerprint_simple,
        check_websocket_server_simple,
    )

    WEBSOCKET_AVAILABLE = True
except Exception as e:
    WEBSOCKET_AVAILABLE = False
    import logging

    logging.error(f"Failed to import WebSocket client: {e}")


@login_required
@require_POST
@csrf_exempt
def employee_fingerprint_capture(request):
    """
    AJAX endpoint for employee to capture their own fingerprint
    Returns JSON with captured fingerprint data
    """
    try:
        user = request.user

        # Get employee's personnel record
        try:
            personnel = Personnel.objects.get(system_account=user)
        except Personnel.DoesNotExist:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Personnel record not found. Please contact HR.",
                },
                status=404,
            )

        # Check if WebSocket client is available
        if not WEBSOCKET_AVAILABLE:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Fingerprint system not properly configured. Please contact IT support.",
                }
            )

        # Check if WebSocket server is running
        try:
            if not check_websocket_server_simple():
                return JsonResponse(
                    {
                        "success": False,
                        "error": "Fingerprint reader not available. Please ensure SimpleFingerprintCapture.exe is running.",
                    }
                )
        except Exception as e:
            return JsonResponse(
                {
                    "success": False,
                    "error": f"Cannot connect to fingerprint reader: {str(e)}",
                }
            )

        # Capture fingerprint via WebSocket
        try:
            success, image_b64, template_b64, quality, message = (
                capture_fingerprint_simple()
            )
        except Exception as e:
            logger.error(f"Fingerprint capture exception: {e}", exc_info=True)
            return JsonResponse(
                {
                    "success": False,
                    "error": f"Fingerprint capture failed: {str(e)}",
                }
            )

        if not success:
            return JsonResponse(
                {"success": False, "error": message or "Failed to capture fingerprint"}
            )

        # Quality check
        if quality < 50:
            return JsonResponse(
                {
                    "success": False,
                    "error": f"Fingerprint quality too low ({quality}%). Please clean your finger and sensor, then try again.",
                    "quality": quality,
                }
            )

        return JsonResponse(
            {
                "success": True,
                "image": image_b64,
                "template": template_b64,
                "quality": quality,
                "message": "Fingerprint captured successfully",
            }
        )

    except Exception as e:
        return JsonResponse(
            {"success": False, "error": f"System error: {str(e)}"}, status=500
        )


@login_required
@require_POST
@csrf_exempt
def employee_fingerprint_register(request):
    """
    Save employee's fingerprint after 3 successful captures
    Expects: scan1, scan2, scan3 (all templates in Base64)
    """
    try:
        user = request.user

        # Get employee's personnel record
        try:
            personnel = Personnel.objects.get(system_account=user)
        except Personnel.DoesNotExist:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Personnel record not found. Please contact HR.",
                },
                status=404,
            )

        # Get the 3 scan templates
        scan1 = request.POST.get("scan1")
        scan2 = request.POST.get("scan2")
        scan3 = request.POST.get("scan3")
        final_image = request.POST.get("final_image")  # Image from last scan

        if not all([scan1, scan2, scan3]):
            return JsonResponse(
                {"success": False, "error": "All 3 fingerprint scans are required"},
                status=400,
            )

        # For simplicity, we'll use the first template
        # In production, you might want to create a composite template
        template_b64 = scan1

        with transaction.atomic():
            # Decode and save template
            template_binary = base64.b64decode(template_b64)
            personnel.fingerprint_template = template_binary

            # Save image if provided
            if final_image:
                try:
                    image_binary = base64.b64decode(final_image)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"fingerprint_{personnel.employee_id}_{timestamp}.png"
                    personnel.fingerprint_image.save(
                        filename, ContentFile(image_binary), save=False
                    )
                except Exception as e:
                    # Image save failed but continue
                    pass

            # Update metadata
            personnel.fingerprint_registered_at = timezone.now()
            personnel.fingerprint_registered_by = user
            personnel.save()

        return JsonResponse(
            {
                "success": True,
                "message": f"Fingerprint registered successfully! You can now use it for attendance.",
                "registered_at": personnel.fingerprint_registered_at.isoformat(),
            }
        )

    except Exception as e:
        return JsonResponse(
            {"success": False, "error": f"Failed to save fingerprint: {str(e)}"},
            status=500,
        )


@csrf_exempt
def employee_fingerprint_test(request):
    """Simple test endpoint to verify Django is working"""
    return JsonResponse(
        {
            "success": True,
            "message": "Django is responding!",
            "method": request.method,
            "user": str(request.user),
            "authenticated": request.user.is_authenticated,
        }
    )


@csrf_exempt
def employee_fingerprint_attendance(request):
    """
    Log employee attendance using fingerprint verification
    Now accepts template from JavaScript WebSocket capture
    """
    # Early return if not POST
    if request.method != "POST":
        return JsonResponse(
            {"success": False, "error": "Method not allowed"}, status=405
        )

    # Early return if not authenticated
    if not request.user.is_authenticated:
        return JsonResponse(
            {"success": False, "error": "Authentication required"}, status=401
        )

    try:
        user = request.user
        logger.info(f"Fingerprint attendance request from: {user.username}")

        # Get employee's personnel record
        try:
            personnel = Personnel.objects.get(system_account=user)
        except Personnel.DoesNotExist:
            logger.error(f"Personnel record not found for user: {user.username}")
            return JsonResponse(
                {"success": False, "error": "Personnel record not found."}, status=200
            )

        # Check if employee has registered fingerprint
        if not personnel.fingerprint_template:
            logger.warning(f"No fingerprint registered for: {personnel.name}")
            return JsonResponse(
                {
                    "success": False,
                    "error": "No fingerprint registered. Please register your fingerprint first.",
                    "needs_registration": True,
                },
                status=200,
            )

        # Get template from request body (sent from JavaScript)
        try:
            if request.body:
                body_data = request.body.decode("utf-8")
                logger.info(f"Request body length: {len(body_data)}")
                body = json.loads(body_data)
                captured_template = body.get("template", "")
                quality = body.get("quality", 0)
            else:
                captured_template = ""
                quality = 0
        except Exception as e:
            logger.error(f"Failed to parse request body: {e}")
            return JsonResponse(
                {"success": False, "error": "Invalid request data"}, status=200
            )

        if not captured_template:
            logger.error("No template in request")
            return JsonResponse(
                {"success": False, "error": "No fingerprint data received"}, status=200
            )

        # For now, we accept any fingerprint from registered users
        # TODO: Implement proper template matching
        logger.info(
            f"Fingerprint attendance for {personnel.name} (Quality: {quality}%)"
        )

        # Get current time and date in local timezone (Asia/Manila)
        now_local = timezone.localtime(timezone.now())
        today = now_local.date()
        current_time = now_local

        # Get or create attendance record for today
        try:
            attendance, created = Attendance.objects.get_or_create(
                personnel=personnel,
                date=today,
                defaults={"time_in_1": current_time.time()},
            )

            action = None
            time_logged = None

            if created:
                # First scan of the day = TIME IN
                action = "TIME_IN"
                time_logged = current_time.strftime("%H:%M:%S")
                logger.info(f"TIME IN: {personnel.name} at {time_logged}")
            else:
                # Check if already has time out
                if attendance.time_out_1:
                    return JsonResponse(
                        {
                            "success": False,
                            "error": "You have already completed attendance for today.",
                        },
                        status=200,
                    )
                else:
                    # Second scan = TIME OUT
                    attendance.time_out_1 = current_time.time()
                    attendance.save()
                    action = "TIME_OUT"
                    time_logged = current_time.strftime("%H:%M:%S")
                    logger.info(f"TIME OUT: {personnel.name} at {time_logged}")

            return JsonResponse(
                {
                    "success": True,
                    "action": action,
                    "time": time_logged,
                    "date": today.strftime("%Y-%m-%d"),
                    "message": f"{'Time In' if action == 'TIME_IN' else 'Time Out'} recorded successfully at {time_logged}",
                },
                status=200,
            )
        except Exception as e:
            logger.error(f"Database error: {e}", exc_info=True)
            return JsonResponse(
                {"success": False, "error": f"Database error: {str(e)}"}, status=200
            )

    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        return JsonResponse(
            {"success": False, "error": f"System error: {str(e)}"}, status=200
        )


@login_required
def employee_check_fingerprint_status(request):
    """
    Check if employee has registered fingerprint
    """
    try:
        user = request.user
        personnel = Personnel.objects.get(system_account=user)

        has_fingerprint = bool(personnel.fingerprint_template)
        registered_at = (
            personnel.fingerprint_registered_at.isoformat()
            if personnel.fingerprint_registered_at
            else None
        )

        return JsonResponse(
            {
                "success": True,
                "has_fingerprint": has_fingerprint,
                "registered_at": registered_at,
            }
        )
    except Personnel.DoesNotExist:
        return JsonResponse(
            {"success": False, "error": "Personnel record not found"}, status=404
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
@require_POST
def employee_time_in_out(request):
    """Handle employee time in/out functionality with QCBMC business rules"""
    if request.user.role != "employee":
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)

    try:
        personnel = Personnel.objects.get(system_account=request.user)
    except Personnel.DoesNotExist:
        return JsonResponse(
            {"success": False, "error": "Personnel record not found"}, status=404
        )

    # Get current time in local timezone (Asia/Manila)
    now_local = timezone.localtime(timezone.now())
    today = now_local.date()
    current_time = now_local.time()

    # Get employee's shift information
    shift = None
    department_name = "Unknown"
    try:
        employment_details = EmploymentDetails.objects.get(personnel=personnel)
        if employment_details.department:
            department_name = employment_details.department.name
            if employment_details.department.shift:
                shift = employment_details.department.shift
    except EmploymentDetails.DoesNotExist:
        pass

    # Get or create today's attendance record
    attendance, created = Attendance.objects.get_or_create(
        personnel=personnel, date=today, defaults={"status": "present", "shift": shift}
    )

    # Determine if this is time in or time out
    is_time_in = True
    time_slot = 1

    # Check existing time entries to determine next action
    if attendance.time_in_1 and not attendance.time_out_1:
        # Time out for slot 1
        attendance.time_out_1 = current_time
        is_time_in = False
        time_slot = 1
    elif attendance.time_in_1 and attendance.time_out_1 and not attendance.time_in_2:
        # Time in for slot 2
        attendance.time_in_2 = current_time
        is_time_in = True
        time_slot = 2
    elif attendance.time_in_2 and not attendance.time_out_2:
        # Time out for slot 2
        attendance.time_out_2 = current_time
        is_time_in = False
        time_slot = 2
    elif attendance.time_in_2 and attendance.time_out_2 and not attendance.time_in_3:
        # Time in for slot 3
        attendance.time_in_3 = current_time
        is_time_in = True
        time_slot = 3
    elif attendance.time_in_3 and not attendance.time_out_3:
        # Time out for slot 3
        attendance.time_out_3 = current_time
        is_time_in = False
        time_slot = 3
    elif not attendance.time_in_1:
        # First time in of the day
        attendance.time_in_1 = current_time
        is_time_in = True
        time_slot = 1
    else:
        return JsonResponse(
            {"success": False, "error": "Maximum time entries reached for today"},
            status=400,
        )

    attendance.save()

    # Check if currently clocked in (has time_in without time_out)
    is_clocked_in = False
    if (
        (attendance.time_in_1 and not attendance.time_out_1)
        or (attendance.time_in_2 and not attendance.time_out_2)
        or (attendance.time_in_3 and not attendance.time_out_3)
    ):
        is_clocked_in = True

    # Calculate status and provide detailed feedback
    attendance.save()  # This will trigger status calculation

    # Determine status message
    status_message = ""
    if is_time_in:
        if shift:
            if shift.is_within_grace_period(current_time):
                status_message = (
                    f"✅ On time! (Grace period: {shift.grace_period_minutes} min)"
                )
            else:
                status_message = (
                    f"⚠️ Late arrival (Expected: {shift.start_time.strftime('%H:%M')})"
                )
        else:
            status_message = "✅ Time recorded"
    else:
        # Calculate worked hours for time out
        if attendance.worked_hours:
            if attendance.overtime_hours > 0:
                status_message = f"🕐 Worked {attendance.worked_hours}h (OT: {attendance.overtime_hours}h)"
            else:
                status_message = f"🕐 Worked {attendance.worked_hours}h"
        else:
            status_message = "✅ Time out recorded"

    return JsonResponse(
        {
            "success": True,
            "action": "time_in" if is_time_in else "time_out",
            "time": current_time.strftime("%H:%M:%S"),
            "slot": time_slot,
            "is_clocked_in": is_clocked_in,
            "status": attendance.status,
            "worked_hours": float(attendance.worked_hours)
            if attendance.worked_hours
            else 0,
            "overtime_hours": float(attendance.overtime_hours)
            if attendance.overtime_hours
            else 0,
            "shift_name": shift.name if shift else "No Shift Assigned",
            "shift_time": f"{shift.start_time.strftime('%H:%M')} - {shift.end_time.strftime('%H:%M')}"
            if shift
            else "",
            "department": department_name,
            "message": f"{'Time In' if is_time_in else 'Time Out'} at {current_time.strftime('%H:%M')}",
            "status_message": status_message,
        }
    )


@login_required
@require_POST
def employee_leave_request(request):
    """Handle employee leave request submission"""
    if request.user.role != "employee":
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)

    try:
        personnel = Personnel.objects.get(system_account=request.user)
    except Personnel.DoesNotExist:
        return JsonResponse(
            {"success": False, "error": "Personnel record not found"}, status=404
        )

    try:
        data = json.loads(request.body)
        leave_type = data.get("leave_type")
        start_date = data.get("start_date")
        end_date = data.get("end_date")
        reason = data.get("reason", "")

        # Validate required fields
        if not all([leave_type, start_date, end_date]):
            return JsonResponse(
                {"success": False, "error": "All fields are required"}, status=400
            )

        # Validate leave type
        valid_leave_types = [choice[0] for choice in LeaveRequest.LEAVE_TYPE_CHOICES]
        if leave_type not in valid_leave_types:
            return JsonResponse(
                {"success": False, "error": "Invalid leave type"}, status=400
            )

        # Parse dates
        try:
            start_date_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
            end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError:
            return JsonResponse(
                {"success": False, "error": "Invalid date format"}, status=400
            )

        # Validate date range
        if start_date_obj > end_date_obj:
            return JsonResponse(
                {"success": False, "error": "Start date cannot be after end date"},
                status=400,
            )

        # Special validation for sick leave - must be filed on the same day
        today = timezone.now().date()
        if leave_type == "Sick":
            if start_date_obj < today:
                return JsonResponse(
                    {
                        "success": False,
                        "error": "Sick leave must be filed on the same day of absence. Backdating is not allowed.",
                    },
                    status=400,
                )
            # Sick leave can only be for today or future dates
            # This prevents abuse while allowing employees to file for planned medical procedures
        else:
            # For other leave types, prevent backdating
            if start_date_obj < today:
                return JsonResponse(
                    {"success": False, "error": "Cannot request leave for past dates"},
                    status=400,
                )

        # Create leave request
        leave_request = LeaveRequest.objects.create(
            employee=personnel,
            leave_type=leave_type,
            start_date=start_date_obj,
            end_date=end_date_obj,
            reason=reason,
            status="Pending",
        )

        # Notify HR/Admin of new leave request
        try:
            reports_url = (
                reverse("reports") + f"?section=leave&leave_id={leave_request.id}"
            )
            actor_user = request.user if isinstance(request.user, CustomUser) else None
            _create_notification_for_hr(
                verb="Filed a leave request",
                description=f"{personnel.name} requested {leave_type} leave from {start_date_obj} to {end_date_obj}",
                url=reports_url,
                target_model="LeaveRequest",
                target_id=leave_request.id,
                actor=actor_user,
                metadata={
                    "employee": personnel.name,
                    "leave_type": leave_type,
                    "start_date": str(start_date_obj),
                    "end_date": str(end_date_obj),
                },
            )
        except Exception as e:
            logging.error(
                f"Failed to notify HR for leave request {leave_request.id}: {e}"
            )

        return JsonResponse(
            {
                "success": True,
                "message": f"{leave_type} leave request submitted successfully",
                "leave_id": leave_request.id,
                "status": "Pending",
            }
        )

    except json.JSONDecodeError:
        return JsonResponse(
            {"success": False, "error": "Invalid JSON data"}, status=400
        )
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
def employee_payslip(request):
    """Display employee payslip information"""
    if request.user.role != "employee":
        return JsonResponse({"success": False, "error": "Access denied"}, status=403)

    try:
        personnel = Personnel.objects.get(system_account=request.user)
    except Personnel.DoesNotExist:
        messages.error(request, "Personnel record not found.")
        return redirect("dashboard")

    # Get recent payrolls
    payrolls = Payroll.objects.filter(employee=personnel).order_by("-created_at")[:6]

    # Get the most recent payroll for detailed view
    current_payroll = payrolls.first() if payrolls else None

    context = {
        "user": request.user,
        "personnel": personnel,
        "payrolls": payrolls,
        "current_payroll": current_payroll,
    }

    return render(request, "ui/employee_payslip.html", context)


@login_required
def ajax_calendar(request):
    try:
        month_str = request.GET.get("month")
        today = timezone.localtime(timezone.now()).date()
        year, month = today.year, today.month

        if month_str:
            try:
                year, month = map(int, month_str.split("-"))
            except (ValueError, TypeError):
                year, month = today.year, today.month

        # Robust validation
        if not (1 <= month <= 12):
            month = today.month
        if not (1900 <= year <= 2100):
            year = today.year

        # Get base payroll events
        events_map = _get_payroll_events(year, month)

        # Add Philippine Holidays (can be overridden by custom events)
        try:
            import holidays

            for holiday_date, holiday_name in holidays.PH(years=year).items():
                if holiday_date.year == year and holiday_date.month == month:
                    events_map.setdefault(
                        holiday_date,
                        Event(
                            title=holiday_name, event_type="holiday", date=holiday_date
                        ),
                    )
        except ImportError:
            # If holidays package is not available, skip adding holidays
            pass

        # Get all user-defined events from DB
        user_events = Event.objects.filter(date__year=year, date__month=month)

        # Handle removed events - filter out default events that have been removed
        removed_events = {}
        for event in user_events:
            if event.event_type.startswith("removed_"):
                original_type = event.event_type.replace("removed_", "")
                removed_events[event.date] = original_type
                # Don't add the removal event itself to the calendar
                continue
            else:
                # Add regular user events (will override defaults and holidays)
                events_map[event.date] = event

        # Remove default events that have been marked as removed
        for removed_date, removed_type in removed_events.items():
            if (
                removed_date in events_map
                and events_map[removed_date].event_type == removed_type
            ):
                del events_map[removed_date]

        all_events_list = list(events_map.values())

        # Pass event objects to the calendar
        cal = EventCalendar(events=all_events_list, year=year, month=month).formatmonth(
            withyear=True
        )

        return JsonResponse(
            {"calendar": cal, "current_year": year, "current_month_number": month}
        )
    except Exception as e:
        logging.error(f"Error in ajax_calendar view: {e}")
        return JsonResponse(
            {"error": "Failed to load calendar due to a server error."}, status=500
        )


def attendance(request):
    # Get date filter from request
    selected_date = request.GET.get("date")
    if selected_date:
        try:
            selected_date = datetime.strptime(selected_date, "%Y-%m-%d").date()
        except ValueError:
            selected_date = timezone.now().date()
    else:
        selected_date = timezone.now().date()

    # Get all personnel for the dropdown
    all_personnel = Personnel.objects.filter(is_archived=False).order_by("name")

    # Get attendance records for the selected date
    attendance_records = (
        Attendance.objects.filter(date=selected_date)
        .select_related("personnel", "shift")
        .order_by("personnel__name")
    )

    # Update attendance records that don't have shifts assigned
    for record in attendance_records:
        if not record.shift:
            try:
                employment_details = EmploymentDetails.objects.get(
                    personnel=record.personnel
                )
                if (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    record.shift = employment_details.department.shift
                    record.save()
            except EmploymentDetails.DoesNotExist:
                pass

    # Calculate statistics for the selected date
    # Late employees should be counted as both present (attended) and late (tardy)
    total_present = attendance_records.filter(status__in=["present", "late"]).count()
    total_absent = attendance_records.filter(status="absent").count()
    total_late = attendance_records.filter(status="late").count()

    # Create attendance records for employees who don't have records for this date
    existing_personnel_ids = set(
        attendance_records.values_list("personnel_id", flat=True)
    )
    missing_personnel = all_personnel.exclude(id__in=existing_personnel_ids)

    # Convert QuerySet to list and add missing personnel as absent (only for past dates or today)
    attendance_list = list(attendance_records)

    if selected_date <= timezone.now().date():
        for personnel in missing_personnel:
            # Get default shift from employee profile
            default_shift = None
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                if (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    default_shift = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass

            # Only create if it's a working day (you can add more logic here)
            attendance_list.append(
                Attendance(
                    personnel=personnel,
                    date=selected_date,
                    status="absent",
                    shift=default_shift,
                )
            )

        # Recalculate totals after adding missing personnel
        total_absent = len(missing_personnel) + len(
            [a for a in attendance_records if a.status == "absent"]
        )
        # Recalculate present total to include late employees
        total_present = len(
            [a for a in attendance_list if a.status in ["present", "late"]]
        )

    context = {
        "user": request.user,
        "attendance_records": attendance_list,
        "total_present": total_present,
        "total_absent": total_absent,
        "total_late": total_late,
        "selected_date": selected_date,
        "all_personnel": all_personnel,
    }
    return render(request, "ui/attendance.html", context)


def attendance_edit(request, attendance_id):
    attendance = get_object_or_404(Attendance, id=attendance_id)

    if request.method == "POST":
        try:
            data = json.loads(request.body)

            # Helper function to parse time
            def parse_time(time_str):
                if not time_str:
                    return None
                try:
                    # Handle HH:MM format
                    return datetime.strptime(time_str, "%H:%M").time()
                except ValueError:
                    try:
                        # Handle HH:MM:SS format
                        return datetime.strptime(time_str, "%H:%M:%S").time()
                    except ValueError:
                        return None

            # Update time fields
            attendance.time_in_1 = parse_time(data.get("time_in_1"))
            attendance.time_out_1 = parse_time(data.get("time_out_1"))
            # Clear the additional time fields to avoid confusion
            attendance.time_in_2 = None
            attendance.time_out_2 = None
            attendance.time_in_3 = None
            attendance.time_out_3 = None

            # Update status
            if "status" in data:
                attendance.status = data["status"]

            # Update shift
            if "shift_id" in data and data["shift_id"]:
                try:
                    attendance.shift = Shift.objects.get(id=data["shift_id"])
                except Shift.DoesNotExist:
                    return JsonResponse({"error": "Shift not found"}, status=400)
            else:
                attendance.shift = None

            # Save the record (this will trigger auto-calculation)
            attendance.save()

            return JsonResponse(
                {
                    "success": True,
                    "message": "Attendance record updated successfully",
                    "attendance": {
                        "id": attendance.id,
                        "date": attendance.date.strftime("%Y-%m-%d"),
                        "worked_hours": float(attendance.worked_hours)
                        if attendance.worked_hours
                        else 0,
                        "overtime_hours": float(attendance.overtime_hours)
                        if attendance.overtime_hours
                        else 0,
                        "status": attendance.status,
                    },
                }
            )

        except Exception as e:
            return JsonResponse(
                {"error": f"Error updating attendance: {str(e)}"}, status=400
            )

    else:
        # GET request - return attendance data for editing
        shifts = Shift.objects.all().order_by("name")

        return JsonResponse(
            {
                "attendance": {
                    "id": attendance.id,
                    "employee_name": attendance.personnel.name,
                    "date": attendance.date.strftime("%Y-%m-%d"),
                    "time_in_1": attendance.time_in_1.strftime("%H:%M")
                    if attendance.time_in_1
                    else "",
                    "time_out_1": attendance.time_out_1.strftime("%H:%M")
                    if attendance.time_out_1
                    else "",
                    "time_in_2": attendance.time_in_2.strftime("%H:%M")
                    if attendance.time_in_2
                    else "",
                    "time_out_2": attendance.time_out_2.strftime("%H:%M")
                    if attendance.time_out_2
                    else "",
                    "time_in_3": attendance.time_in_3.strftime("%H:%M")
                    if attendance.time_in_3
                    else "",
                    "time_out_3": attendance.time_out_3.strftime("%H:%M")
                    if attendance.time_out_3
                    else "",
                    "status": attendance.status,
                    "shift_id": attendance.shift.id if attendance.shift else None,
                },
                "shifts": [{"id": shift.id, "name": shift.name} for shift in shifts],
            }
        )


def get_shifts(request):
    """Get all shifts for dropdown population"""
    shifts = Shift.objects.all().order_by("name")
    return JsonResponse(
        {"shifts": [{"id": shift.id, "name": shift.name} for shift in shifts]}
    )


@login_required
def print_timesheet(request):
    """Generate printable timesheet for a specific employee"""
    try:
        employee_id = request.GET.get("employee_id")
        start_date_str = request.GET.get("start_date")
        end_date_str = request.GET.get("end_date")

        if not all([employee_id, start_date_str, end_date_str]):
            return HttpResponse("Missing required parameters", status=400)

        # Parse dates
        start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()

        # Get employee
        employee = get_object_or_404(Personnel, id=employee_id, is_archived=False)

        # Get employment details
        try:
            employment_details = EmploymentDetails.objects.get(personnel=employee)
        except EmploymentDetails.DoesNotExist:
            employment_details = None

        # Get attendance records for the period
        attendance_records = (
            Attendance.objects.filter(
                personnel=employee, date__range=[start_date, end_date]
            )
            .select_related("shift")
            .order_by("date")
        )

        # Calculate statistics
        total_days = (end_date - start_date).days + 1
        total_present = attendance_records.filter(
            status__in=["present", "late"]
        ).count()
        total_absent = attendance_records.filter(status="absent").count()
        total_late = attendance_records.filter(status="late").count()
        total_on_leave = attendance_records.filter(status="on_leave").count()

        # Calculate total worked hours
        total_worked_hours = sum(
            float(record.worked_hours) if record.worked_hours else 0
            for record in attendance_records
        )

        # Calculate total overtime hours
        total_overtime_hours = sum(
            float(record.overtime_hours) if record.overtime_hours else 0
            for record in attendance_records
        )

        context = {
            "employee": employee,
            "employment_details": employment_details,
            "start_date": start_date,
            "end_date": end_date,
            "attendance_records": attendance_records,
            "total_days": total_days,
            "total_present": total_present,
            "total_absent": total_absent,
            "total_late": total_late,
            "total_on_leave": total_on_leave,
            "total_worked_hours": total_worked_hours,
            "total_overtime_hours": total_overtime_hours,
            "generated_by": request.user,
            "generated_at": timezone.now(),
        }

        return render(request, "ui/print_timesheet.html", context)

    except Exception as e:
        import logging

        logging.error(f"Error generating timesheet: {e}")
        return HttpResponse(f"Error generating timesheet: {str(e)}", status=500)


@require_POST
def attendance_create(request):
    """Create a new attendance record"""
    try:
        data = json.loads(request.body)
        personnel_id = data.get("personnel_id")
        date_str = data.get("date")
        status = data.get("status", "present")
        shift_id = data.get("shift_id")

        if not personnel_id or not date_str:
            return JsonResponse(
                {"error": "Personnel ID and date are required"}, status=400
            )

        # Get personnel
        try:
            personnel = Personnel.objects.get(id=personnel_id)
        except Personnel.DoesNotExist:
            return JsonResponse({"error": "Personnel not found"}, status=404)

        # Parse date
        try:
            date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return JsonResponse({"error": "Invalid date format"}, status=400)

        # Check if attendance record already exists
        if Attendance.objects.filter(personnel=personnel, date=date_obj).exists():
            return JsonResponse(
                {"error": "Attendance record already exists for this date"}, status=400
            )

        # Get shift
        shift = None
        if shift_id:
            try:
                shift = Shift.objects.get(id=shift_id)
            except Shift.DoesNotExist:
                pass

        # If no shift provided, get default shift from employee profile
        if not shift:
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                if (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    shift = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass

        # Helper function to parse time
        def parse_time(time_str):
            if not time_str:
                return None
            try:
                return datetime.strptime(time_str, "%H:%M").time()
            except ValueError:
                try:
                    return datetime.strptime(time_str, "%H:%M:%S").time()
                except ValueError:
                    return None

        # Create attendance record
        attendance = Attendance.objects.create(
            personnel=personnel,
            date=date_obj,
            status=status,
            shift=shift,
            time_in_1=parse_time(data.get("time_in_1")),
            time_out_1=parse_time(data.get("time_out_1")),
            # Set additional time fields to None to avoid confusion
            time_in_2=None,
            time_out_2=None,
            time_in_3=None,
            time_out_3=None,
        )

        return JsonResponse(
            {
                "success": True,
                "attendance_id": attendance.id,
                "message": "Attendance record created successfully",
            }
        )

    except Exception as e:
        return JsonResponse(
            {"error": f"Error creating attendance record: {str(e)}"}, status=500
        )


@require_POST
def batch_upload_attendance(request):
    import pandas as pd
    import re
    from datetime import datetime

    if "excel_file" not in request.FILES:
        return JsonResponse({"error": "No file was uploaded."}, status=400)

    excel_file = request.FILES["excel_file"]
    if not excel_file.name.endswith((".xls", ".xlsx")):
        return JsonResponse({"error": "File must be an Excel file"}, status=400)

    try:
        # Read Excel file without headers
        df = pd.read_excel(excel_file, header=None)
        if df.shape[1] < 7:
            return JsonResponse(
                {"error": "Invalid file format. Expected at least 7 columns (A-G)."},
                status=400,
            )

        preview_data = []
        current_personnel = None

        def parse_time_preview(value):
            if pd.isna(value) or value == "" or str(value).strip() == "":
                return ""
            try:
                if isinstance(value, datetime):
                    return value.strftime("%H:%M")
                elif isinstance(value, time):
                    return value.strftime("%H:%M")
                else:
                    time_str = str(value).strip()
                    if ":" in time_str:
                        return (
                            datetime.strptime(time_str, "%H:%M")
                            .time()
                            .strftime("%H:%M")
                        )
                    elif len(time_str) == 4 and time_str.isdigit():
                        # Handle format like "0700" -> "07:00"
                        return f"{time_str[:2]}:{time_str[2:]}"
                    elif len(time_str) == 3 and time_str.isdigit():
                        # Handle format like "700" -> "07:00"
                        return f"0{time_str[0]}:{time_str[1:]}"
                    else:
                        return time_str
            except:
                return str(value) if not pd.isna(value) else ""

        # Process each row
        for i in range(len(df)):
            row = df.iloc[i]
            cell_a = str(row[0]) if not pd.isna(row[0]) else ""

            # Skip header rows
            if i < 2 or not cell_a.strip():
                continue

            # Check if this is an employee row (contains name and ID in parentheses)
            employee_match = re.search(r"(.+)\s*\(([^)]+)\)", cell_a)
            if employee_match:
                employee_name = employee_match.group(1).strip()
                employee_id = employee_match.group(2).strip()

                # Try to find the personnel record
                try:
                    current_personnel = Personnel.objects.get(employee_id=employee_id)
                except Personnel.DoesNotExist:
                    # Try to find by name if ID doesn't match exactly
                    try:
                        current_personnel = Personnel.objects.get(
                            name__icontains=employee_name.split()[0]
                        )
                    except (Personnel.DoesNotExist, Personnel.MultipleObjectsReturned):
                        current_personnel = None
                continue

            # Skip if no personnel found
            if not current_personnel:
                continue

            # Try to parse the date
            try:
                if "/" in cell_a:
                    date_obj = datetime.strptime(cell_a, "%m/%d/%Y").date()
                    date_str = date_obj.strftime("%Y-%m-%d")
                else:
                    continue
            except ValueError:
                continue

            # Extract time entries
            time_entries = []
            for j in range(1, 7):  # Columns B through G
                if len(row) > j:
                    time_entries.append(parse_time_preview(row[j]))
                else:
                    time_entries.append("")

            # Only add if there's at least one time entry
            if any(time_entries):
                preview_data.append(
                    {
                        "employee_id": current_personnel.employee_id,
                        "name": current_personnel.name,
                        "date": date_str,
                        "time_in_1": time_entries[0],
                        "time_out_1": time_entries[1],
                        "time_in_2": time_entries[2],
                        "time_out_2": time_entries[3],
                        "time_in_3": time_entries[4],
                        "time_out_3": time_entries[5],
                    }
                )

        return JsonResponse({"preview_data": preview_data})

    except Exception as e:
        return JsonResponse({"error": f"An error occurred: {e}"}, status=500)


@require_POST
def save_uploaded_attendance(request):
    logger = logging.getLogger(__name__)
    logger.info("--- Attempting to save uploaded attendance data ---")
    try:
        data = json.loads(request.body)
        logger.info(f"Received data: {json.dumps(data, indent=2)}")
        attendance_data = data.get("attendance_data", [])

        if not attendance_data:
            return JsonResponse({"error": "No attendance data provided"}, status=400)

        created_count = 0
        updated_count = 0
        processed_personnel_ids = set()

        def parse_time_save(time_str):
            if not time_str or pd.isna(time_str):
                return None
            # List of possible time formats to try
            for fmt in ("%I:%M %p", "%H:%M", "%H:%M:%S"):
                try:
                    return datetime.strptime(str(time_str), fmt).time()
                except (ValueError, TypeError):
                    continue
            return None

        for record in attendance_data:
            employee_id = record.get("employee_id")
            date_str = record.get("date")

            if not employee_id or not date_str:
                continue

            try:
                personnel = Personnel.objects.get(employee_id=employee_id)
                date_obj = datetime.strptime(date_str, "%m/%d/%Y").date()
            except (Personnel.DoesNotExist, ValueError):
                continue

            time_in_1 = parse_time_save(record.get("time_in_1"))
            time_out_1 = parse_time_save(record.get("time_out_1"))
            time_in_2 = parse_time_save(record.get("time_in_2"))
            time_out_2 = parse_time_save(record.get("time_out_2"))
            time_in_3 = parse_time_save(record.get("time_in_3"))
            time_out_3 = parse_time_save(record.get("time_out_3"))

            status = (
                "Present"
                if any(
                    [
                        time_in_1,
                        time_out_1,
                        time_in_2,
                        time_out_2,
                        time_in_3,
                        time_out_3,
                    ]
                )
                else "Absent"
            )

            shift = None
            try:
                employment_details = EmploymentDetails.objects.get(personnel=personnel)
                if (
                    employment_details.department
                    and employment_details.department.shift
                ):
                    shift = employment_details.department.shift
            except EmploymentDetails.DoesNotExist:
                pass

            attendance_record, created = Attendance.objects.update_or_create(
                personnel=personnel,
                date=date_obj,
                defaults={
                    "shift": shift,
                    "time_in_1": time_in_1,
                    "time_out_1": time_out_1,
                    # Set additional time fields to None to avoid confusion
                    "time_in_2": None,
                    "time_out_2": None,
                    "time_in_3": None,
                    "time_out_3": None,
                    "status": status,
                },
            )

            if created:
                created_count += 1
            else:
                updated_count += 1
            processed_personnel_ids.add(personnel.id)

        if created_count > 0 or updated_count > 0:
            success_messages = []
            if created_count > 0:
                success_messages.append(
                    f"Successfully created {created_count} new records."
                )
            if updated_count > 0:
                success_messages.append(
                    f"Successfully updated {updated_count} existing records."
                )
            return JsonResponse({"success": " ".join(success_messages)})
        else:
            return JsonResponse(
                {
                    "warning": "No attendance records were processed. Please check employee IDs in your file."
                }
            )

    except Exception as e:
        logger.error(
            f"An error occurred in save_uploaded_attendance: {e}", exc_info=True
        )
        return JsonResponse({"error": f"An error occurred: {e}"}, status=500)


@login_required
def manage_employees(request):
    # Fetch active employees
    active_employees = (
        EmploymentDetails.objects.filter(personnel__is_archived=False)
        .select_related("personnel", "position", "department", "shift")
        .order_by("personnel__name")
    )

    # Fetch archived employees
    archived_employees = (
        EmploymentDetails.objects.filter(personnel__is_archived=True)
        .select_related("personnel", "position")
        .order_by("-personnel__date_added")
    )

    # Fetch data needed for the 'Add Employee' form modal
    departments = Department.objects.all().order_by("name")
    positions = Position.objects.all().order_by("position_name")
    shifts = Shift.objects.all().order_by("name")

    # Get reference table values
    basic_salary_rate = ReferenceTable.get_current_basic_salary_rate()
    minimum_wage = ReferenceTable.get_current_minimum_wage()

    context = {
        "employees": active_employees,
        "archived_employees": archived_employees,
        "departments": departments,
        "positions": positions,
        "shifts": shifts,
        "basic_salary_rate": basic_salary_rate,
        "minimum_wage": minimum_wage,
    }

    return render(request, "ui/manage_employees.html", context)


@csrf_exempt
def employee_delete(request, employee_id):
    try:
        personnel = Personnel.objects.get(id=employee_id)
    except Personnel.DoesNotExist:
        messages.error(request, "Employee not found.")
        return redirect("employee_list")

    if request.method == "POST":
        try:
            personnel.delete()
            messages.success(
                request, f"Employee {personnel.name} has been deleted successfully."
            )
        except Exception as e:
            messages.error(request, f"Error deleting employee: {e}")
        return redirect("employee_list")

    return render(request, "ui/confirm_delete.html", {"employee": personnel})


def remove_employees(request):
    if request.method == "POST":
        data = json.loads(request.body)
        ids = data.get("ids", [])
        Personnel.objects.filter(id__in=ids).delete()
        return JsonResponse({"success": True})
    return JsonResponse({"success": False})


from decimal import Decimal, InvalidOperation


def calculate_sss_contribution(gross_pay):
    """Calculate SSS contribution based on gross pay"""
    try:
        # Use the StatutoryContribution model to get the correct SSS rate
        contributions = (
            StatutoryContribution.objects.filter(
                name="SSS", is_active=True, min_salary__lte=gross_pay
            )
            .filter(
                models.Q(max_salary__gte=gross_pay) | models.Q(max_salary__isnull=True)
            )
            .first()
        )

        if contributions and contributions.fixed_amount:
            return contributions.fixed_amount
        elif contributions:
            return gross_pay * contributions.employee_rate
        else:
            # Fallback calculation
            return min(gross_pay * Decimal("0.045"), Decimal("900.00"))
    except Exception:
        # Fallback calculation
        return min(gross_pay * Decimal("0.045"), Decimal("900.00"))


def calculate_philhealth_contribution(gross_pay):
    """Calculate PhilHealth contribution based on gross pay"""
    try:
        # Use the StatutoryContribution model to get the correct PhilHealth rate
        contributions = (
            StatutoryContribution.objects.filter(
                name="PhilHealth", is_active=True, min_salary__lte=gross_pay
            )
            .filter(
                models.Q(max_salary__gte=gross_pay) | models.Q(max_salary__isnull=True)
            )
            .first()
        )

        if contributions and contributions.fixed_amount:
            return contributions.fixed_amount
        elif contributions:
            return gross_pay * contributions.employee_rate
        else:
            # Fallback calculation
            return min(gross_pay * Decimal("0.025"), Decimal("2500.00"))
    except Exception:
        # Fallback calculation
        return min(gross_pay * Decimal("0.025"), Decimal("2500.00"))


def calculate_pagibig_contribution(gross_pay):
    """Calculate Pag-IBIG contribution based on gross pay"""
    try:
        # Use the StatutoryContribution model to get the correct Pag-IBIG rate
        contributions = (
            StatutoryContribution.objects.filter(
                name="Pag-IBIG", is_active=True, min_salary__lte=gross_pay
            )
            .filter(
                models.Q(max_salary__gte=gross_pay) | models.Q(max_salary__isnull=True)
            )
            .first()
        )

        if contributions and contributions.fixed_amount:
            return contributions.fixed_amount
        elif contributions:
            return min(gross_pay * contributions.employee_rate, Decimal("100.00"))
        else:
            # Fallback calculation
            if gross_pay <= Decimal("1500"):
                return min(gross_pay * Decimal("0.01"), Decimal("100.00"))
            else:
                return min(gross_pay * Decimal("0.02"), Decimal("100.00"))
    except Exception:
        # Fallback calculation
        if gross_pay <= Decimal("1500"):
            return min(gross_pay * Decimal("0.01"), Decimal("100.00"))
        else:
            return min(gross_pay * Decimal("0.02"), Decimal("100.00"))


def _calculate_contribution(gross_pay, rate_str):
    """
    Calculates the contribution amount from a rate string.
    The rate can be a percentage (e.g., '4.5%') or a fixed amount (e.g., '100.00').
    """
    rate_str = str(rate_str).strip()
    if not rate_str:
        return Decimal(0)

    if rate_str.endswith("%"):
        try:
            rate = Decimal(rate_str[:-1]) / Decimal(100)
            return (gross_pay * rate).quantize(Decimal("0.01"))
        except InvalidOperation:
            return Decimal(0)
    else:
        try:
            return Decimal(rate_str).quantize(Decimal("0.01"))
        except InvalidOperation:
            return Decimal(0)


def calculate_statutory(gross_pay, contrib_obj):
    """
    Calculates the statutory deduction based on the employee's gross pay and the contribution object.
    Handles both percentage-based and fixed-amount contributions.
    """
    if (
        not contrib_obj
        or not hasattr(contrib_obj, "employee_share")
        or not contrib_obj.employee_share
    ):
        return Decimal("0.00")

    rate_str = contrib_obj.employee_share.strip()

    try:
        if "%" in rate_str:
            # Percentage-based calculation
            percentage = Decimal(rate_str.replace("%", "").strip()) / 100
            return (gross_pay * percentage).quantize(Decimal("0.01"))
        else:
            # Fixed amount calculation, cleans the string to extract the number
            cleaned_rate_str = "".join(
                filter(
                    lambda x: x.isdigit() or x == ".",
                    rate_str.replace(",", "").split()[0],
                )
            )
            if cleaned_rate_str:
                return Decimal(cleaned_rate_str).quantize(Decimal("0.01"))
            return Decimal("0.00")
    except (ValueError, TypeError, InvalidOperation):
        return Decimal("0.00")


@login_required
def payroll_computations(request):
    if request.method == "POST":
        # This handles the submission from the 'setup' form
        if "setup_payroll" in request.POST:
            department_id = request.POST.get("department")
            start_date_str = request.POST.get("start_date")
            end_date_str = request.POST.get("end_date")

            if not all([department_id, start_date_str, end_date_str]):
                messages.error(
                    request, "Please select a department and a full payroll period."
                )
                return redirect("payroll_computations")

            selected_department = get_object_or_404(Department, id=department_id)
            employees = Personnel.objects.filter(
                employmentdetails__department=selected_department, is_archived=False
            ).prefetch_related(
                "employmentdetails_set__position", "employmentdetails_set__department"
            )

            # Convert date strings to date objects for attendance calculation
            try:
                from datetime import datetime as dt

                start_date = dt.strptime(start_date_str, "%Y-%m-%d").date()
                end_date = dt.strptime(end_date_str, "%Y-%m-%d").date()
            except (ValueError, TypeError):
                messages.error(request, "Invalid date format. Please use YYYY-MM-DD.")
                return redirect("payroll_computations")

            # Calculate real-time payroll data for each employee based on actual attendance
            for emp in employees:
                # Get employment details first
                try:
                    emp_details = EmploymentDetails.objects.select_related(
                        "position", "department"
                    ).get(personnel=emp)
                    emp.employmentdetails = emp_details

                    # Use standardized daily wage policy for computation
                    try:
                        daily_wage = Decimal(
                            ReferenceTable.get_current_basic_salary_rate()
                        )
                    except Exception:
                        daily_wage = Decimal("695.00")

                    # Bound attendance by hire date
                    effective_start_date = start_date
                    if getattr(emp_details, "date_hired", None):
                        if emp_details.date_hired > end_date:
                            effective_start_date = None
                        else:
                            effective_start_date = max(
                                start_date, emp_details.date_hired
                            )

                    # Get actual attendance data for the effective payroll period
                    if effective_start_date is None:
                        attendance_records = Attendance.objects.none()
                    else:
                        attendance_records = Attendance.objects.filter(
                            personnel=emp, date__range=[effective_start_date, end_date]
                        )

                    # Calculate actual worked hours, overtime, and late hours from attendance
                    total_worked_hours = Decimal(0)
                    total_overtime_hours = Decimal(0)
                    total_late_hours = Decimal(0)
                    days_present = 0

                    for attendance in attendance_records:
                        if attendance.time_in_1:  # Employee was present
                            days_present += 1
                            # Calculate worked hours for this day
                            attendance.calculate_worked_hours()
                            if attendance.worked_hours:
                                total_worked_hours += Decimal(
                                    str(attendance.worked_hours)
                                )
                            if attendance.overtime_hours:
                                total_overtime_hours += Decimal(
                                    str(attendance.overtime_hours)
                                )

                            # Calculate late hours if employee was late
                            if (
                                attendance.status == "late"
                                and attendance.shift
                                and attendance.time_in_1
                            ):
                                from datetime import datetime, timedelta

                                # Get shift start time
                                shift_start = attendance.shift.start_time
                                actual_time_in = attendance.time_in_1

                                # Calculate late minutes
                                shift_start_minutes = (
                                    shift_start.hour * 60 + shift_start.minute
                                )
                                actual_time_in_minutes = (
                                    actual_time_in.hour * 60 + actual_time_in.minute
                                )

                                # Apply grace period
                                grace_period = (
                                    attendance.shift.grace_period_minutes
                                    if hasattr(attendance.shift, "grace_period_minutes")
                                    else 5
                                )
                                late_minutes = max(
                                    0,
                                    actual_time_in_minutes
                                    - shift_start_minutes
                                    - grace_period,
                                )

                                # Convert to hours
                                if late_minutes > 0:
                                    total_late_hours += Decimal(str(late_minutes / 60))

                    # Calculate pay based on actual attendance
                    if days_present == 0:
                        # No attendance = no pay
                        emp.basic_pay = Decimal(0)
                        emp.allowances = Decimal(0)
                        emp.overtime_pay = Decimal(0)
                        emp.gross_pay = Decimal(0)
                        emp.regular_hours = Decimal(0)
                        emp.net_pay = Decimal(0)
                        emp.total_deductions = Decimal(0)
                        emp.sss_contribution = Decimal(0)
                        emp.philhealth_contribution = Decimal(0)
                        emp.pagibig_contribution = Decimal(0)
                        emp.st_peter_benefit = Decimal(0)
                        emp.health_card = Decimal(0)
                        emp.late_deduction = Decimal(0)
                    else:
                        # Calculate hourly rate
                        hourly_rate = daily_wage / Decimal(8)

                        # Calculate pay components
                        # Basic salary is strictly based on full days present (not fractional hours)
                        days_worked = Decimal(days_present)
                        emp.basic_pay = daily_wage * days_worked
                        emp.allowances = Decimal(0)  # Default to 0 unless specified
                        emp.overtime_pay = (
                            total_overtime_hours * hourly_rate * Decimal("1.25")
                        )
                        emp.regular_hours = total_worked_hours - total_overtime_hours
                        emp.gross_pay = (
                            emp.basic_pay + emp.allowances + emp.overtime_pay
                        )
                        # Expose hourly rate for frontend-calculation consistency
                        emp.hourly_rate = hourly_rate

                        # Calculate deductions based on employee status
                        employee_status = (
                            emp_details.status.lower()
                            if emp_details.status
                            else "probationary"
                        )

                        # Statutory contributions for all employees
                        emp.sss_contribution = calculate_sss_contribution(emp.gross_pay)
                        emp.philhealth_contribution = calculate_philhealth_contribution(
                            emp.gross_pay
                        )
                        emp.pagibig_contribution = calculate_pagibig_contribution(
                            emp.gross_pay
                        )

                        # Additional benefits only for Regular employees
                        if employee_status == "regular":
                            emp.st_peter_benefit = Decimal("100")
                            emp.health_card = Decimal("50")
                        else:
                            emp.st_peter_benefit = Decimal(0)
                            emp.health_card = Decimal(0)

                        # Calculate late deduction based on actual late hours from attendance
                        emp.late_deduction = total_late_hours * hourly_rate

                        # Calculate total deductions and net pay
                        emp.total_deductions = (
                            emp.sss_contribution
                            + emp.philhealth_contribution
                            + emp.pagibig_contribution
                            + emp.st_peter_benefit
                            + emp.health_card
                            + emp.late_deduction
                        )
                        emp.net_pay = emp.gross_pay - emp.total_deductions

                    # Store attendance data for display
                    emp.total_ot_hours = total_overtime_hours
                    emp.total_late_hours = total_late_hours
                    emp.days_present = days_present
                    emp.total_worked_hours = total_worked_hours

                except EmploymentDetails.DoesNotExist:
                    emp.employmentdetails = None
                    # Set all values to zero for employees without employment details
                    emp.basic_pay = Decimal(0)
                    emp.allowances = Decimal(0)
                    emp.overtime_pay = Decimal(0)
                    emp.gross_pay = Decimal(0)
                    emp.regular_hours = Decimal(0)
                    emp.net_pay = Decimal(0)
                    emp.total_deductions = Decimal(0)
                    emp.sss_contribution = Decimal(0)
                    emp.philhealth_contribution = Decimal(0)
                    emp.pagibig_contribution = Decimal(0)
                    emp.st_peter_benefit = Decimal(0)
                    emp.health_card = Decimal(0)
                    emp.late_deduction = Decimal(0)
                    emp.total_ot_hours = Decimal(0)
                    emp.total_late_hours = Decimal(0)
                    emp.days_present = 0
                    emp.total_worked_hours = Decimal(0)

            context = {
                "step": "compute",
                "departments": Department.objects.all(),
                "selected_department": selected_department,
                "employees": employees,
                "start_date": start_date_str,
                "end_date": end_date_str,
                "department_payroll_frequency": selected_department.payroll_frequency,
            }
            return render(request, "ui/payroll_computations.html", context)

        # This handles the submission from the 'compute' form
        elif "compute_payroll" in request.POST:
            print("DEBUG: Compute payroll request received!")
            print(f"DEBUG: POST data keys: {list(request.POST.keys())}")

            try:
                employee_ids = request.POST.getlist("employee_id")
                start_date_str = request.POST.get("start_date")
                end_date_str = request.POST.get("end_date")

                print(f"DEBUG: Processing payroll for {len(employee_ids)} employees")
                print(f"DEBUG: Period: {start_date_str} to {end_date_str}")
                print(f"DEBUG: Employee IDs: {employee_ids}")

                if not employee_ids:
                    print("DEBUG: No employee IDs found!")
                    messages.error(
                        request, "No employees selected for payroll computation."
                    )
                    return redirect("payroll_computations")

                if not start_date_str or not end_date_str:
                    print("DEBUG: Missing dates!")
                    messages.error(request, "Start date and end date are required.")
                    return redirect("payroll_computations")

                # Convert date strings to date objects once
                try:
                    from datetime import datetime as dt

                    start_date = dt.strptime(start_date_str, "%Y-%m-%d").date()
                    end_date = dt.strptime(end_date_str, "%Y-%m-%d").date()
                    print(f"DEBUG: Parsed dates - Start: {start_date}, End: {end_date}")
                except (ValueError, TypeError) as e:
                    print(f"DEBUG: Date parsing error: {e}")
                    messages.error(
                        request, "Invalid date format. Please use YYYY-MM-DD."
                    )
                    return redirect("payroll_computations")

                selected_employees = Personnel.objects.filter(id__in=employee_ids)
                payroll_data = []

                print(
                    f"DEBUG: Found {selected_employees.count()} employees in database"
                )

                # Clear existing payroll records for this period to avoid duplicates
                Payroll.objects.filter(
                    employee__in=selected_employees,
                    period_start=start_date,
                    period_end=end_date,
                ).delete()

                for emp in selected_employees:
                    print(f"DEBUG: Processing employee {emp.name}")
                    try:
                        emp_details = EmploymentDetails.objects.select_related(
                            "position"
                        ).get(personnel=emp)
                        # Use standardized daily wage policy for computation
                        try:
                            daily_wage = Decimal(
                                ReferenceTable.get_current_basic_salary_rate()
                            )
                        except Exception:
                            daily_wage = Decimal("695.00")

                        # Bound attendance by hire date (new hires paid only from actual start date)
                        effective_start_date = start_date
                        if getattr(emp_details, "date_hired", None):
                            if emp_details.date_hired > end_date:
                                # Hired after the period – skip with zeros
                                effective_start_date = None
                            else:
                                effective_start_date = max(
                                    start_date, emp_details.date_hired
                                )

                        # Get actual attendance data for the effective payroll period
                        if effective_start_date is None:
                            attendance_records = Attendance.objects.none()
                        else:
                            attendance_records = Attendance.objects.filter(
                                personnel=emp,
                                date__range=[effective_start_date, end_date],
                            )

                        # Calculate actual worked hours, overtime, and late hours from attendance
                        total_worked_hours = Decimal(0)
                        total_overtime_hours = Decimal(0)
                        total_late_hours = Decimal(0)
                        days_present = 0
                        unpaid_leave_days = 0

                        for attendance in attendance_records:
                            if attendance.status == "on_leave":
                                # Check if this is paid or unpaid leave
                                if (
                                    attendance.worked_hours
                                    and attendance.worked_hours > 0
                                ):
                                    # Paid leave - count as worked hours
                                    total_worked_hours += Decimal(
                                        str(attendance.worked_hours)
                                    )
                                    days_present += 1
                                else:
                                    # Unpaid leave - count for deduction
                                    unpaid_leave_days += 1
                            elif attendance.time_in_1:  # Employee was present
                                days_present += 1
                                # Calculate worked hours for this day
                                attendance.calculate_worked_hours()  # This updates worked_hours and overtime_hours
                                if attendance.worked_hours:
                                    total_worked_hours += Decimal(
                                        str(attendance.worked_hours)
                                    )
                                if attendance.overtime_hours:
                                    total_overtime_hours += Decimal(
                                        str(attendance.overtime_hours)
                                    )

                                # Compute late hours (beyond grace period) when status indicates late
                                if (
                                    attendance.status == "late"
                                    and attendance.shift
                                    and attendance.time_in_1
                                ):
                                    from datetime import datetime, timedelta

                                    shift_start = attendance.shift.start_time
                                    actual_time_in = attendance.time_in_1

                                    shift_start_minutes = (
                                        shift_start.hour * 60 + shift_start.minute
                                    )
                                    actual_time_in_minutes = (
                                        actual_time_in.hour * 60 + actual_time_in.minute
                                    )

                                    grace_period = getattr(
                                        attendance.shift, "grace_period_minutes", 5
                                    )
                                    late_minutes = max(
                                        0,
                                        actual_time_in_minutes
                                        - shift_start_minutes
                                        - grace_period,
                                    )
                                    if late_minutes > 0:
                                        total_late_hours += Decimal(
                                            str(late_minutes / 60)
                                        )

                        # If no attendance records, employee gets no pay
                        if days_present == 0:
                            print(
                                f"DEBUG: {emp.name} has no attendance records - no pay"
                            )
                            basic_pay = Decimal(0)
                            allowances = Decimal(0)
                            overtime_pay = Decimal(0)
                            gross_pay = Decimal(0)
                            net_pay = Decimal(0)
                            regular_hours = Decimal(0)
                        else:
                            # Calculate pay based on actual attendance
                            # Allowances are NOT auto-applied; default to 0 unless HR profile specifies (not implemented yet)
                            allowances = Decimal(0)

                            # Calculate hourly rate
                            # 8 hours per day baseline
                            hourly_rate = daily_wage / Decimal(8)

                            # Basic salary = Daily Wage × Days Present (not fractional hours)
                            days_worked = Decimal(days_present)
                            basic_pay = daily_wage * days_worked

                            # Calculate overtime pay
                            overtime_pay = (
                                total_overtime_hours * hourly_rate * Decimal("1.25")
                            )

                            gross_pay = basic_pay + allowances + overtime_pay
                            regular_hours = total_worked_hours - total_overtime_hours

                        # Calculate unpaid leave deduction
                        unpaid_leave_deduction = Decimal(0)
                        if unpaid_leave_days > 0:
                            # Deduct one day's salary for each unpaid leave day
                            unpaid_leave_deduction = daily_wage * Decimal(
                                unpaid_leave_days
                            )

                        # Calculate statutory deductions (only if there's gross pay)
                        if gross_pay > 0:
                            # Get employee status for benefits calculation
                            employee_status = (
                                emp_details.status.lower()
                                if emp_details.status
                                else "probationary"
                            )

                            # Standard statutory contributions for all employees
                            sss_contribution = min(
                                gross_pay * Decimal("0.045"), Decimal("1125")
                            )  # 4.5% max 1125
                            philhealth_contribution = min(
                                gross_pay * Decimal("0.0275"), Decimal("1750")
                            )  # 2.75% max 1750
                            pagibig_contribution = min(
                                gross_pay * Decimal("0.02"), Decimal("100")
                            )  # 2% max 100

                            # Additional benefits only for Regular employees
                            if employee_status == "regular":
                                st_peter_benefit = Decimal(
                                    "100"
                                )  # Fixed amount for regular employees
                                health_card = Decimal(
                                    "50"
                                )  # Health card benefit for regular employees
                            else:
                                # Probationary and Contractual employees don't get additional benefits
                                st_peter_benefit = Decimal(0)
                                health_card = Decimal(0)
                        else:
                            sss_contribution = Decimal(0)
                            philhealth_contribution = Decimal(0)
                            pagibig_contribution = Decimal(0)
                            st_peter_benefit = Decimal(0)
                            health_card = Decimal(0)

                        # Late deduction computed from accumulated late hours
                        late_deduction = total_late_hours * (daily_wage / Decimal(8))

                        total_deductions = (
                            sss_contribution
                            + philhealth_contribution
                            + pagibig_contribution
                            + st_peter_benefit
                            + health_card
                            + unpaid_leave_deduction
                            + late_deduction
                        )
                        net_pay = max(
                            Decimal(0), gross_pay - total_deductions
                        )  # Ensure net pay is not negative

                        print(
                            f"DEBUG: {emp.name} - Days Present: {days_present}, Hours: {total_worked_hours}, OT: {total_overtime_hours}"
                        )
                        print(
                            f"DEBUG: {emp.name} - Gross: {gross_pay}, Deductions: {total_deductions}, Net: {net_pay}"
                        )

                        # Save to database
                        payroll_record = Payroll.objects.create(
                            employee=emp,
                            period_start=start_date,
                            period_end=end_date,
                            basic_pay=basic_pay,
                            allowances=allowances,
                            overtime_pay=overtime_pay,
                            gross_pay=gross_pay,
                            regular_hours=regular_hours,
                            overtime_hours=total_overtime_hours,
                            late_hours=total_late_hours,
                            sss_contribution=sss_contribution,
                            philhealth_contribution=philhealth_contribution,
                            pagibig_contribution=pagibig_contribution,
                            withholding_tax=Decimal(
                                0
                            ),  # TODO: Implement tax calculation
                            st_peter_benefit=st_peter_benefit,
                            unpaid_leave_deduction=unpaid_leave_deduction,
                            other_deductions=health_card,  # Store health card in other_deductions
                            late_deduction=late_deduction,
                            total_deductions=total_deductions,
                            net_pay=net_pay,
                            sick_leave_conversion=Decimal(
                                0
                            ),  # Will be populated in December payroll
                            status="computed",
                            processed_by=request.user,
                        )

                        # Add to display data
                        payroll_data.append(
                            {
                                "employee_name": emp.name,
                                "employee_position": emp_details.position.position_name
                                if emp_details.position
                                else "N/A",
                                "employee_id": emp.id,
                                "employee_status": emp_details.status
                                if emp_details.status
                                else "Probationary",
                                "basic_pay": basic_pay,
                                "allowances": allowances,
                                "overtime_pay": overtime_pay,
                                "gross_pay": gross_pay,
                                "regular_hours": regular_hours,
                                "overtime_hours": total_overtime_hours,
                                "late_hours": total_late_hours,
                                "days_present": days_present,
                                "total_worked_hours": total_worked_hours,
                                "unpaid_leave_days": unpaid_leave_days,
                                "sss_contribution": sss_contribution,
                                "philhealth_contribution": philhealth_contribution,
                                "pagibig_contribution": pagibig_contribution,
                                "st_peter_benefit": st_peter_benefit,
                                "health_card": health_card,
                                "unpaid_leave_deduction": unpaid_leave_deduction,
                                "late_deduction": late_deduction,
                                "total_deductions": total_deductions,
                                "net_pay": net_pay,
                            }
                        )

                        print(f"DEBUG: Saved payroll record for {emp.name}")

                    except EmploymentDetails.DoesNotExist:
                        print(f"DEBUG: No employment details for {emp.name}")
                        continue
                    except Exception as e:
                        print(f"DEBUG: Error processing {emp.name}: {e}")
                        continue

                print("DEBUG: Payroll computation completed successfully!")

            except Exception as e:
                print(f"DEBUG: Error in payroll computation: {e}")
                import traceback

                traceback.print_exc()
                messages.error(request, f"Error computing payroll: {str(e)}")
                return redirect("payroll_computations")

            # Calculate summary totals
            total_gross_pay = sum(item["gross_pay"] for item in payroll_data)
            total_deductions = sum(item["total_deductions"] for item in payroll_data)
            total_net_pay = sum(item["net_pay"] for item in payroll_data)

            # Calculate breakdown of deductions
            total_sss = sum(item["sss_contribution"] for item in payroll_data)
            total_philhealth = sum(
                item["philhealth_contribution"] for item in payroll_data
            )
            total_pagibig = sum(item["pagibig_contribution"] for item in payroll_data)
            total_st_peter = sum(item["st_peter_benefit"] for item in payroll_data)
            total_health_card = sum(item["health_card"] for item in payroll_data)
            total_late_deductions = sum(item["late_deduction"] for item in payroll_data)

            context = {
                "step": "result",
                "payroll_data": payroll_data,
                "start_date": start_date_str,
                "end_date": end_date_str,
                "total_gross_pay": total_gross_pay,
                "total_deductions": total_deductions,
                "total_net_pay": total_net_pay,
                "total_sss": total_sss,
                "total_philhealth": total_philhealth,
                "total_pagibig": total_pagibig,
                "total_st_peter": total_st_peter,
                "total_health_card": total_health_card,
                "total_late_deductions": total_late_deductions,
            }
            return render(request, "ui/payroll_computations.html", context)

    # Handle GET request for initial page load
    context = {
        "step": "setup",
        "departments": Department.objects.all(),
    }
    return render(request, "ui/payroll_computations.html", context)


def personnel_profile(request):
    return render(request, "ui/personnel_profile.html")


@login_required
def user_profile(request):
    """Profile page view with role-based content"""
    user = request.user
    context = {"user": user}

    if user.role in ["admin", "hr"]:
        # Admin/HR Profile Data
        context.update(
            {
                "is_admin_hr": True,
                "total_employees": Personnel.objects.filter(is_archived=False).count(),
                "total_users": CustomUser.objects.filter(is_active=True).count(),
            }
        )

        # Get recent activity (last 10 actions)
        recent_activities = ActivityLog.objects.filter(
            user__role__in=["admin", "hr"]
        ).order_by("-timestamp")[:10]
        context["recent_activities"] = recent_activities

    else:
        # Employee Profile Data
        try:
            personnel = Personnel.objects.get(system_account=user)
            employment_details = EmploymentDetails.objects.get(personnel=personnel)
            identification = Identification.objects.filter(personnel=personnel).first()

            # Calculate leave balances
            current_year = timezone.now().year
            leave_requests = LeaveRequest.objects.filter(
                employee=personnel, start_date__year=current_year, status="Approved"
            )

            # Calculate used leave days by type
            sick_days_used = sum(
                [
                    (req.end_date - req.start_date).days + 1
                    for req in leave_requests.filter(leave_type="Sick")
                ]
            )
            vacation_days_used = sum(
                [
                    (req.end_date - req.start_date).days + 1
                    for req in leave_requests.filter(leave_type="Vacation")
                ]
            )

            # Standard leave allocations (can be made configurable later)
            sick_leave_total = 15
            vacation_leave_total = 15

            context.update(
                {
                    "is_employee": True,
                    "personnel": personnel,
                    "employment_details": employment_details,
                    "identification": identification,
                    "leave_balances": {
                        "sick_leave": {
                            "total": sick_leave_total,
                            "used": sick_days_used,
                            "remaining": sick_leave_total - sick_days_used,
                        },
                        "vacation_leave": {
                            "total": vacation_leave_total,
                            "used": vacation_days_used,
                            "remaining": vacation_leave_total - vacation_days_used,
                        },
                    },
                }
            )

            # Get recent payroll for benefits overview
            recent_payroll = (
                Payroll.objects.filter(employee=personnel)
                .order_by("-created_at")
                .first()
            )
            if recent_payroll:
                context["recent_payroll"] = recent_payroll

        except Personnel.DoesNotExist:
            messages.error(request, "Personnel record not found. Please contact HR.")
            return redirect("dashboard")
        except EmploymentDetails.DoesNotExist:
            messages.error(request, "Employment details not found. Please contact HR.")
            return redirect("dashboard")

    # Log profile view activity
    log_user_activity(
        user=user,
        action="profile_view",
        description=f"User {user.username} viewed their profile",
        request=request,
    )

    return render(request, "ui/profile.html", context)


@login_required
def employee_profile(request):
    """Dedicated employee profile page"""
    user = request.user

    # Ensure only employees can access this page
    if user.role not in ["employee"]:
        messages.error(request, "Access denied. This page is for employees only.")
        return redirect("dashboard")

    context = {"user": user}

    try:
        personnel = Personnel.objects.get(system_account=user)
        employment_details = EmploymentDetails.objects.get(personnel=personnel)
        identification = Identification.objects.filter(personnel=personnel).first()

        # Calculate leave balances
        current_year = timezone.now().year
        leave_requests = LeaveRequest.objects.filter(
            employee=personnel, start_date__year=current_year, status="Approved"
        )

        # Calculate used leave days by type
        sick_days_used = sum(
            [
                (req.end_date - req.start_date).days + 1
                for req in leave_requests.filter(leave_type="Sick")
            ]
        )
        vacation_days_used = sum(
            [
                (req.end_date - req.start_date).days + 1
                for req in leave_requests.filter(leave_type="Vacation")
            ]
        )

        # Standard leave allocations for Regular employees
        sick_leave_total = 5
        vacation_leave_total = 5

        context.update(
            {
                "personnel": personnel,
                "employment_details": employment_details,
                "identification": identification,
                "leave_balances": {
                    "sick_leave": {
                        "total": sick_leave_total,
                        "used": sick_days_used,
                        "remaining": sick_leave_total - sick_days_used,
                    },
                    "vacation_leave": {
                        "total": vacation_leave_total,
                        "used": vacation_days_used,
                        "remaining": vacation_leave_total - vacation_days_used,
                    },
                },
            }
        )

        # Get recent payroll for benefits overview
        recent_payroll = (
            Payroll.objects.filter(employee=personnel).order_by("-created_at").first()
        )
        if recent_payroll:
            context["recent_payroll"] = recent_payroll

    except Personnel.DoesNotExist:
        messages.error(request, "Personnel record not found. Please contact HR.")
        return redirect("dashboard")
    except EmploymentDetails.DoesNotExist:
        messages.error(request, "Employment details not found. Please contact HR.")
        return redirect("dashboard")

    # Log profile view activity
    log_user_activity(
        user=user,
        action="employee_profile_view",
        description=f"Employee {user.username} viewed their profile",
        request=request,
    )

    return render(request, "ui/employee_profile.html", context)


def get_dashboard_profile_data(request):
    """API endpoint to get user profile data for dashboard"""
    user = request.user
    data = {
        "success": True,
        "full_name": f"{user.first_name} {user.last_name}"
        if hasattr(user, "first_name") and hasattr(user, "last_name")
        else user.username,
        "profile_image": "/static/ui/images/profile-img.jpg",  # Default image path
    }
    return JsonResponse(data)


def user_login(request):
    """Main login page with selection between Employee and HR/Admin"""
    return render(request, "ui/login.html")


def employee_login(request):
    """Employee login page - Only for employees"""
    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get("username")
            password = form.cleaned_data.get("password")
            user = authenticate(request, username=username, password=password)
            if user is not None:
                # Check if user role is 'employee'
                if user.role == "employee":
                    login(request, user)
                    return redirect("dashboard")
                else:
                    messages.error(
                        request,
                        "Access denied. This login is for employees only. Please use the HR/Admin login.",
                    )
                    return render(request, "ui/employee_login.html", {"form": form})
            else:
                messages.error(request, "Invalid username or password.")
                return render(request, "ui/employee_login.html", {"form": form})
        else:
            messages.error(request, "Invalid username or password.")
            return render(request, "ui/employee_login.html", {"form": form})
    else:
        form = AuthenticationForm()
    return render(request, "ui/employee_login.html", {"form": form})


def hradmin_login(request):
    """HR/Admin login page - Only for HR and Admin users"""
    if request.method == "POST":
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get("username")
            password = form.cleaned_data.get("password")
            user = authenticate(request, username=username, password=password)
            if user is not None:
                # Check if user role is 'hr' or 'admin'
                if user.role in ["hr", "admin"]:
                    login(request, user)
                    return redirect("dashboard")
                else:
                    messages.error(
                        request,
                        "Access denied. This login is for HR/Admin only. Please use the Employee login.",
                    )
                    return render(request, "ui/hradmin_login.html", {"form": form})
            else:
                messages.error(request, "Invalid username or password.")
                return render(request, "ui/hradmin_login.html", {"form": form})
        else:
            messages.error(request, "Invalid username or password.")
            return render(request, "ui/hradmin_login.html", {"form": form})
    else:
        form = AuthenticationForm()
    return render(request, "ui/hradmin_login.html", {"form": form})


def user_logout(request):
    logout(request)
    return redirect("login")


def create_account(request):
    if request.method == "POST":
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        pass  # This function is incomplete


@login_required
@require_POST
def change_password(request):
    """Handle password change requests"""
    try:
        data = json.loads(request.body)
        current_password = data.get("current_password")
        new_password = data.get("new_password")
        confirm_password = data.get("confirm_password")

        # Validate input
        if not all([current_password, new_password, confirm_password]):
            return JsonResponse({"success": False, "error": "All fields are required"})

        if new_password != confirm_password:
            return JsonResponse(
                {"success": False, "error": "New passwords do not match"}
            )

        if len(new_password) < 8:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Password must be at least 8 characters long",
                }
            )

        # Verify current password
        user = request.user
        if not user.check_password(current_password):
            return JsonResponse(
                {"success": False, "error": "Current password is incorrect"}
            )

        # Set new password
        user.set_password(new_password)
        user.save()

        # Update session to prevent logout
        from django.contrib.auth import update_session_auth_hash

        update_session_auth_hash(request, user)

        # Log password change activity
        log_user_activity(
            user=user,
            action="password_change",
            description=f"User {user.username} changed their password",
            request=request,
        )

        return JsonResponse(
            {"success": True, "message": "Password changed successfully"}
        )

    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid request format"})
    except Exception as e:
        import logging

        logging.error(f"Error changing password: {e}")
        return JsonResponse(
            {"success": False, "error": "An error occurred while changing password"}
        )


def edit_profile(request):
    if request.method == "POST":
        form = UserProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            return redirect("user_profile")
    else:
        form = UserProfileForm(instance=request.user)
    return render(request, "ui/edit_profile.html", {"form": form})


def forgot_password(request):
    """Step 1: Enter username to find account"""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()

        if not username:
            messages.error(request, "Please enter your username.")
            return render(request, "ui/forgot_password.html")

        try:
            # Find user by username
            user = CustomUser.objects.get(username=username)

            # Get associated personnel record with phone number
            if hasattr(user, "personnel_record") and user.personnel_record:
                personnel = user.personnel_record
                phone_number = personnel.contact_number

                if not phone_number:
                    messages.error(
                        request,
                        "No phone number associated with this account. Please contact HR.",
                    )
                    return render(request, "ui/forgot_password.html")

                # Store username and phone in session
                request.session["reset_username"] = username
                request.session["reset_phone"] = phone_number
                request.session["otp_attempts"] = 0

                return redirect("forgot_password_confirm")
            else:
                messages.error(
                    request,
                    "No phone number associated with this account. Please contact HR.",
                )
                return render(request, "ui/forgot_password.html")

        except CustomUser.DoesNotExist:
            # Don't reveal if username exists or not for security
            messages.error(request, "Account not found. Please check your username.")
            return render(request, "ui/forgot_password.html")

    return render(request, "ui/forgot_password.html")


def forgot_password_confirm(request):
    """Step 2: Confirm masked phone number"""
    username = request.session.get("reset_username")
    phone_number = request.session.get("reset_phone")

    if not username or not phone_number:
        messages.error(request, "Session expired. Please start again.")
        return redirect("forgot_password")

    # Import twilio service
    from .twilio_helper import twilio_service

    # Mask phone number for display
    masked_phone = twilio_service.mask_phone_number(phone_number)

    return render(
        request, "ui/forgot_password_confirm.html", {"masked_phone": masked_phone}
    )


def forgot_password_send_otp(request):
    """Step 3: Send OTP via SMS"""
    if request.method != "POST":
        return redirect("forgot_password")

    username = request.session.get("reset_username")
    phone_number = request.session.get("reset_phone")

    if not username or not phone_number:
        messages.error(request, "Session expired. Please start again.")
        return redirect("forgot_password")

    # Check resend cooldown (60 seconds)
    from django.utils import timezone
    from datetime import timedelta

    last_sent = request.session.get("last_otp_sent")
    if last_sent:
        last_sent_time = timezone.datetime.fromisoformat(last_sent)
        time_diff = timezone.now() - last_sent_time

        if time_diff < timedelta(seconds=60):
            remaining = 60 - int(time_diff.total_seconds())
            messages.error(
                request,
                f"Please wait {remaining} seconds before requesting another code.",
            )
            return redirect("forgot_password_verify_otp")

    # Import twilio service
    from .twilio_helper import twilio_service

    # Send OTP
    result = twilio_service.send_otp(phone_number)

    if result["success"]:
        # Update session with send time
        request.session["last_otp_sent"] = timezone.now().isoformat()
        messages.success(request, "OTP code sent to your phone number.")
        return redirect("forgot_password_verify_otp")
    else:
        messages.error(request, f"Failed to send OTP: {result['message']}")
        return redirect("forgot_password_confirm")


def forgot_password_verify_otp(request):
    """Step 4: Verify OTP code"""
    username = request.session.get("reset_username")
    phone_number = request.session.get("reset_phone")

    if not username or not phone_number:
        messages.error(request, "Session expired. Please start again.")
        return redirect("forgot_password")

    if request.method == "POST":
        otp_code = request.POST.get("otp_code", "").strip()

        if not otp_code:
            messages.error(request, "Please enter the OTP code.")
            return render(request, "ui/forgot_password_verify_otp.html")

        # Check attempt limit (5 attempts)
        otp_attempts = request.session.get("otp_attempts", 0)

        if otp_attempts >= 5:
            # Clear session and force restart
            request.session.flush()
            messages.error(
                request,
                "Maximum verification attempts reached. Please start the process again.",
            )
            return redirect("forgot_password")

        # Import twilio service
        from .twilio_helper import twilio_service

        # Verify OTP
        result = twilio_service.verify_otp(phone_number, otp_code)

        if result["success"]:
            # OTP verified successfully
            request.session["otp_verified"] = True
            return redirect("forgot_password_reset")
        else:
            # Increment attempt counter
            request.session["otp_attempts"] = otp_attempts + 1
            remaining_attempts = 5 - (otp_attempts + 1)

            if remaining_attempts > 0:
                messages.error(
                    request,
                    f"{result['message']}. {remaining_attempts} attempts remaining.",
                )
            else:
                request.session.flush()
                messages.error(
                    request,
                    "Maximum verification attempts reached. Please start the process again.",
                )
                return redirect("forgot_password")

            return render(request, "ui/forgot_password_verify_otp.html")

    # Import twilio service for masked phone display
    from .twilio_helper import twilio_service

    masked_phone = twilio_service.mask_phone_number(phone_number)

    return render(
        request, "ui/forgot_password_verify_otp.html", {"masked_phone": masked_phone}
    )


def forgot_password_reset(request):
    """Step 5: Reset password"""
    username = request.session.get("reset_username")
    otp_verified = request.session.get("otp_verified")

    if not username or not otp_verified:
        messages.error(
            request, "Unauthorized access. Please complete OTP verification."
        )
        return redirect("forgot_password")

    if request.method == "POST":
        new_password = request.POST.get("new_password", "").strip()
        confirm_password = request.POST.get("confirm_password", "").strip()

        # Validate passwords
        if not new_password or not confirm_password:
            messages.error(request, "Please fill in all fields.")
            return render(request, "ui/forgot_password_reset.html")

        if new_password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, "ui/forgot_password_reset.html")

        if len(new_password) < 8:
            messages.error(request, "Password must be at least 8 characters long.")
            return render(request, "ui/forgot_password_reset.html")

        try:
            # Update user password
            user = CustomUser.objects.get(username=username)
            user.set_password(new_password)
            user.save()

            # Clear session
            request.session.flush()

            messages.success(
                request,
                "Password reset successfully! You can now login with your new password.",
            )
            return redirect("login")

        except CustomUser.DoesNotExist:
            messages.error(request, "User not found.")
            return redirect("forgot_password")

    return render(request, "ui/forgot_password_reset.html")


@login_required
def fingerprint_scanner(request):
    """Renders the fingerprint scanner page."""
    return render(request, "ui/fingerprint_scanner.html")


@login_required
def reports(request):
    # Get employees with their department information for auto-selection
    # Since EmploymentDetails has a ForeignKey to Personnel, we need to use prefetch_related
    employees = (
        Personnel.objects.filter(is_archived=False)
        .prefetch_related("employmentdetails_set__department")
        .order_by("name")
    )
    departments = Department.objects.all().order_by("name")

    # Check if there's any payroll data to show
    has_payroll_data = Payroll.objects.exists()

    context = {
        "employees": employees,
        "departments": departments,
        "user": request.user,
        "has_payroll_data": has_payroll_data,
        "today": timezone.now().date(),
    }
    return render(request, "ui/reports.html", context)


@login_required
def attendance_report_api(request):
    """API endpoint to generate attendance report data"""
    try:
        # Get filter parameters
        employee_id = request.GET.get("employee_id", "all")
        start_date_str = request.GET.get("start_date")
        end_date_str = request.GET.get("end_date")

        # Parse dates
        if start_date_str:
            start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        else:
            # Default to current month start
            today = timezone.now().date()
            start_date = today.replace(day=1)

        if end_date_str:
            end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
        else:
            # Default to today
            end_date = timezone.now().date()

        # Build base query
        attendance_query = (
            Attendance.objects.filter(date__gte=start_date, date__lte=end_date)
            .select_related("personnel", "shift")
            .order_by("-date", "personnel__name")
        )

        # Filter by employee if specified
        if employee_id != "all":
            try:
                employee = Personnel.objects.get(id=employee_id)
                attendance_query = attendance_query.filter(personnel=employee)
            except Personnel.DoesNotExist:
                return JsonResponse({"error": "Employee not found"}, status=404)

        # Get attendance records
        attendance_records = list(attendance_query)

        # Calculate statistics
        total_records = len(attendance_records)
        # Late employees should be counted as both present (attended) and late (tardy)
        total_present = sum(
            1 for record in attendance_records if record.status in ["present", "late"]
        )
        total_absent = sum(
            1 for record in attendance_records if record.status == "absent"
        )
        total_late = sum(1 for record in attendance_records if record.status == "late")
        total_worked_hours = sum(
            float(record.worked_hours or 0) for record in attendance_records
        )
        total_overtime_hours = sum(
            float(record.overtime_hours or 0) for record in attendance_records
        )

        # Format attendance data for response
        attendance_data = []
        for record in attendance_records:
            # Format employee ID to lowercase with underscores
            emp_id = (
                str(record.personnel.employee_id).lower().replace("-", "_")
                if record.personnel.employee_id
                else "--"
            )
            attendance_data.append(
                {
                    "employee_id": emp_id,
                    "employee_name": record.personnel.name,
                    "date": record.date.strftime("%Y-%m-%d"),
                    "date_display": record.date.strftime("%b %d, %Y"),
                    "shift": record.shift.name if record.shift else "--",
                    "time_in": record.time_in_1.strftime("%H:%M")
                    if record.time_in_1
                    else "--",
                    "time_out": record.time_out_1.strftime("%H:%M")
                    if record.time_out_1
                    else "--",
                    "status": record.get_status_display(),
                    "status_class": record.status.lower(),
                    "worked_hours": f"{record.worked_hours:.2f}"
                    if record.worked_hours
                    else "0.00",
                    "overtime_hours": f"{record.overtime_hours:.2f}"
                    if record.overtime_hours
                    else "0.00",
                }
            )

        return JsonResponse(
            {
                "success": True,
                "attendance_data": attendance_data,
                "statistics": {
                    "total_records": total_records,
                    "total_present": total_present,
                    "total_absent": total_absent,
                    "total_late": total_late,
                    "total_worked_hours": f"{total_worked_hours:.2f}",
                    "total_overtime_hours": f"{total_overtime_hours:.2f}",
                },
                "date_range": {
                    "start_date": start_date.strftime("%Y-%m-%d"),
                    "end_date": end_date.strftime("%Y-%m-%d"),
                    "start_date_display": start_date.strftime("%b %d, %Y"),
                    "end_date_display": end_date.strftime("%b %d, %Y"),
                },
            }
        )

    except Exception as e:
        return JsonResponse(
            {"error": f"Error generating attendance report: {str(e)}"}, status=500
        )


@login_required
def generate_report_api(request):
    """
    API endpoint to generate report data based on filters.
    Supports both GET and POST requests for flexibility.
    """
    try:
        # Handle both GET and POST requests
        if request.method == "GET":
            employee_id = request.GET.get("employee_id")
            department_id = request.GET.get("department_id")
            start_date_str = request.GET.get("start_date")
            end_date_str = request.GET.get("end_date")
            pay_period = request.GET.get("pay_period", "current")
        elif request.method == "POST":
            data = json.loads(request.body)
            employee_id = data.get("employee")
            department_id = data.get("department")
            pay_period = data.get("pay_period", "current")
            start_date_str = data.get("date_from")
            end_date_str = data.get("date_to")
        else:
            return JsonResponse({"error": "Invalid request method"}, status=405)

        # Determine date range based on pay period
        today = timezone.localtime(timezone.now()).date()
        start_date, end_date = None, None

        if pay_period == "current":
            # Current pay period logic (13th/28th cutoff, 15th/31st payday)
            if today.day <= 15:
                start_date = today.replace(day=1)
                end_date = today.replace(day=15)
            else:
                start_date = today.replace(day=16)
                # Get last day of current month
                next_month = today.replace(day=28) + timedelta(days=4)
                end_date = next_month - timedelta(days=next_month.day)
        elif pay_period == "previous":
            if today.day <= 15:
                # Previous period was 16th to end of last month
                first_of_this_month = today.replace(day=1)
                last_of_last_month = first_of_this_month - timedelta(days=1)
                start_date = last_of_last_month.replace(day=16)
                end_date = last_of_last_month
            else:
                # Previous period was 1st to 15th of this month
                start_date = today.replace(day=1)
                end_date = today.replace(day=15)
        elif pay_period == "custom" and start_date_str and end_date_str:
            try:
                # Try different date formats
                for date_format in ["%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"]:
                    try:
                        start_date = datetime.strptime(
                            start_date_str, date_format
                        ).date()
                        end_date = datetime.strptime(end_date_str, date_format).date()
                        break
                    except ValueError:
                        continue
                if not start_date or not end_date:
                    raise ValueError("Invalid date format")
            except ValueError:
                return JsonResponse(
                    {
                        "error": "Invalid date format. Use YYYY-MM-DD, DD/MM/YYYY, or MM/DD/YYYY."
                    },
                    status=400,
                )

        # Start with a base queryset
        payroll_data = Payroll.objects.select_related("employee").all()

        # Apply filters
        if employee_id and employee_id != "all":
            payroll_data = payroll_data.filter(employee_id=employee_id)

        if department_id and department_id != "all":
            payroll_data = payroll_data.filter(
                employee__employmentdetails_set__department_id=department_id
            )

        # Apply date filtering (include any records that OVERLAP the selected range)
        # Previously used containment (start>= and end<=) which could exclude valid periods with slightly different boundaries.
        if start_date and end_date:
            payroll_data = payroll_data.filter(
                models.Q(period_start__lte=end_date)
                & models.Q(period_end__gte=start_date)
            )

        # Order by most recent first
        payroll_data = payroll_data.order_by("-period_end", "employee__name")

        # Prepare data for JSON response
        report = []
        for payroll in payroll_data:
            # Get employee ID from employment details if available
            emp_id = "N/A"
            try:
                # Try to get from Personnel model first
                if payroll.employee.employee_id:
                    emp_id = str(payroll.employee.employee_id).lower().replace("-", "_")
                else:
                    # Try to get from EmploymentDetails if Personnel doesn't have it
                    employment_details = payroll.employee.employmentdetails_set.first()
                    if employment_details and hasattr(
                        employment_details, "employee_id"
                    ):
                        emp_id = (
                            str(employment_details.employee_id)
                            .lower()
                            .replace("-", "_")
                        )
            except:
                emp_id = "N/A"

            report.append(
                {
                    "employee_name": payroll.employee.name,
                    "employee_id": emp_id,
                    "pay_period": f"{payroll.period_start.strftime('%b %d, %Y')} - {payroll.period_end.strftime('%b %d, %Y')}",
                    "gross_pay": f"{payroll.gross_pay:,.2f}",
                    "deductions": f"{payroll.total_deductions:,.2f}",
                    "net_pay": f"{payroll.net_pay:,.2f}",
                    "status": payroll.status,
                    "status_display": getattr(
                        payroll, "get_status_display", lambda: payroll.status
                    )(),
                }
            )

        # Summary Metrics
        total_payroll_cost = (
            payroll_data.aggregate(total=models.Sum("gross_pay"))["total"] or 0
        )
        total_employees_paid = payroll_data.values("employee_id").distinct().count()

        # Calculate additional metrics
        total_net_pay = (
            payroll_data.aggregate(total=models.Sum("net_pay"))["total"] or 0
        )
        total_deductions = (
            payroll_data.aggregate(total=models.Sum("total_deductions"))["total"] or 0
        )

        summary = {
            "total_payroll_cost": f"₱{total_payroll_cost:,.2f}",
            "total_employees_paid": total_employees_paid,
            "total_net_pay": f"₱{total_net_pay:,.2f}",
            "total_deductions": f"₱{total_deductions:,.2f}",
        }

        return JsonResponse({"payroll_summary": report, "summary_metrics": summary})

    except Exception as e:
        import logging

        logging.error(f"Error in generate_report_api: {e}")
        return JsonResponse(
            {"error": "An error occurred while generating the report."}, status=500
        )


@login_required
def leave_report_api(request):
    """Generate leave report data"""
    try:
        # Get filter parameters
        employee_id = request.GET.get("employee_id", "all")
        department_id = request.GET.get("department_id", "all")
        status_filter = request.GET.get("status", "all")
        leave_type_filter = request.GET.get("leave_type", "all")

        # Base queryset
        leave_requests = LeaveRequest.objects.select_related("employee").all()

        # Apply filters
        if employee_id != "all":
            leave_requests = leave_requests.filter(employee_id=employee_id)

        if department_id != "all":
            leave_requests = leave_requests.filter(
                employee__employmentdetails__department_id=department_id
            )

        if status_filter != "all":
            leave_requests = leave_requests.filter(status=status_filter)

        if leave_type_filter != "all":
            leave_requests = leave_requests.filter(leave_type=leave_type_filter)

        # Order by most recent first
        leave_requests = leave_requests.order_by("-date_requested")

        # Prepare data
        leave_data = []
        for leave in leave_requests:
            # Calculate leave duration
            duration = (leave.end_date - leave.start_date).days + 1

            # Get employee department
            try:
                department = (
                    leave.employee.employmentdetails.department.name
                    if leave.employee.employmentdetails.department
                    else "N/A"
                )
            except:
                department = "N/A"

            leave_data.append(
                {
                    "id": leave.id,
                    "employee_name": leave.employee.name,
                    "employee_id": leave.employee.id,
                    "department": department,
                    "leave_type": leave.get_leave_type_display(),
                    "leave_type_code": leave.leave_type,
                    "start_date": leave.start_date.strftime("%Y-%m-%d"),
                    "end_date": leave.end_date.strftime("%Y-%m-%d"),
                    "duration": duration,
                    "reason": leave.reason or "N/A",
                    "status": leave.status,
                    "date_requested": leave.date_requested.strftime("%Y-%m-%d %H:%M"),
                }
            )

        # Calculate statistics
        total_requests = leave_requests.count()
        pending_requests = leave_requests.filter(status="Pending").count()
        approved_requests = leave_requests.filter(status="Approved").count()
        rejected_requests = leave_requests.filter(status="Rejected").count()

        # Leave type breakdown
        leave_type_stats = {}
        for choice in LeaveRequest.LEAVE_TYPE_CHOICES:
            count = leave_requests.filter(leave_type=choice[0]).count()
            leave_type_stats[choice[1]] = count

        return JsonResponse(
            {
                "success": True,
                "data": leave_data,
                "statistics": {
                    "total_requests": total_requests,
                    "pending_requests": pending_requests,
                    "approved_requests": approved_requests,
                    "rejected_requests": rejected_requests,
                    "leave_type_breakdown": leave_type_stats,
                },
            }
        )

    except Exception as e:
        import logging

        logging.error(f"Error in leave_report_api: {e}")
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@require_GET
def analytics_dashboard_api(request):
    """
    Analytics for the Reports > Analytics tab using real DB data.
    Optional query params:
      - start_date, end_date (YYYY-MM-DD) for range-based charts (attendance, OT, leaves, heatmap)
      - months (int) number of recent months for payroll trend (default 6)
    """
    try:
        today = timezone.localtime(timezone.now()).date()
        start_str = request.GET.get("start_date")
        end_str = request.GET.get("end_date")
        months = int(request.GET.get("months", 6))

        end_date = datetime.strptime(end_str, "%Y-%m-%d").date() if end_str else today
        # Default to last 90 days to avoid empty charts in typical data sets
        start_date = (
            datetime.strptime(start_str, "%Y-%m-%d").date()
            if start_str
            else (end_date - timedelta(days=90))
        )

        # 1) Payroll Cost Trends (monthly)
        payroll_qs = Payroll.objects.all()
        if months and months > 0:
            first_of_month = date(today.year, today.month, 1)
            # approximate back by months*31 days then clamp to 1st
            from_month = (first_of_month - timedelta(days=months * 31)).replace(day=1)
            payroll_qs = payroll_qs.filter(period_end__gte=from_month)

        monthly = (
            payroll_qs.annotate(month=TruncMonth("period_end"))
            .values("month")
            .annotate(total=Sum("net_pay"))
            .order_by("month")
        )
        payroll_labels = [row["month"].strftime("%b %Y") for row in monthly]
        payroll_values = [float(row["total"] or 0) for row in monthly]

        # Helper: Personnel -> Department name
        def dept_map_for_person_ids(ids):
            m = {}
            if not ids:
                return m
            for ed in EmploymentDetails.objects.filter(
                personnel_id__in=list(ids)
            ).select_related("department"):
                m[ed.personnel_id] = ed.department.name if ed.department else "N/A"
            return m

        # 2) Attendance Rate by Department
        att_qs = Attendance.objects.filter(date__range=[start_date, end_date])
        person_ids = att_qs.values_list("personnel_id", flat=True).distinct()
        p2d = dept_map_for_person_ids(person_ids)
        counters = {}
        for row in att_qs.values("personnel_id", "status"):
            dept = p2d.get(row["personnel_id"], "N/A")
            if dept not in counters:
                counters[dept] = {"present": 0, "total": 0}
            if row["status"] in ["present", "late"]:
                counters[dept]["present"] += 1
            counters[dept]["total"] += 1
        att_labels = list(counters.keys())
        att_rates = [
            round((counters[d]["present"] / counters[d]["total"]) * 100, 1)
            if counters[d]["total"]
            else 0
            for d in att_labels
        ]

        # 3) Overtime by Department, stacked weekday/weekend/holiday
        ot_qs = Attendance.objects.filter(
            date__range=[start_date, end_date], overtime_hours__gt=0
        )
        person_ids_ot = ot_qs.values_list("personnel_id", flat=True).distinct()
        p2d_ot = dept_map_for_person_ids(person_ids_ot)
        holidays_set = set(
            Holiday.objects.filter(date__range=[start_date, end_date]).values_list(
                "date", flat=True
            )
        )
        ot_map = {}
        for rec in ot_qs.values("personnel_id", "date").annotate(
            total=Sum("overtime_hours")
        ):
            dept = p2d_ot.get(rec["personnel_id"], "N/A")
            day = rec["date"]
            bucket = "weekday"
            if day in holidays_set:
                bucket = "holiday"
            elif day.weekday() >= 5:
                bucket = "weekend"
            if dept not in ot_map:
                ot_map[dept] = {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0}
            ot_map[dept][bucket] += float(rec["total"] or 0)
        ot_labels = list(ot_map.keys())
        ot_weekday = [round(ot_map[d]["weekday"], 2) for d in ot_labels]
        ot_weekend = [round(ot_map[d]["weekend"], 2) for d in ot_labels]
        ot_holiday = [round(ot_map[d]["holiday"], 2) for d in ot_labels]

        # 4) Leave Type Distribution (Approved + Pending by default), overlapped days in range
        # Allow overriding via ?statuses=Approved,Pending  (comma-separated)
        statuses_param = request.GET.get("statuses")
        if statuses_param:
            status_list = [s.strip() for s in statuses_param.split(",") if s.strip()]
        else:
            # Default: include all common statuses so all leave types in-range are reflected
            status_list = ["Approved", "Pending", "Rejected"]
        leaves = LeaveRequest.objects.filter(
            status__in=status_list, end_date__gte=start_date, start_date__lte=end_date
        )
        # Pre-seed all known leave types to ensure they always appear in the legend
        all_leave_types = [
            label for (_, label) in getattr(LeaveRequest, "LEAVE_TYPE_CHOICES", [])
        ] or []
        leave_days = {lt: 0 for lt in all_leave_types}
        leave_requests = {lt: 0 for lt in all_leave_types}
        for lv in leaves:
            s = max(lv.start_date, start_date)
            e = min(lv.end_date, end_date)
            days = max(0, (e - s).days + 1)
            label = getattr(lv, "get_leave_type_display", lambda: lv.leave_type)()
            leave_days[label] = leave_days.get(label, 0) + days
            leave_requests[label] = leave_requests.get(label, 0) + 1
        # Keep deterministic order aligned with model choices if available, else sorted
        if all_leave_types:
            leave_labels = all_leave_types
        else:
            leave_labels = sorted(list(leave_days.keys() | leave_requests.keys()))
        leave_values = [leave_days.get(k, 0) for k in leave_labels]
        leave_req_values = [leave_requests.get(k, 0) for k in leave_labels]

        # 5) Top 10 Employees by OT
        top = (
            Attendance.objects.filter(date__range=[start_date, end_date])
            .values("personnel_id", "personnel__name")
            .annotate(total_ot=Sum("overtime_hours"))
            .order_by("-total_ot")[:10]
        )
        top_ids = [r["personnel_id"] for r in top]
        top_dept = dept_map_for_person_ids(top_ids)
        top_employees = [
            {
                "employee": r["personnel__name"],
                "department": top_dept.get(r["personnel_id"], "N/A"),
                "hours": float(r["total_ot"] or 0),
            }
            for r in top
        ]

        # 6) Department-wise Payroll Summary (Net Pay) within selected range (overlap)
        dp_rows = (
            Payroll.objects.filter(
                models.Q(period_start__lte=end_date)
                & models.Q(period_end__gte=start_date)
            )
            .values("employee_id")
            .annotate(net=Sum("net_pay"))
        )
        emp_ids = [r["employee_id"] for r in dp_rows]
        emp_dept = dept_map_for_person_ids(emp_ids)
        dept_totals = {}
        for r in dp_rows:
            dept = emp_dept.get(r["employee_id"], "N/A")
            dept_totals[dept] = dept_totals.get(dept, 0.0) + float(r["net"] or 0)
        dept_heatmap = [
            {"department": d, "net_pay": round(v, 2)} for d, v in dept_totals.items()
        ]

        return JsonResponse(
            {
                "success": True,
                "payroll_cost": {"labels": payroll_labels, "values": payroll_values},
                "attendance_by_dept": {"labels": att_labels, "rates": att_rates},
                "overtime_by_dept": {
                    "labels": ot_labels,
                    "weekday": ot_weekday,
                    "weekend": ot_weekend,
                    "holiday": ot_holiday,
                },
                "leave_distribution": {
                    "labels": leave_labels,
                    "values": leave_values,
                    "requests": leave_req_values,
                },
                "top_overtime_employees": top_employees,
                "dept_payroll_heatmap": dept_heatmap,
                "range": {
                    "start_date": start_date.strftime("%Y-%m-%d"),
                    "end_date": end_date.strftime("%Y-%m-%d"),
                },
            }
        )
    except Exception as e:
        logging.exception("analytics_dashboard_api error")
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
@require_POST
def approve_leave(request, leave_id):
    """Approve a leave request"""
    try:
        leave_request = get_object_or_404(LeaveRequest, id=leave_id)

        # Check sick leave eligibility for paid leave
        if leave_request.leave_type == "Sick":
            is_eligible, remaining_credits, reason = (
                leave_request.check_sick_leave_eligibility()
            )
            leave_days = leave_request.get_duration_days()

            if is_eligible and leave_days <= remaining_credits:
                leave_request.is_paid = True
                message = f"Sick leave approved as PAID leave ({leave_days} day(s) used, {remaining_credits - leave_days} remaining)"
            else:
                leave_request.is_paid = False
                if not is_eligible:
                    message = f"Sick leave approved as UNPAID leave. Reason: {reason}"
                else:
                    message = f"Sick leave approved as UNPAID leave. Requested {leave_days} days but only {remaining_credits} credits remaining"
        else:
            # Other leave types default to paid (can be customized per company policy)
            leave_request.is_paid = True
            message = "Leave request approved successfully"

        # Update status and approval details
        leave_request.status = "Approved"
        leave_request.approved_by = request.user
        leave_request.approved_at = timezone.now()
        leave_request.save()

        # Create attendance records for the leave period
        from datetime import timedelta

        current_date = leave_request.start_date
        while current_date <= leave_request.end_date:
            # Create or update attendance record for each day
            attendance, created = Attendance.objects.get_or_create(
                personnel=leave_request.employee,
                date=current_date,
                defaults={
                    "status": "on_leave",
                    "worked_hours": 8.0
                    if leave_request.is_paid
                    else 0.0,  # Full day if paid
                },
            )
            if not created:
                # Update existing attendance
                attendance.status = "on_leave"
                attendance.worked_hours = 8.0 if leave_request.is_paid else 0.0
                attendance.save()

            current_date += timedelta(days=1)

        return JsonResponse(
            {"success": True, "message": message, "is_paid": leave_request.is_paid}
        )

    except Exception as e:
        import logging

        logging.error(f"Error approving leave: {e}")
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@require_POST
def reject_leave(request, leave_id):
    """Reject a leave request"""
    try:
        data = json.loads(request.body)
        rejection_reason = data.get("reason", "No reason provided")

        leave_request = get_object_or_404(LeaveRequest, id=leave_id)

        # Update status and add rejection reason
        leave_request.status = "Rejected"
        if not leave_request.reason:
            leave_request.reason = f"Rejected: {rejection_reason}"
        else:
            leave_request.reason += f"\n\nRejected: {rejection_reason}"
        leave_request.save()

        return JsonResponse(
            {"success": True, "message": "Leave request rejected successfully"}
        )

    except Exception as e:
        import logging

        logging.error(f"Error rejecting leave: {e}")
        return JsonResponse({"error": str(e)}, status=500)


@login_required
def get_employee_department_api(request):
    """
    API endpoint to get employee's department for auto-selection in reports.
    """
    if request.method == "GET":
        employee_id = request.GET.get("employee_id")

        if not employee_id or employee_id == "all":
            return JsonResponse({"department_id": "all"})

        try:
            employee = Personnel.objects.get(id=employee_id, is_archived=False)
            # Get the first (and usually only) employment details record
            employment_details = employee.employmentdetails_set.first()
            if employment_details and employment_details.department:
                return JsonResponse(
                    {
                        "department_id": employment_details.department.id,
                        "department_name": employment_details.department.name,
                    }
                )
            else:
                return JsonResponse({"department_id": "all"})
        except Personnel.DoesNotExist:
            return JsonResponse({"error": "Employee not found"}, status=404)
        except Exception as e:
            return JsonResponse({"error": "An error occurred"}, status=500)

    return JsonResponse({"error": "Invalid request method"}, status=405)


# Statutory Contributions Views
def statutory_contributions_list(request):
    try:
        contributions = StatutoryContribution.objects.all().order_by(
            "contribution_type", "-effective_date"
        )

        # Group contributions by type
        grouped_contributions = {}
        for contribution in contributions:
            if contribution.contribution_type not in grouped_contributions:
                grouped_contributions[contribution.contribution_type] = []
            grouped_contributions[contribution.contribution_type].append(contribution)

        context = {
            "grouped_contributions": grouped_contributions,
            "contribution_types": dict(StatutoryContribution.CONTRIBUTION_TYPE_CHOICES),
        }
    except Exception as e:
        # If there's an error (like model doesn't exist), show an empty page with a message
        context = {
            "error_message": "The Statutory Contributions module is currently being set up. Please run migrations to complete the setup.",
            "grouped_contributions": {},
            "contribution_types": {},
        }

    return render(request, "ui/statutory_contributions_list.html", context)


def statutory_contribution_add(request):
    try:
        if request.method == "POST":
            contribution_type = request.POST.get("contribution_type")
            employee_share = request.POST.get("employee_share")
            employer_share = request.POST.get("employer_share")
            description = request.POST.get("description")
            effective_date = request.POST.get("effective_date")

            # Create new contribution
            contribution = StatutoryContribution(
                contribution_type=contribution_type,
                employee_share=employee_share,
                employer_share=employer_share,
                description=description,
                effective_date=effective_date,
                is_active=True,
            )
            contribution.save()

            # Redirect to list view
            return redirect("statutory_contributions_list")
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(
            request, "Unable to add contribution. Please run migrations first."
        )

    # If GET request or error, redirect to list view
    return redirect("statutory_contributions_list")


def statutory_contribution_edit(request, contribution_id):
    try:
        contribution = StatutoryContribution.objects.get(id=contribution_id)

        if request.method == "POST":
            contribution.employee_share = request.POST.get("employee_share")
            contribution.employer_share = request.POST.get("employer_share")
            contribution.description = request.POST.get("description")
            contribution.effective_date = request.POST.get("effective_date")
            contribution.is_active = request.POST.get("is_active") == "on"
            contribution.save()

            return redirect("statutory_contributions_list")

        # If GET request, just redirect to list view with modal
        return redirect("statutory_contributions_list")

    except StatutoryContribution.DoesNotExist:
        messages.error(request, "Contribution not found.")
        return redirect("statutory_contributions_list")
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(
            request, "Unable to edit contribution. Please run migrations first."
        )
        return redirect("statutory_contributions_list")


def statutory_contribution_delete(request, contribution_id):
    try:
        contribution = StatutoryContribution.objects.get(id=contribution_id)
        contribution.delete()
    except StatutoryContribution.DoesNotExist:
        messages.error(request, "Contribution not found.")
    except Exception as e:
        # If there's an error (like model doesn't exist), redirect to list view
        messages.error(
            request, "Unable to delete contribution. Please run migrations first."
        )

    return redirect("statutory_contributions_list")


def download_attendance_template(request):
    """Serve the attendance template file for download"""
    template_path = os.path.join(
        settings.BASE_DIR, "ui", "static", "ui", "templates", "attendance_template.xlsx"
    )

    if os.path.exists(template_path):
        response = FileResponse(open(template_path, "rb"))
        response["Content-Disposition"] = (
            'attachment; filename="attendance_template.xlsx"'
        )
        return response
    else:
        # If template doesn't exist, generate it first
        from django.core.management import call_command

        call_command("create_attendance_template")

        if os.path.exists(template_path):
            response = FileResponse(open(template_path, "rb"))
            response["Content-Disposition"] = (
                'attachment; filename="attendance_template.xlsx"'
            )
            return response
        else:
            return HttpResponse("Template file could not be generated.", status=500)


@csrf_exempt
def clear_attendance(request):
    """Clear all attendance records from the database"""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method is allowed"}, status=405)

    try:
        # Delete all attendance records
        deleted_count = Attendance.objects.all().delete()[0]

        # Return success message
        request.session["upload_success"] = (
            f"Successfully cleared {deleted_count} attendance records."
        )
        return redirect("attendance")
    except Exception as e:
        request.session["upload_error"] = f"Error clearing attendance records: {str(e)}"
        return redirect("attendance")


def payroll_calendar(request):
    return render(request, "ui/payroll_calendar.html", {"user": request.user})


def export_payroll_to_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
    from openpyxl.utils import get_column_letter

    """Export payroll data to Excel"""
    # Get payroll data from session
    payroll_data = request.session.get("computed_payroll", [])
    if not payroll_data:
        messages.error(request, "No payroll data found to export")
        return redirect("payroll_computations")

    # Create a new workbook and select the active worksheet
    wb = Workbook()
    ws = wb.active
    ws.title = "Payroll Summary"

    # Define styles
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(
        start_color="4F81BD", end_color="4F81BD", fill_type="solid"
    )
    border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # Add headers
    headers = [
        "Employee",
        "Basic Pay",
        "Allowances",
        "Overtime",
        "Late",
        "Gross Pay",
        "SSS",
        "PhilHealth",
        "Pag-IBIG",
        "Tax",
        "Total Deductions",
        "Net Pay",
        "Status",
    ]

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal="center")

    # Add data rows
    for row_num, item in enumerate(payroll_data, 2):
        ws.cell(row=row_num, column=1, value=item.get("employee_name", ""))
        ws.cell(
            row=row_num, column=2, value=float(item.get("basic_pay", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=3, value=float(item.get("allowances", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=4, value=float(item.get("overtime_pay", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=5, value=float(item.get("late_deduction", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=6, value=float(item.get("gross_pay", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=7, value=float(item.get("sss", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=8, value=float(item.get("philhealth", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=9, value=float(item.get("pagibig", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=10, value=float(item.get("tax", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=11, value=float(item.get("total_deductions", 0))
        ).number_format = "#,##0.00"
        ws.cell(
            row=row_num, column=12, value=float(item.get("net_pay", 0))
        ).number_format = "#,##0.00"
        ws.cell(row=row_num, column=13, value=item.get("status", ""))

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
        ws.column_dimensions[column].width = (
            adjusted_width if adjusted_width > 10 else 10
        )

    # Create response
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    filename = f"payroll_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    response["Content-Disposition"] = f"attachment; filename={filename}"

    # Save the workbook to the response
    wb.save(response)
    return response


# --- Employee List with Archive/Restore/Delete ---
def employee_list(request):
    show_archived = request.GET.get("archived", "0") == "1"

    # Get employees from EmploymentDetails with proper filtering on personnel__is_archived
    if show_archived:
        employees = (
            EmploymentDetails.objects.select_related(
                "personnel", "position", "department"
            )
            .filter(personnel__is_archived=True)
            .order_by("personnel__name")
        )
    else:
        employees = (
            EmploymentDetails.objects.select_related(
                "personnel", "position", "department"
            )
            .filter(personnel__is_archived=False)
            .order_by("personnel__name")
        )

    # Get all departments for the dropdown (needed for consistency with add_employees view)
    departments = Department.objects.all().order_by("name")

    return render(
        request,
        "ui/add_employees.html",
        {
            "employees": employees,
            "departments": departments,
            "show_archived": show_archived,
            "user": request.user,
        },
    )


@require_POST
def archive_employee(request, personnel_id):
    print(f"Archive request received for employee ID: {personnel_id}")
    try:
        # Get the employee regardless of current archive status
        personnel = Personnel.objects.get(id=personnel_id)
        print(
            f"Found employee: {personnel.name} (ID: {personnel_id}), current is_archived: {personnel.is_archived}"
        )

        # Update the archive status and save
        personnel.is_archived = True
        personnel.save(update_fields=["is_archived"])

        # Log the action
        print(f"Employee {personnel.name} (ID: {personnel_id}) has been archived.")

        response_data = {
            "success": True,
            "message": f"Successfully archived {personnel.name}.",
        }
        print(f"Returning success response: {response_data}")
        return JsonResponse(response_data)

    except Personnel.DoesNotExist as e:
        error_msg = f"Employee with ID {personnel_id} not found."
        print(error_msg)
        return JsonResponse({"success": False, "error": error_msg}, status=404)
    except Exception as e:
        import traceback

        error_msg = f"Error archiving employee: {str(e)}\n{traceback.format_exc()}"
        print(error_msg)
        return JsonResponse(
            {
                "success": False,
                "error": "An error occurred while archiving the employee. Please try again.",
            },
            status=500,
        )


def delete_employee(request, personnel_id):
    try:
        # Get the employee, must be archived to be deleted
        personnel = Personnel.objects.get(id=personnel_id, is_archived=True)
        employee_name = personnel.name

        # Delete the employee
        personnel.delete()

        # Log the action
        print(
            f"Employee {employee_name} (ID: {personnel_id}) has been permanently deleted."
        )

        return JsonResponse(
            {"success": True, "message": f"Successfully deleted {employee_name}."}
        )
    except Personnel.DoesNotExist:
        return JsonResponse(
            {"success": False, "error": "Employee not found or not archived."},
            status=404,
        )
    except Exception as e:
        error_msg = f"Error deleting employee: {str(e)}"
        print(error_msg)
        return JsonResponse({"success": False, "error": error_msg}, status=500)


# Shift Management Views
def shift_list(request):
    shifts = Shift.objects.all().order_by("name")
    return render(
        request, "ui/shift_list.html", {"shifts": shifts, "user": request.user}
    )


def shift_add(request):
    if request.method == "POST":
        name = request.POST.get("name")
        start_time = request.POST.get("start_time")
        end_time = request.POST.get("end_time")
        break_duration = request.POST.get("break_duration", 60)
        description = request.POST.get("description")

        shift = Shift(
            name=name,
            start_time=start_time,
            end_time=end_time,
            break_duration=break_duration,
            description=description,
        )
        shift.save()

        messages.success(request, f'Shift "{name}" added successfully.')
        return redirect("shift_list")

    return redirect("shift_list")


def shift_edit(request, shift_id):
    try:
        shift = Shift.objects.get(id=shift_id)

        if request.method == "POST":
            shift.name = request.POST.get("name")
            shift.start_time = request.POST.get("start_time")
            shift.end_time = request.POST.get("end_time")
            shift.break_duration = request.POST.get("break_duration", 60)
            shift.description = request.POST.get("description")
            shift.save()

            # Update all departments using this shift for backward compatibility
            departments = Department.objects.filter(shift=shift)
            for dept in departments:
                dept.shift_start = shift.start_time
                dept.shift_end = shift.end_time
                dept.save()

            messages.success(request, f'Shift "{shift.name}" updated successfully.')
            return redirect("shift_list")

        # If GET request, return shift details as JSON
        return JsonResponse(
            {
                "id": shift.id,
                "name": shift.name,
                "start_time": shift.start_time.strftime("%H:%M"),
                "end_time": shift.end_time.strftime("%H:%M"),
                "break_duration": shift.break_duration,
                "description": shift.description,
            }
        )

    except Shift.DoesNotExist:
        if request.method == "GET":
            return JsonResponse({"error": "Shift not found"}, status=404)
        messages.error(request, "Shift not found.")
        return redirect("shift_list")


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
        messages.error(request, "Shift not found.")

    return redirect("shift_list")


def file_maintenance_dashboard(request):
    return render(request, "ui/file_maintenance_dashboard.html", {"user": request.user})


# Department Maintenance Views
def department_list(request):
    departments = Department.objects.all().order_by("name")
    employees = Personnel.objects.all().order_by("name")
    shifts = Shift.objects.all().order_by("name")
    return render(
        request,
        "ui/department_list.html",
        {
            "departments": departments,
            "employees": employees,
            "shifts": shifts,
            "user": request.user,
        },
    )


def department_add(request):
    if request.method == "POST":
        name = request.POST.get("name")
        department_head_id = request.POST.get("department_head")
        shift_id = request.POST.get("shift")
        payroll_frequency = request.POST.get("payroll_frequency")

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
        return redirect("department_list")

    return redirect("department_list")


def department_edit(request, dept_id):
    try:
        department = Department.objects.get(id=dept_id)

        if request.method == "POST":
            name = request.POST.get("name")
            department_head_id = request.POST.get("department_head")
            shift_id = request.POST.get("shift")
            payroll_frequency = request.POST.get("payroll_frequency")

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
            return redirect("department_list")
    except Department.DoesNotExist:
        messages.error(request, "Department not found.")

    return redirect("department_list")


def department_delete(request, dept_id):
    try:
        department = Department.objects.get(id=dept_id)
        name = department.name
        department.delete()
        messages.success(request, f'Department "{name}" deleted successfully.')
    except Department.DoesNotExist:
        messages.error(request, "Department not found.")

    return redirect("department_list")


# Employee Maintenance Views
def employee_maintenance(request):
    # Get all employees with pagination
    employees_list = Personnel.objects.all().order_by("name")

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
    page = request.GET.get("page")

    try:
        employees = paginator.page(page)
    except PageNotAnInteger:
        # If page is not an integer, deliver first page
        employees = paginator.page(1)
    except EmptyPage:
        # If page is out of range, deliver last page of results
        employees = paginator.page(paginator.num_pages)

    # Get data needed for modals
    departments = Department.objects.all().order_by("name")
    positions = Position.objects.all().order_by("position_name")
    shifts = Shift.objects.all().order_by("name")

    # Get reference table values
    basic_salary_rate = ReferenceTable.get_current_basic_salary_rate()
    minimum_wage = ReferenceTable.get_current_minimum_wage()

    context = {
        "employees": employees,
        "departments": departments,
        "positions": positions,
        "shifts": shifts,
        "basic_salary_rate": basic_salary_rate,
        "minimum_wage": minimum_wage,
        "user": request.user,
    }

    return render(request, "ui/employee_maintenance.html", context)


def employee_add(request):
    if request.method == "POST":
        # Get form data
        name = request.POST.get("name")
        employee_id = request.POST.get("employee_id")
        birthdate = request.POST.get("birthdate")
        birth_place = request.POST.get("birth_place")
        present_address = request.POST.get("present_address")
        provincial_address = request.POST.get("provincial_address")
        marital_status = request.POST.get("marital_status")
        spouse_name = request.POST.get("spouse_name")

        # Employment details
        department_id = request.POST.get("department")
        position_id = request.POST.get("position")
        status = request.POST.get("status")
        date_hired = request.POST.get("date_hired")
        latest_evaluation = request.POST.get("latest_evaluation")
        basic_salary = request.POST.get("basic_salary")
        shift_id = request.POST.get("shift")
        biometrics_id = request.POST.get("biometrics_id")

        # Validate salary against minimum wage
        if basic_salary:
            try:
                salary_decimal = Decimal(basic_salary)
                minimum_wage = ReferenceTable.get_current_minimum_wage()
                if salary_decimal < minimum_wage:
                    messages.error(
                        request,
                        f"Salary rate (₱{salary_decimal}) is below the minimum wage of ₱{minimum_wage}/day.",
                    )
                    return redirect("employee_maintenance")
            except (ValueError, TypeError):
                messages.error(request, "Invalid salary amount.")
                return redirect("employee_maintenance")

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
            messages.error(request, "Employee name is required.")
            return redirect("employee_add")

        if not basic_salary:
            messages.error(request, "Salary rate is required.")
            return redirect("employee_add")

        # Auto-generate employee ID if not provided
        # New format: [Department]-[Designation]-[DateHired]-[Sequential]
        # Example: IT-SD-250708-001
        if not employee_id:
            try:
                department = (
                    Department.objects.get(id=department_id) if department_id else None
                )
                position = Position.objects.get(id=position_id) if position_id else None

                if department and position:
                    # 1. Department Code (abbreviation)
                    dept_code = generate_department_code(department.name)

                    # 2. Designation Code (position abbreviation)
                    designation_code = generate_position_code(position.position_name)

                    # 3. Date Hired (YYMMDD format)
                    if date_hired:
                        hired_date = datetime.datetime.strptime(
                            date_hired, "%Y-%m-%d"
                        ).date()
                        date_code = hired_date.strftime("%y%m%d")
                    else:
                        # Use current date if date_hired not provided
                        date_code = timezone.now().strftime("%y%m%d")

                    # 4. Sequential number (count employees with same dept-designation-date)
                    prefix = f"{dept_code}-{designation_code}-{date_code}"
                    existing = Personnel.objects.filter(
                        employee_id__startswith=prefix
                    ).count()
                    sequence = f"{existing + 1:03d}"

                    employee_id = f"{prefix}-{sequence}"
                else:
                    # Fallback to generic ID
                    date_code = timezone.now().strftime("%y%m%d")
                    prefix = f"EMP-GEN-{date_code}"
                    existing = Personnel.objects.filter(
                        employee_id__startswith=prefix
                    ).count()
                    sequence = f"{existing + 1:03d}"
                    employee_id = f"{prefix}-{sequence}"

            except (Department.DoesNotExist, Position.DoesNotExist):
                # Fallback to generic ID
                date_code = timezone.now().strftime("%y%m%d")
                prefix = f"EMP-GEN-{date_code}"
                existing = Personnel.objects.filter(
                    employee_id__startswith=prefix
                ).count()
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
            spouse_name=spouse_name,
        )
        personnel.save()

        # Create EmploymentDetails record
        try:
            department = (
                Department.objects.get(id=department_id) if department_id else None
            )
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
            shift=shift,
        )
        employment_details.save()

        # Create system account for the new employee
        system_account = create_employee_system_account(personnel)
        if system_account:
            messages.success(
                request,
                f'Employee "{name}" added successfully with ID: {employee_id}. System account created with username: {system_account.username}',
            )
        else:
            messages.success(
                request,
                f'Employee "{name}" added successfully with ID: {employee_id}. Note: System account creation failed - please create manually.',
            )

        return redirect("employee_maintenance")

    # GET request - show form
    departments = Department.objects.all().order_by("name")
    positions = Position.objects.all().order_by("position_name")
    shifts = Shift.objects.all().order_by("name")

    context = {
        "departments": departments,
        "positions": positions,
        "shifts": shifts,
        "user": request.user,
    }

    return render(request, "ui/employee_form.html", context)


def employee_edit(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
    except Personnel.DoesNotExist:
        messages.error(request, "Employee not found.")
        return redirect("employee_maintenance")

    try:
        employment_details = EmploymentDetails.objects.get(personnel=employee)
    except EmploymentDetails.DoesNotExist:
        employment_details = None

    if request.method == "POST":
        # Get form data
        name = request.POST.get("name")
        employee_id_new = request.POST.get("employee_id")  # Allow editing employee ID
        birthdate = request.POST.get("birthdate")
        birth_place = request.POST.get("birth_place")
        present_address = request.POST.get("present_address")
        provincial_address = request.POST.get("provincial_address")
        marital_status = request.POST.get("marital_status")
        spouse_name = request.POST.get("spouse_name")

        # Employment details
        department_id = request.POST.get("department")
        position_id = request.POST.get("position")
        status = request.POST.get("status")
        date_hired = request.POST.get("date_hired")
        latest_evaluation = request.POST.get("latest_evaluation")
        basic_salary = request.POST.get("basic_salary")
        shift_id = request.POST.get("shift")
        biometrics_id = request.POST.get("biometrics_id")

        # Validate required fields
        if not name:
            messages.error(request, "Employee name is required.")
            return redirect("employee_edit", employee_id=employee_id)

        if not basic_salary:
            messages.error(request, "Salary rate is required.")
            return redirect("employee_edit", employee_id=employee_id)

        # Validate salary against minimum wage
        try:
            salary_decimal = Decimal(basic_salary)
            minimum_wage = ReferenceTable.get_current_minimum_wage()
            if salary_decimal < minimum_wage:
                messages.error(
                    request,
                    f"Salary rate (₱{salary_decimal}) is below the minimum wage of ₱{minimum_wage}/day.",
                )
                return redirect("employee_edit", employee_id=employee_id)
        except (ValueError, TypeError):
            messages.error(request, "Invalid salary amount.")
            return redirect("employee_edit", employee_id=employee_id)

        # Update Personnel record
        employee.name = name
        # Auto-generate employee ID if blank or empty (edit mode)
        # New format: [Department]-[Designation]-[DateHired]-[Sequential]
        if not employee_id_new or not employee_id_new.strip():
            try:
                department = (
                    Department.objects.get(id=department_id) if department_id else None
                )
                position = Position.objects.get(id=position_id) if position_id else None

                if department and position:
                    # 1. Department Code (abbreviation)
                    dept_code = generate_department_code(department.name)

                    # 2. Designation Code (position abbreviation)
                    designation_code = generate_position_code(position.position_name)

                    # 3. Date Hired (YYMMDD format) - use employee's existing date_hired
                    employment_details = EmploymentDetails.objects.filter(
                        personnel=employee
                    ).first()
                    if employment_details and employment_details.date_hired:
                        date_code = employment_details.date_hired.strftime("%y%m%d")
                    elif date_hired:
                        hired_date = datetime.datetime.strptime(
                            date_hired, "%Y-%m-%d"
                        ).date()
                        date_code = hired_date.strftime("%y%m%d")
                    else:
                        # Use current date as fallback
                        date_code = timezone.now().strftime("%y%m%d")

                    # 4. Sequential number (count employees with same dept-designation-date)
                    prefix = f"{dept_code}-{designation_code}-{date_code}"
                    existing = (
                        Personnel.objects.filter(employee_id__startswith=prefix)
                        .exclude(id=employee.id)
                        .count()
                    )
                    sequence = f"{existing + 1:03d}"

                    employee.employee_id = f"{prefix}-{sequence}"
                else:
                    # Fallback to generic ID
                    date_code = timezone.now().strftime("%y%m%d")
                    prefix = f"EMP-GEN-{date_code}"
                    existing = (
                        Personnel.objects.filter(employee_id__startswith=prefix)
                        .exclude(id=employee.id)
                        .count()
                    )
                    sequence = f"{existing + 1:03d}"
                    employee.employee_id = f"{prefix}-{sequence}"

            except (Department.DoesNotExist, Position.DoesNotExist):
                # Fallback to generic ID
                date_code = timezone.now().strftime("%y%m%d")
                prefix = f"EMP-GEN-{date_code}"
                existing = (
                    Personnel.objects.filter(employee_id__startswith=prefix)
                    .exclude(id=employee.id)
                    .count()
                )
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
            department = (
                Department.objects.get(id=department_id) if department_id else None
            )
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
            employment_details.latest_evaluation = (
                latest_evaluation if latest_evaluation else None
            )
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
                shift=shift,
            )
            employment_details.save()

        messages.success(request, f'Employee "{name}" updated successfully.')
        return redirect("employee_maintenance")

    # GET request - show form with data
    departments = Department.objects.all().order_by("name")
    positions = Position.objects.all().order_by("position_name")
    shifts = Shift.objects.all().order_by("name")

    context = {
        "employee": employee,
        "employment_details": employment_details,
        "departments": departments,
        "positions": positions,
        "shifts": shifts,
        "user": request.user,
    }

    return render(request, "ui/employee_form.html", context)


def employee_view(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
    except Personnel.DoesNotExist:
        messages.error(request, "Employee not found.")
        return redirect("employee_maintenance")

    try:
        employment_details = EmploymentDetails.objects.get(personnel=employee)
    except EmploymentDetails.DoesNotExist:
        employment_details = None

    context = {
        "employee": employee,
        "employment_details": employment_details,
        "user": request.user,
    }

    return render(request, "ui/employee_view.html", context)


# Reference Tables Management Views
@login_required
def reference_tables_list(request):
    """Display all reference table values"""
    reference_tables = ReferenceTable.objects.filter(is_active=True).order_by(
        "reference_type"
    )

    context = {"reference_tables": reference_tables, "user": request.user}

    return render(request, "ui/reference_tables.html", context)


@login_required
def reference_table_edit(request, ref_id):
    """Edit a reference table value"""
    reference_table = get_object_or_404(ReferenceTable, id=ref_id)

    if request.method == "POST":
        try:
            value = request.POST.get("value")
            description = request.POST.get("description")
            effective_date = request.POST.get("effective_date")

            if not value or not effective_date:
                messages.error(request, "Value and effective date are required.")
                return redirect("reference_tables_list")

            # Update the reference table
            reference_table.value = value
            reference_table.description = description
            reference_table.effective_date = effective_date
            reference_table.updated_by = request.user
            reference_table.save()

            messages.success(
                request,
                f"{reference_table.get_reference_type_display()} updated successfully.",
            )
            return redirect("reference_tables_list")

        except Exception as e:
            messages.error(request, f"Error updating reference table: {str(e)}")
            return redirect("reference_tables_list")

    context = {"reference_table": reference_table, "user": request.user}

    return render(request, "ui/reference_table_edit.html", context)


def employee_delete(request, employee_id):
    try:
        employee = Personnel.objects.get(id=employee_id)
        name = employee.name
        employee.delete()  # This will cascade delete related records
        messages.success(request, f'Employee "{name}" deleted successfully.')
    except Personnel.DoesNotExist:
        messages.error(request, "Employee not found.")

    return redirect("employee_maintenance")


# Position Management Views
def position_list(request):
    positions = Position.objects.all().order_by("position_name")
    departments = Department.objects.all().order_by("name")
    return render(
        request,
        "ui/position_list.html",
        {"positions": positions, "departments": departments, "user": request.user},
    )


def position_add(request):
    if request.method == "POST":
        position_name = request.POST.get("position_name")
        description = request.POST.get("description")
        department_id = request.POST.get("department")

        # Get department if specified
        department = None
        if department_id:
            try:
                department = Department.objects.get(id=department_id)
            except Department.DoesNotExist:
                pass

        position = Position(
            position_name=position_name, description=description, department=department
        )
        position.save()

        messages.success(request, f'Position "{position_name}" added successfully.')
        return redirect("position_list")

    return redirect("position_list")


def position_edit(request, position_id):
    try:
        position = Position.objects.get(id=position_id)
    except Position.DoesNotExist:
        messages.error(request, "Position not found.")
        return redirect("position_list")

    if request.method == "POST":
        position_name = request.POST.get("position_name")
        description = request.POST.get("description")
        department_id = request.POST.get("department")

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
        return redirect("position_list")

    return redirect("position_list")


def position_delete(request, position_id):
    try:
        position = Position.objects.get(id=position_id)
        name = position.position_name

        # Check if position is in use by any employees
        if EmploymentDetails.objects.filter(position=position).exists():
            messages.error(
                request,
                f'Cannot delete position "{name}" because it is assigned to employees.',
            )
            return redirect("position_list")

        position.delete()
        messages.success(request, f'Position "{name}" deleted successfully.')
    except Position.DoesNotExist:
        messages.error(request, "Position not found.")

    return redirect("position_list")


@login_required
def get_employee_data(request, employee_id):
    """
    API endpoint to get employee data for editing.
    Returns a JSON response with all employee information.
    """
    try:
        personnel = get_object_or_404(Personnel, id=employee_id)

        # Get employment details
        try:
            employment_details = EmploymentDetails.objects.get(personnel=personnel)
        except EmploymentDetails.DoesNotExist:
            employment_details = None

        # Get identification details
        try:
            identification = Identification.objects.get(personnel=personnel)
        except Identification.DoesNotExist:
            identification = None

        # Determine name parts safely
        first_name = ""
        middle_name = ""
        last_name = ""

        # Prefer values from linked system account if available
        try:
            if hasattr(personnel, "system_account") and personnel.system_account:
                first_name = personnel.system_account.first_name or ""
                middle_name = personnel.system_account.middle_name or ""
                last_name = personnel.system_account.last_name or ""
        except Exception:
            pass

        # Fallback to parsing the combined name only if needed
        if not (first_name or middle_name or last_name):
            full_name = (personnel.name or "").strip()
            name_parts = full_name.split()
            if len(name_parts) >= 2:
                # Assume first token is first name and the rest is last name to allow multi-word last names
                first_name = name_parts[0]
                last_name = " ".join(name_parts[1:])
                middle_name = ""
            elif len(name_parts) == 1:
                first_name = name_parts[0]
                last_name = ""

        # Prepare response data
        data = {
            "id": personnel.id,
            "first_name": first_name,
            "middle_name": middle_name,
            "last_name": last_name,
            "birthdate": personnel.birthdate.isoformat() if personnel.birthdate else "",
            "birth_place": personnel.birth_place or "",
            "present_address": personnel.present_address or "",
            "provincial_address": personnel.provincial_address or "",
            "marital_status": personnel.marital_status or "",
            "spouse_name": personnel.spouse_name or "",
            "contact_number": personnel.contact_number or "",
            "emergency_contact_name": personnel.emergency_contact_name or "",
            "emergency_contact_number": personnel.emergency_contact_number or "",
        }

        # Add employment details if available
        if employment_details:
            data.update(
                {
                    "department_id": employment_details.department.id
                    if employment_details.department
                    else "",
                    "department_name": employment_details.department.name
                    if employment_details.department
                    else "",
                    "position_id": employment_details.position.id
                    if employment_details.position
                    else "",
                    "position_name": employment_details.position.position_name
                    if employment_details.position
                    else "",
                    "date_hired": employment_details.date_hired.isoformat()
                    if employment_details.date_hired
                    else "",
                    "latest_evaluation": employment_details.latest_evaluation.isoformat()
                    if employment_details.latest_evaluation
                    else "",
                    "basic_salary": str(employment_details.basic_salary)
                    if employment_details.basic_salary
                    else "",
                    "shift_id": employment_details.shift.id
                    if employment_details.shift
                    else "",
                    "shift_name": f"{employment_details.shift.name} ({employment_details.shift.start_time.strftime('%I:%M %p')} - {employment_details.shift.end_time.strftime('%I:%M %p')})"
                    if employment_details.shift
                    else "",
                    "biometrics_id": employment_details.biometrics_id or "",
                    "status": employment_details.status or "",
                }
            )

        # Add identification details if available
        if identification:
            data.update(
                {
                    "sss_number": identification.sss or "",
                    "philhealth": identification.philhealth or "",
                    "pag_ibig": identification.pag_ibig or "",
                    "tin": identification.tin or "",
                }
            )

        # Add fingerprint status
        data["has_fingerprint"] = personnel.has_fingerprint()

        return JsonResponse(data)

    except Personnel.DoesNotExist:
        return JsonResponse({"error": "Employee not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@require_POST
def update_employee_data(request, employee_id):
    """
    API endpoint to update employee data.
    Handles the form submission from the edit modal.
    """
    try:
        personnel = get_object_or_404(Personnel, id=employee_id)

        # Get form data - handle separate name fields
        first_name = request.POST.get("first_name", "").strip()
        middle_name = request.POST.get("middle_name", "").strip()
        last_name = request.POST.get("last_name", "").strip()

        # Combine names into full name
        name_parts = [first_name]
        if middle_name:
            name_parts.append(middle_name)
        name_parts.append(last_name)
        name = " ".join(name_parts)

        # Also check if 'name' field was sent (for backward compatibility)
        if not name.strip():
            name = request.POST.get("name", "").strip()

        birthdate = request.POST.get("birthdate")
        birth_place = request.POST.get("birth_place", "").strip()
        present_address = request.POST.get("present_address", "").strip()
        provincial_address = request.POST.get("provincial_address", "").strip()
        marital_status = request.POST.get("marital_status")
        spouse_name = request.POST.get("spouse_name", "").strip()

        # Contact information
        contact_number = request.POST.get("contact_number", "").strip()
        emergency_contact_name = request.POST.get("emergency_contact_name", "").strip()
        emergency_contact_number = request.POST.get(
            "emergency_contact_number", ""
        ).strip()

        # Employment details
        department_id = request.POST.get("department")
        position_id = request.POST.get("position")
        date_hired = request.POST.get("date_hired")
        latest_evaluation = request.POST.get("latest_evaluation")
        basic_salary = request.POST.get("basic_salary")
        shift_id = request.POST.get("shift")
        biometrics_id = request.POST.get("biometrics_id", "").strip()
        status = request.POST.get("status", "").strip()

        # Debug logging
        print(f"DEBUG: Received status value: '{status}'")
        print(f"DEBUG: All POST data: {dict(request.POST)}")

        # Government IDs
        sss_number = request.POST.get("sss_number", "").strip()
        philhealth = request.POST.get("philhealth", "").strip()
        pag_ibig = request.POST.get("pag_ibig", "").strip()
        tin = request.POST.get("tin", "").strip()

        # Basic validation
        if not first_name or not last_name:
            return JsonResponse(
                {
                    "success": False,
                    "status": "error",
                    "message": "First name and last name are required.",
                    "error": "First name and last name are required.",
                }
            )

        # Validate status if provided
        if status and status not in ["Probationary", "Contractual", "Regular"]:
            return JsonResponse(
                {
                    "success": False,
                    "status": "error",
                    "message": f"Invalid status: {status}. Must be Probationary, Contractual, or Regular.",
                    "error": f"Invalid status: {status}. Must be Probationary, Contractual, or Regular.",
                }
            )

        # Update Personnel record
        personnel.name = name
        personnel.birthdate = (
            datetime.strptime(birthdate, "%Y-%m-%d").date() if birthdate else None
        )
        personnel.birth_place = birth_place
        personnel.present_address = present_address
        personnel.provincial_address = provincial_address
        personnel.marital_status = marital_status
        personnel.spouse_name = spouse_name if marital_status == "Married" else None
        personnel.contact_number = contact_number
        personnel.emergency_contact_name = emergency_contact_name
        personnel.emergency_contact_number = emergency_contact_number
        personnel.save()

        # Also update the linked system account's discrete name fields if present
        try:
            if hasattr(personnel, "system_account") and personnel.system_account:
                account = personnel.system_account
                account.first_name = first_name
                account.middle_name = middle_name
                account.last_name = last_name
                account.save()
        except Exception:
            # Non-fatal: continue even if system account update fails
            pass

        # Update or create EmploymentDetails record
        try:
            employment_details = EmploymentDetails.objects.get(personnel=personnel)
        except EmploymentDetails.DoesNotExist:
            employment_details = EmploymentDetails(personnel=personnel)

        try:
            department = (
                Department.objects.get(id=department_id) if department_id else None
            )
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

        employment_details.department = department
        employment_details.position = position
        employment_details.date_hired = (
            datetime.strptime(date_hired, "%Y-%m-%d").date() if date_hired else None
        )
        employment_details.latest_evaluation = (
            datetime.strptime(latest_evaluation, "%Y-%m-%d").date()
            if latest_evaluation
            else None
        )
        employment_details.basic_salary = float(basic_salary) if basic_salary else 0.00
        employment_details.biometrics_id = biometrics_id
        employment_details.shift = shift
        employment_details.status = status
        employment_details.save()

        # Debug logging
        print(f"DEBUG: Updated employee {name} with status: {status}")

        # Update or create Identification record
        try:
            identification = Identification.objects.get(personnel=personnel)
        except Identification.DoesNotExist:
            identification = Identification(personnel=personnel)

        identification.sss = sss_number
        identification.philhealth = philhealth
        identification.pag_ibig = pag_ibig
        identification.tin = tin
        identification.save()

        return JsonResponse(
            {
                "success": True,
                "status": "success",
                "message": f'Employee "{name}" updated successfully',
            }
        )

    except Exception as e:
        print(f"DEBUG: Exception occurred: {str(e)}")
        print(f"DEBUG: Exception type: {type(e)}")
        import traceback

        print(f"DEBUG: Traceback: {traceback.format_exc()}")
        return JsonResponse(
            {
                "success": False,
                "status": "error",
                "message": f"An error occurred: {str(e)}",
                "error": str(e),
            }
        )


@login_required
def get_statutory_reports_api(request):
    """API endpoint for statutory contribution reports"""
    if request.user.role not in ["admin", "hr"]:
        return JsonResponse({"error": "Access denied"}, status=403)

    try:
        month = int(request.GET.get("month", 1))
        year = int(request.GET.get("year", timezone.now().year))

        # Calculate date range for the month
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)

        # Get payroll records for the period
        payroll_records = (
            Payroll.objects.filter(
                period_start__gte=start_date,
                period_end__lte=end_date,
                status__in=["computed", "finalized", "processed"],
            )
            .select_related("employee")
            .order_by("employee__name")
        )

        # Generate SSS Report
        sss_report = []
        for payroll in payroll_records:
            # Get SSS number from employee identification
            sss_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="SSS"
                ).first()
                if identification:
                    sss_number = identification.id_number
            except:
                pass

            # Calculate SSS bracket and contributions
            monthly_salary = float(payroll.gross_pay)
            salary_bracket = get_sss_salary_bracket(monthly_salary)
            employee_share = float(payroll.sss_contribution)
            employer_share = employee_share  # Employer matches employee contribution

            sss_report.append(
                {
                    "employee_name": payroll.employee.name,
                    "sss_number": sss_number,
                    "monthly_salary": f"{monthly_salary:,.2f}",
                    "salary_bracket": salary_bracket,
                    "employee_share": f"{employee_share:,.2f}",
                    "employer_share": f"{employer_share:,.2f}",
                    "total_contribution": f"{(employee_share + employer_share):,.2f}",
                }
            )

        # Generate PhilHealth Report
        philhealth_report = []
        for payroll in payroll_records:
            # Get PhilHealth number
            philhealth_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="PhilHealth"
                ).first()
                if identification:
                    philhealth_number = identification.id_number
            except:
                pass

            monthly_salary = float(payroll.gross_pay)
            employee_share = float(payroll.philhealth_contribution)
            employer_share = employee_share  # 2.5% each

            philhealth_report.append(
                {
                    "employee_name": payroll.employee.name,
                    "philhealth_number": philhealth_number,
                    "monthly_salary": f"{monthly_salary:,.2f}",
                    "employee_share": f"{employee_share:,.2f}",
                    "employer_share": f"{employer_share:,.2f}",
                    "total_contribution": f"{(employee_share + employer_share):,.2f}",
                }
            )

        # Generate Pag-IBIG Report
        pagibig_report = []
        for payroll in payroll_records:
            # Get Pag-IBIG number
            pagibig_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="Pag-IBIG"
                ).first()
                if identification:
                    pagibig_number = identification.id_number
            except:
                pass

            employee_share = float(payroll.pagibig_contribution)
            employer_share = employee_share  # Fixed ₱100 each

            pagibig_report.append(
                {
                    "employee_name": payroll.employee.name,
                    "pagibig_number": pagibig_number,
                    "employee_share": f"{employee_share:,.2f}",
                    "employer_share": f"{employer_share:,.2f}",
                    "total_contribution": f"{(employee_share + employer_share):,.2f}",
                }
            )

        return JsonResponse(
            {
                "sss_report": sss_report,
                "philhealth_report": philhealth_report,
                "pagibig_report": pagibig_report,
            }
        )

    except Exception as e:
        import logging

        logging.error(f"Error in get_statutory_reports_api: {e}")
        return JsonResponse(
            {"error": "An error occurred while generating statutory reports"},
            status=500,
        )


def get_sss_salary_bracket(monthly_salary):
    """Get SSS salary bracket based on monthly salary"""
    # SSS contribution table brackets (simplified)
    if monthly_salary <= 3250:
        return "₱3,250 and below"
    elif monthly_salary <= 3750:
        return "₱3,250 - ₱3,750"
    elif monthly_salary <= 4250:
        return "₱3,750 - ₱4,250"
    elif monthly_salary <= 4750:
        return "₱4,250 - ₱4,750"
    elif monthly_salary <= 5250:
        return "₱4,750 - ₱5,250"
    elif monthly_salary <= 5750:
        return "₱5,250 - ₱5,750"
    elif monthly_salary <= 6250:
        return "₱5,750 - ₱6,250"
    elif monthly_salary <= 6750:
        return "₱6,250 - ₱6,750"
    elif monthly_salary <= 7250:
        return "₱6,750 - ₱7,250"
    elif monthly_salary <= 7750:
        return "₱7,250 - ₱7,750"
    elif monthly_salary <= 8250:
        return "₱7,750 - ₱8,250"
    elif monthly_salary <= 8750:
        return "₱8,250 - ₱8,750"
    elif monthly_salary <= 9250:
        return "₱8,750 - ₱9,250"
    elif monthly_salary <= 9750:
        return "₱9,250 - ₱9,750"
    elif monthly_salary <= 10250:
        return "₱9,750 - ₱10,250"
    elif monthly_salary <= 10750:
        return "₱10,250 - ₱10,750"
    elif monthly_salary <= 11250:
        return "₱10,750 - ₱11,250"
    elif monthly_salary <= 11750:
        return "₱11,250 - ₱11,750"
    elif monthly_salary <= 12250:
        return "₱11,750 - ₱12,250"
    elif monthly_salary <= 12750:
        return "₱12,250 - ₱12,750"
    elif monthly_salary <= 13250:
        return "₱12,750 - ₱13,250"
    elif monthly_salary <= 13750:
        return "₱13,250 - ₱13,750"
    elif monthly_salary <= 14250:
        return "₱13,750 - ₱14,250"
    elif monthly_salary <= 14750:
        return "₱14,250 - ₱14,750"
    elif monthly_salary <= 15250:
        return "₱14,750 - ₱15,250"
    elif monthly_salary <= 15750:
        return "₱15,250 - ₱15,750"
    elif monthly_salary <= 16250:
        return "₱15,750 - ₱16,250"
    elif monthly_salary <= 16750:
        return "₱16,250 - ₱16,750"
    elif monthly_salary <= 17250:
        return "₱16,750 - ₱17,250"
    elif monthly_salary <= 17750:
        return "₱17,250 - ₱17,750"
    elif monthly_salary <= 18250:
        return "₱17,750 - ₱18,250"
    elif monthly_salary <= 18750:
        return "₱18,250 - ₱18,750"
    elif monthly_salary <= 19250:
        return "₱18,750 - ₱19,250"
    elif monthly_salary <= 19750:
        return "₱19,250 - ₱19,750"
    elif monthly_salary <= 20000:
        return "₱19,750 - ₱20,000"
    else:
        return "₱20,000 and above"


@login_required
def export_statutory_report(request):
    """Export statutory reports in CSV or PDF format"""
    if request.user.role not in ["admin", "hr"]:
        return JsonResponse({"error": "Access denied"}, status=403)

    try:
        report_type = request.GET.get("type")  # sss, philhealth, pagibig
        format_type = request.GET.get("format")  # csv, pdf
        month = int(request.GET.get("month", 1))
        year = int(request.GET.get("year", timezone.now().year))

        if not report_type or not format_type:
            return JsonResponse({"error": "Missing report type or format"}, status=400)

        # Calculate date range for the month
        start_date = datetime(year, month, 1).date()
        if month == 12:
            end_date = datetime(year + 1, 1, 1).date() - timedelta(days=1)
        else:
            end_date = datetime(year, month + 1, 1).date() - timedelta(days=1)

        # Get payroll records for the period
        payroll_records = (
            Payroll.objects.filter(
                period_start__gte=start_date,
                period_end__lte=end_date,
                status__in=["computed", "finalized", "processed"],
            )
            .select_related("employee")
            .order_by("employee__name")
        )

        if format_type == "csv":
            return export_statutory_csv(payroll_records, report_type, month, year)
        elif format_type == "pdf":
            return export_statutory_pdf(payroll_records, report_type, month, year)
        else:
            return JsonResponse({"error": "Invalid format type"}, status=400)

    except Exception as e:
        import logging

        logging.error(f"Error in export_statutory_report: {e}")
        return JsonResponse(
            {"error": "An error occurred while exporting the report"}, status=500
        )


def export_statutory_csv(payroll_records, report_type, month, year):
    """Export statutory report as CSV"""
    import csv
    from django.http import HttpResponse

    # Create the HttpResponse object with CSV header
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="{report_type}_report_{year}_{month:02d}.csv"'
    )

    writer = csv.writer(response)

    if report_type == "sss":
        # SSS CSV headers
        writer.writerow(
            [
                "Employee Name",
                "SSS Number",
                "Monthly Salary",
                "Salary Bracket",
                "Employee Share",
                "Employer Share",
                "Total Contribution",
            ]
        )

        for payroll in payroll_records:
            sss_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="SSS"
                ).first()
                if identification:
                    sss_number = identification.id_number
            except:
                pass

            monthly_salary = float(payroll.gross_pay)
            salary_bracket = get_sss_salary_bracket(monthly_salary)
            employee_share = float(payroll.sss_contribution)
            employer_share = employee_share

            writer.writerow(
                [
                    payroll.employee.name,
                    sss_number,
                    f"{monthly_salary:,.2f}",
                    salary_bracket,
                    f"{employee_share:,.2f}",
                    f"{employer_share:,.2f}",
                    f"{(employee_share + employer_share):,.2f}",
                ]
            )

    elif report_type == "philhealth":
        # PhilHealth CSV headers
        writer.writerow(
            [
                "Employee Name",
                "PhilHealth Number",
                "Monthly Salary",
                "Employee Share (2.5%)",
                "Employer Share (2.5%)",
                "Total Contribution",
            ]
        )

        for payroll in payroll_records:
            philhealth_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="PhilHealth"
                ).first()
                if identification:
                    philhealth_number = identification.id_number
            except:
                pass

            monthly_salary = float(payroll.gross_pay)
            employee_share = float(payroll.philhealth_contribution)
            employer_share = employee_share

            writer.writerow(
                [
                    payroll.employee.name,
                    philhealth_number,
                    f"{monthly_salary:,.2f}",
                    f"{employee_share:,.2f}",
                    f"{employer_share:,.2f}",
                    f"{(employee_share + employer_share):,.2f}",
                ]
            )

    elif report_type == "pagibig":
        # Pag-IBIG CSV headers
        writer.writerow(
            [
                "Employee Name",
                "Pag-IBIG Number",
                "Employee Share",
                "Employer Share",
                "Total Contribution",
            ]
        )

        for payroll in payroll_records:
            pagibig_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="Pag-IBIG"
                ).first()
                if identification:
                    pagibig_number = identification.id_number
            except:
                pass

            employee_share = float(payroll.pagibig_contribution)
            employer_share = employee_share

            writer.writerow(
                [
                    payroll.employee.name,
                    pagibig_number,
                    f"{employee_share:,.2f}",
                    f"{employer_share:,.2f}",
                    f"{(employee_share + employer_share):,.2f}",
                ]
            )

    return response


def export_statutory_pdf(payroll_records, report_type, month, year):
    """Export statutory report as PDF"""
    from django.http import HttpResponse
    from django.template.loader import get_template

    # For now, return a simple HTML response that can be printed as PDF
    # In production, you might want to use libraries like WeasyPrint or ReportLab

    month_names = [
        "",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]

    context = {
        "report_type": report_type.upper(),
        "month_name": month_names[month],
        "year": year,
        "payroll_records": payroll_records,
        "company_name": "Quality Corrugated Box Manufacturing Corporation",
    }

    # Create HTML content for PDF
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>{report_type.upper()} Report - {month_names[month]} {year}</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            .header {{ text-align: center; margin-bottom: 30px; }}
            .company-name {{ font-size: 18px; font-weight: bold; }}
            .report-title {{ font-size: 16px; margin-top: 10px; }}
            table {{ width: 100%; border-collapse: collapse; margin-top: 20px; }}
            th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
            th {{ background-color: #f2f2f2; font-weight: bold; }}
            .text-right {{ text-align: right; }}
            .footer {{ margin-top: 30px; font-size: 12px; color: #666; }}
        </style>
    </head>
    <body>
        <div class="header">
            <div class="company-name">{context["company_name"]}</div>
            <div class="report-title">{context["report_type"]} Contribution Report - {context["month_name"]} {context["year"]}</div>
        </div>

        <table>
    """

    if report_type == "sss":
        html_content += """
            <thead>
                <tr>
                    <th>Employee Name</th>
                    <th>SSS Number</th>
                    <th>Monthly Salary</th>
                    <th>Salary Bracket</th>
                    <th>Employee Share</th>
                    <th>Employer Share</th>
                    <th>Total Contribution</th>
                </tr>
            </thead>
            <tbody>
        """

        for payroll in payroll_records:
            sss_number = "N/A"
            try:
                identification = payroll.employee.identification_set.filter(
                    id_type="SSS"
                ).first()
                if identification:
                    sss_number = identification.id_number
            except:
                pass

            monthly_salary = float(payroll.gross_pay)
            salary_bracket = get_sss_salary_bracket(monthly_salary)
            employee_share = float(payroll.sss_contribution)
            employer_share = employee_share

            html_content += f"""
                <tr>
                    <td>{payroll.employee.name}</td>
                    <td>{sss_number}</td>
                    <td class="text-right">₱{monthly_salary:,.2f}</td>
                    <td>{salary_bracket}</td>
                    <td class="text-right">₱{employee_share:,.2f}</td>
                    <td class="text-right">₱{employer_share:,.2f}</td>
                    <td class="text-right">₱{(employee_share + employer_share):,.2f}</td>
                </tr>
            """

    html_content += (
        """
            </tbody>
        </table>

        <div class="footer">
            <p>Generated on: """
        + timezone.now().strftime("%B %d, %Y at %I:%M %p")
        + """</p>
            <p>This is a computer-generated report.</p>
        </div>
    </body>
    </html>
    """
    )

    response = HttpResponse(html_content, content_type="text/html")
    response["Content-Disposition"] = (
        f'attachment; filename="{report_type}_report_{year}_{month:02d}.html"'
    )

    return response


@login_required
def process_payroll_api(request):
    """API endpoint to process/finalize payroll records"""
    if request.user.role not in ["admin", "hr"]:
        return JsonResponse({"error": "Access denied"}, status=403)

    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)

    try:
        data = json.loads(request.body)
        period_start = data.get("period_start")
        period_end = data.get("period_end")

        if not period_start or not period_end:
            return JsonResponse(
                {"error": "Period start and end dates are required"}, status=400
            )

        # Convert string dates to date objects
        try:
            start_date = datetime.strptime(period_start, "%Y-%m-%d").date()
            end_date = datetime.strptime(period_end, "%Y-%m-%d").date()
        except ValueError:
            return JsonResponse(
                {"error": "Invalid date format. Use YYYY-MM-DD"}, status=400
            )

        # Find payroll records for this period
        payroll_records = Payroll.objects.filter(
            period_start=start_date, period_end=end_date
        )

        if not payroll_records.exists():
            return JsonResponse(
                {"error": "No payroll records found for this period"}, status=404
            )

        # Update all payroll records to processed status
        updated_count = payroll_records.update(
            status="processed", processed_at=timezone.now(), processed_by=request.user
        )

        return JsonResponse(
            {
                "success": True,
                "message": f"Successfully processed {updated_count} payroll records",
                "processed_count": updated_count,
            }
        )

    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON data"}, status=400)
    except Exception as e:
        import logging

        logging.error(f"Error in process_payroll_api: {e}")
        return JsonResponse(
            {"error": "An error occurred while processing payroll"}, status=500
        )


@login_required
def biometric_live_monitor(request):
    """Live attendance monitor showing real-time card swipes"""
    from .models import BiometricDevice, BiometricEvent

    # Get recent events (last 50)
    recent_events = BiometricEvent.objects.select_related(
        "personnel", "device"
    ).order_by("-event_time")[:50]

    # Get active devices
    devices = BiometricDevice.objects.filter(is_active=True)

    context = {
        "recent_events": recent_events,
        "devices": devices,
    }
    return render(request, "ui/biometric_monitor.html", context)


@login_required
@require_GET
def biometric_events_api(request):
    """API endpoint to get latest biometric events (for AJAX polling)"""
    from .models import BiometricEvent
    from datetime import timedelta

    # Get events from last N seconds
    since_seconds = int(request.GET.get("since", 10))
    since_time = timezone.now() - timedelta(seconds=since_seconds)

    events = (
        BiometricEvent.objects.filter(event_time__gte=since_time)
        .select_related("personnel", "device")
        .order_by("-event_time")[:20]
    )

    events_data = []
    for event in events:
        events_data.append(
            {
                "id": event.id,
                "card_number": event.card_number or "",
                "personnel_name": event.personnel.name
                if event.personnel
                else "Unknown",
                "verified": event.verified,
                "event_time": event.event_time.strftime("%Y-%m-%d %H:%M:%S"),
                "device_name": event.device.name,
                "status": "success" if event.verified else "denied",
            }
        )

    return JsonResponse(
        {
            "success": True,
            "events": events_data,
            "count": len(events_data),
        }
    )


# ============================================
# BIOMETRIC FINGERPRINT INTEGRATION
# ============================================


@login_required
@csrf_exempt
def register_fingerprint(request):
    """Register employee fingerprint"""
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            employee_id = data.get("employee_id")
            template_base64 = data.get("template")
            image_base64 = data.get("image")

            # Get employee
            employee = get_object_or_404(Personnel, id=employee_id, is_archived=False)

            # Check if already has fingerprint
            if employee.has_fingerprint():
                return JsonResponse(
                    {
                        "success": False,
                        "error": "Employee already has a registered fingerprint. Please delete the existing one first.",
                    },
                    status=400,
                )

            # Decode and save template
            template_bytes = base64.b64decode(template_base64)
            employee.fingerprint_template = template_bytes

            # Decode and save image if provided
            if image_base64:
                image_bytes = base64.b64decode(image_base64)
                from django.core.files.base import ContentFile

                employee.fingerprint_image.save(
                    f"fingerprint_{employee_id}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.png",
                    ContentFile(image_bytes),
                    save=False,
                )

            # Set metadata
            employee.fingerprint_registered_at = timezone.now()
            employee.fingerprint_registered_by = request.user
            employee.save()

            # Log the action
            import logging

            logging.info(
                f"Fingerprint registered for employee {employee.name} (ID: {employee.employee_id}) by {request.user.username}"
            )

            return JsonResponse(
                {
                    "success": True,
                    "message": f"Fingerprint registered successfully for {employee.name}",
                    "employee_name": employee.name,
                    "registered_at": employee.fingerprint_registered_at.strftime(
                        "%Y-%m-%d %H:%M:%S"
                    ),
                }
            )

        except Exception as e:
            import logging

            logging.error(f"Error registering fingerprint: {e}")
            return JsonResponse(
                {
                    "success": False,
                    "error": f"Failed to register fingerprint: {str(e)}",
                },
                status=500,
            )

    return JsonResponse({"error": "Invalid request method"}, status=405)


@login_required
def get_all_fingerprint_templates(request):
    """Get all registered fingerprint templates for identification"""
    try:
        employees = Personnel.objects.filter(
            fingerprint_template__isnull=False, is_archived=False
        ).values("id", "name", "employee_id", "fingerprint_template")

        templates = []
        for emp in employees:
            # Encode stored template (FMD) to base64 for client
            template_b64 = base64.b64encode(bytes(emp["fingerprint_template"])).decode(
                "utf-8"
            )

            templates.append(
                {
                    "employee_id": emp["id"],
                    "name": emp["name"],
                    "emp_id": emp["employee_id"],
                    "template": template_b64,
                }
            )

        return JsonResponse(
            {"success": True, "templates": templates, "count": len(templates)}
        )

    except Exception as e:
        import logging

        logging.error(f"Error fetching fingerprint templates: {e}")
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@login_required
def delete_fingerprint(request, employee_id):
    """Delete employee fingerprint"""
    try:
        employee = get_object_or_404(Personnel, id=employee_id, is_archived=False)

        if not employee.has_fingerprint():
            return JsonResponse(
                {
                    "success": False,
                    "error": "Employee does not have a registered fingerprint",
                },
                status=400,
            )

        # Log before deletion
        import logging

        logging.info(
            f"Deleting fingerprint for employee {employee.name} (ID: {employee.employee_id}) by {request.user.username}"
        )

        # Delete fingerprint data
        employee.fingerprint_template = None
        if employee.fingerprint_image:
            employee.fingerprint_image.delete(save=False)
        employee.fingerprint_image = None
        employee.fingerprint_registered_at = None
        employee.fingerprint_registered_by = None
        employee.save()

        return JsonResponse(
            {
                "success": True,
                "message": f"Fingerprint deleted successfully for {employee.name}",
            }
        )

    except Exception as e:
        import logging

        logging.error(f"Error deleting fingerprint: {e}")
        return JsonResponse({"success": False, "error": str(e)}, status=500)


@csrf_exempt
def biometric_identify(request):
    """Identify employee by fingerprint (simplified - just returns employee info)"""
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            captured_fid = data.get("fid")
            templates = data.get("templates", [])

            # In a real implementation, you would compare the captured fingerprint
            # with stored templates using the DigitalPersona SDK's comparison functions.
            # For now, we'll do a simple match based on the FID data.

            # Find matching employee by comparing fingerprint images
            for template_data in templates:
                employee_id = template_data.get("employee_id")
                stored_fid = template_data.get("fid")

                # Simple comparison (in production, use proper fingerprint matching algorithm)
                if captured_fid == stored_fid:
                    # Found a match!
                    employee = Personnel.objects.get(id=employee_id, is_archived=False)
                    return JsonResponse(
                        {
                            "success": True,
                            "employee_id": employee.id,
                            "employee_name": employee.name,
                            "emp_id": employee.employee_id,
                        }
                    )

            # No match found
            return JsonResponse(
                {"success": False, "error": "Fingerprint not recognized"}, status=404
            )

        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)}, status=500)

    return JsonResponse(
        {"success": False, "error": "Invalid request method"}, status=400
    )


@csrf_exempt
def biometric_time_inout(request):
    """Record time in/out based on fingerprint identification"""
    if request.method == "POST":
        try:
            data = json.loads(request.body)
            employee_id = data.get("employee_id")

            # Get employee
            employee = get_object_or_404(Personnel, id=employee_id, is_archived=False)

            # Get today's date
            today = timezone.now().date()
            current_time = timezone.now().time()

            # Get employment details for shift information
            try:
                employment_details = EmploymentDetails.objects.get(personnel=employee)
                default_shift = (
                    employment_details.department.shift
                    if employment_details.department
                    else None
                )
            except EmploymentDetails.DoesNotExist:
                default_shift = None

            # Check if employee has attendance record for today
            attendance, created = Attendance.objects.get_or_create(
                personnel=employee,
                date=today,
                defaults={
                    "status": "present",
                    "time_in_1": current_time,
                    "shift": default_shift,
                },
            )

            if created:
                # First scan = Time In
                # Check if late
                if default_shift and default_shift.start_time:
                    if current_time > default_shift.start_time:
                        attendance.status = "late"
                        attendance.save()

                return JsonResponse(
                    {
                        "success": True,
                        "action": "time_in",
                        "employee_id": employee.employee_id,
                        "employee_name": employee.name,
                        "time": attendance.time_in_1.strftime("%I:%M %p"),
                        "timestamp": timezone.now().isoformat(),
                        "status": attendance.status,
                        "message": f"Good day, {employee.name}! Time In recorded at {attendance.time_in_1.strftime('%I:%M %p')}",
                    }
                )
            else:
                # Second scan = Time Out
                if not attendance.time_out_1:
                    attendance.time_out_1 = current_time
                    attendance.calculate_worked_hours()
                    attendance.save()

                    return JsonResponse(
                        {
                            "success": True,
                            "action": "time_out",
                            "employee_id": employee.employee_id,
                            "employee_name": employee.name,
                            "time_in": attendance.time_in_1.strftime("%I:%M %p"),
                            "time_out": attendance.time_out_1.strftime("%I:%M %p"),
                            "timestamp": timezone.now().isoformat(),
                            "worked_hours": float(attendance.worked_hours)
                            if attendance.worked_hours
                            else 0,
                            "message": f"Goodbye, {employee.name}! Time Out recorded at {attendance.time_out_1.strftime('%I:%M %p')}",
                        }
                    )
                else:
                    return JsonResponse(
                        {
                            "success": False,
                            "error": f"{employee.name}, you have already timed out today.",
                            "time_in": attendance.time_in_1.strftime("%I:%M %p"),
                            "time_out": attendance.time_out_1.strftime("%I:%M %p"),
                        },
                        status=400,
                    )

        except Personnel.DoesNotExist:
            return JsonResponse(
                {"success": False, "error": "Employee not found"}, status=404
            )
        except Exception as e:
            import logging

            logging.error(f"Error in biometric time in/out: {e}")
            return JsonResponse({"success": False, "error": str(e)}, status=500)

    return JsonResponse({"error": "Invalid request method"}, status=405)


@login_required
def get_fingerprint_image(request, employee_id):
    """Get employee fingerprint image (secured)"""
    try:
        employee = get_object_or_404(Personnel, id=employee_id, is_archived=False)

        if not employee.fingerprint_image:
            return JsonResponse(
                {"success": False, "error": "No fingerprint image available"},
                status=404,
            )

        # Return image URL
        return JsonResponse(
            {
                "success": True,
                "image_url": employee.fingerprint_image.url,
                "registered_at": employee.fingerprint_registered_at.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                if employee.fingerprint_registered_at
                else None,
                "registered_by": employee.fingerprint_registered_by.username
                if employee.fingerprint_registered_by
                else None,
            }
        )

    except Exception as e:
        import logging

        logging.error(f"Error fetching fingerprint image: {e}")
        return JsonResponse({"success": False, "error": str(e)}, status=500)


def apply_payroll_rules(employee_data, payroll_records):
    """
    RULE-BASED AI ENGINE: Applies intelligent business rules to payroll data
    
    Rules implemented:
    1. Deduction Ratio Rule: Flag if deductions > 40% of gross pay
    2. Payroll Consistency Rule: Flag if employee has < 10 payroll periods (incomplete year)
    3. Benefits Adequacy Rule: Flag if benefits < 5% of gross pay
    4. Net Pay Threshold Rule: Flag if net pay < 60% of gross pay
    5. Attendance Pattern Rule: Detect irregular payroll patterns
    """
    rules_applied = []
    
    for emp_id, data in employee_data.items():
        data["ai_flags"] = []
        data["ai_score"] = 100  # Start with perfect score
        
        if data["total_gross_pay"] > 0:
            # RULE 1: Deduction Ratio Analysis
            deduction_ratio = data["total_deductions"] / data["total_gross_pay"]
            if deduction_ratio > 0.40:
                data["ai_flags"].append({
                    "type": "HIGH_DEDUCTIONS",
                    "message": f"High deduction ratio ({deduction_ratio*100:.1f}% of gross pay)",
                    "severity": "warning"
                })
                data["ai_score"] -= 10
            
            # RULE 2: Payroll Consistency Check
            if data["payroll_periods"] < 10:
                data["ai_flags"].append({
                    "type": "INCOMPLETE_YEAR",
                    "message": f"Only {data['payroll_periods']} payroll periods (expected ~24)",
                    "severity": "info"
                })
                data["ai_score"] -= 5
            
            # RULE 3: Benefits Adequacy Check
            benefits_ratio = data["total_benefits"] / data["total_gross_pay"]
            if benefits_ratio < 0.05:
                data["ai_flags"].append({
                    "type": "LOW_BENEFITS",
                    "message": f"Low benefits ({benefits_ratio*100:.1f}% of gross pay)",
                    "severity": "info"
                })
                data["ai_score"] -= 5
            
            # RULE 4: Net Pay Threshold
            net_ratio = data["total_net_pay"] / data["total_gross_pay"]
            if net_ratio < 0.60:
                data["ai_flags"].append({
                    "type": "LOW_NET_PAY",
                    "message": f"Net pay is {net_ratio*100:.1f}% of gross (below 60% threshold)",
                    "severity": "warning"
                })
                data["ai_score"] -= 15
        
        # RULE 5: Attendance Pattern Detection
        if data["payroll_periods"] > 0:
            avg_period_pay = data["total_gross_pay"] / data["payroll_periods"]
            # Check for significant variance in payroll periods
            if data["payroll_periods"] > 10:
                data["ai_flags"].append({
                    "type": "REGULAR_EMPLOYEE",
                    "message": f"Consistent payroll pattern ({data['payroll_periods']} periods)",
                    "severity": "success"
                })
                data["ai_score"] += 5
    
    return employee_data


@login_required
def end_of_year_report_api(request):
    """
    API endpoint to generate End of Year payroll report with RULE-BASED AI analysis
    
    This endpoint implements an intelligent rule-based system that:
    - Analyzes payroll data against predefined business rules
    - Flags anomalies and patterns in employee compensation
    - Provides AI-driven insights for HR decision-making
    - Calculates AI confidence scores for each employee record
    """
    if request.user.role not in ["admin", "hr"]:
        return JsonResponse({"error": "Access denied"}, status=403)

    try:
        import logging
        logger = logging.getLogger(__name__)
        
        # Get filter parameters
        employee_id = request.GET.get("employee_id", "all")
        department_id = request.GET.get("department_id", "all")
        year = int(request.GET.get("year", timezone.now().year))

        # Define date range for the entire year
        start_date = datetime(year, 1, 1).date()
        end_date = datetime(year, 12, 31).date()

        logger.info(f"[RULE-BASED AI] EOY Report: Fetching payroll for {start_date} to {end_date}")

        # Base query for payroll data
        payroll_query = (
            Payroll.objects.filter(
                period_start__gte=start_date,
                period_end__lte=end_date,
            )
            .select_related("employee")
            .order_by("employee__name")
        )
        
        logger.info(f"[RULE-BASED AI] Total payroll records found: {payroll_query.count()}")

        # Apply employee filter
        if employee_id != "all":
            try:
                payroll_query = payroll_query.filter(employee_id=employee_id)
            except ValueError:
                return JsonResponse({"error": "Invalid employee ID"}, status=400)

        # Apply department filter
        if department_id != "all":
            payroll_query = payroll_query.filter(
                employee__employmentdetails_set__department_id=department_id
            )

        # Group data by employee
        employee_data = {}
        payroll_records = list(payroll_query)
        
        for payroll in payroll_records:
            emp_id = payroll.employee.id
            if emp_id not in employee_data:
                # Get employee ID from employment details if available
                emp_id_str = "N/A"
                try:
                    if payroll.employee.employee_id:
                        emp_id_str = str(payroll.employee.employee_id).lower().replace("-", "_")
                    else:
                        employment_details = payroll.employee.employmentdetails_set.first()
                        if employment_details and hasattr(employment_details, "employee_id"):
                            emp_id_str = (
                                str(employment_details.employee_id)
                                .lower()
                                .replace("-", "_")
                            )
                except:
                    emp_id_str = "N/A"

                # Get department
                department_name = "N/A"
                try:
                    employment_details = payroll.employee.employmentdetails_set.first()
                    if employment_details and employment_details.department:
                        department_name = employment_details.department.name
                except:
                    pass

                employee_data[emp_id] = {
                    "employee_id": emp_id_str,
                    "employee_name": payroll.employee.name,
                    "department": department_name,
                    "total_gross_pay": 0,
                    "total_deductions": 0,
                    "total_benefits": 0,
                    "total_net_pay": 0,
                    "payroll_periods": 0,
                }

            # Accumulate payroll data
            employee_data[emp_id]["total_gross_pay"] += float(payroll.gross_pay or 0)
            employee_data[emp_id]["total_deductions"] += float(payroll.total_deductions or 0)
            employee_data[emp_id]["total_benefits"] += float(payroll.gross_pay or 0) - float(payroll.net_pay or 0) - float(payroll.total_deductions or 0)
            employee_data[emp_id]["total_net_pay"] += float(payroll.net_pay or 0)
            employee_data[emp_id]["payroll_periods"] += 1

        # ===== APPLY RULE-BASED AI ENGINE =====
        logger.info(f"[RULE-BASED AI] Applying intelligent business rules to {len(employee_data)} employees")
        employee_data = apply_payroll_rules(employee_data, payroll_records)

        # Format report data
        report = []
        total_gross = 0
        total_deductions = 0
        total_benefits = 0
        total_net = 0

        for emp_id, data in employee_data.items():
            report.append({
                "employee_id": data["employee_id"],
                "employee_name": data["employee_name"],
                "department": data["department"],
                "total_gross_pay": f"{data['total_gross_pay']:,.2f}",
                "total_deductions": f"{data['total_deductions']:,.2f}",
                "total_benefits": f"{data['total_benefits']:,.2f}",
                "total_net_pay": f"{data['total_net_pay']:,.2f}",
                "payroll_periods": data["payroll_periods"],
                "ai_score": data.get("ai_score", 100),
                "ai_flags": data.get("ai_flags", []),
            })

            total_gross += data["total_gross_pay"]
            total_deductions += data["total_deductions"]
            total_benefits += data["total_benefits"]
            total_net += data["total_net_pay"]

        # Summary metrics with AI insights
        summary = {
            "total_employees": len(employee_data),
            "total_gross_pay": f"₱{total_gross:,.2f}",
            "total_deductions": f"₱{total_deductions:,.2f}",
            "total_benefits": f"₱{total_benefits:,.2f}",
            "total_net_pay": f"₱{total_net:,.2f}",
            "year": year,
            "ai_engine": "RULE-BASED",
            "rules_applied": 5,
            "analysis_timestamp": timezone.now().isoformat(),
        }

        logger.info(f"[RULE-BASED AI] Report generated with AI analysis for {len(employee_data)} employees")

        return JsonResponse({
            "success": True,
            "report_data": report,
            "summary": summary,
        })

    except Exception as e:
        import logging
        logging.error(f"[RULE-BASED AI] Error in end_of_year_report_api: {e}")
        return JsonResponse(
            {"error": "An error occurred while generating the report."}, status=500
        )


@login_required
def export_end_of_year_report(request):
    """Export End of Year report in CSV or PDF format"""
    if request.user.role not in ["admin", "hr"]:
        return JsonResponse({"error": "Access denied"}, status=403)

    try:
        format_type = request.GET.get("format", "csv")  # csv or pdf
        employee_id = request.GET.get("employee_id", "all")
        department_id = request.GET.get("department_id", "all")
        year = int(request.GET.get("year", timezone.now().year))

        # Define date range for the entire year
        start_date = datetime(year, 1, 1).date()
        end_date = datetime(year, 12, 31).date()

        # Base query for payroll data - include all statuses
        payroll_query = (
            Payroll.objects.filter(
                period_start__gte=start_date,
                period_end__lte=end_date,
            )
            .select_related("employee")
            .order_by("employee__name")
        )

        # Apply filters
        if employee_id != "all":
            payroll_query = payroll_query.filter(employee_id=employee_id)
        if department_id != "all":
            payroll_query = payroll_query.filter(
                employee__employmentdetails_set__department_id=department_id
            )

        # Group data by employee
        employee_data = {}
        for payroll in payroll_query:
            emp_id = payroll.employee.id
            if emp_id not in employee_data:
                emp_id_str = "N/A"
                try:
                    if payroll.employee.employee_id:
                        emp_id_str = str(payroll.employee.employee_id).lower().replace("-", "_")
                except:
                    pass

                department_name = "N/A"
                try:
                    employment_details = payroll.employee.employmentdetails_set.first()
                    if employment_details and employment_details.department:
                        department_name = employment_details.department.name
                except:
                    pass

                employee_data[emp_id] = {
                    "employee_id": emp_id_str,
                    "employee_name": payroll.employee.name,
                    "department": department_name,
                    "total_gross_pay": 0,
                    "total_deductions": 0,
                    "total_benefits": 0,
                    "total_net_pay": 0,
                    "payroll_periods": 0,
                }

            employee_data[emp_id]["total_gross_pay"] += float(payroll.gross_pay or 0)
            employee_data[emp_id]["total_deductions"] += float(payroll.total_deductions or 0)
            employee_data[emp_id]["total_benefits"] += float(payroll.gross_pay or 0) - float(payroll.net_pay or 0) - float(payroll.total_deductions or 0)
            employee_data[emp_id]["total_net_pay"] += float(payroll.net_pay or 0)
            employee_data[emp_id]["payroll_periods"] += 1

        if format_type == "csv":
            return export_eoy_csv(employee_data, year)
        elif format_type == "pdf":
            return export_eoy_pdf(employee_data, year)
        else:
            return JsonResponse({"error": "Invalid format type"}, status=400)

    except Exception as e:
        import logging
        logging.error(f"Error in export_end_of_year_report: {e}")
        return JsonResponse(
            {"error": "An error occurred while exporting the report"}, status=500
        )


def export_eoy_csv(employee_data, year):
    """Export End of Year report as CSV"""
    import csv
    from django.http import HttpResponse

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="end_of_year_report_{year}.csv"'

    writer = csv.writer(response)
    writer.writerow([
        "Employee ID",
        "Employee Name",
        "Department",
        "Total Gross Pay",
        "Total Deductions",
        "Total Benefits",
        "Total Net Pay",
        "Payroll Periods",
    ])

    for emp_id, data in employee_data.items():
        writer.writerow([
            data["employee_id"],
            data["employee_name"],
            data["department"],
            f"{data['total_gross_pay']:,.2f}",
            f"{data['total_deductions']:,.2f}",
            f"{data['total_benefits']:,.2f}",
            f"{data['total_net_pay']:,.2f}",
            data["payroll_periods"],
        ])

    return response


def export_eoy_pdf(employee_data, year):
    """Export End of Year report as PDF"""
    try:
        from reportlab.lib.pagesizes import letter, landscape
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.lib import colors
        from io import BytesIO
        from django.http import HttpResponse

        # Create PDF in memory
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(letter), topMargin=0.5*inch)
        elements = []

        # Title
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#1f2937'),
            spaceAfter=6,
        )
        title = Paragraph(f"End of Year Payroll Report - {year}", title_style)
        elements.append(title)
        elements.append(Spacer(1, 0.2*inch))

        # Prepare table data
        table_data = [[
            "Employee ID",
            "Employee Name",
            "Department",
            "Total Gross Pay",
            "Total Deductions",
            "Total Benefits",
            "Total Net Pay",
            "Periods",
        ]]

        for emp_id, data in employee_data.items():
            table_data.append([
                data["employee_id"],
                data["employee_name"],
                data["department"],
                f"₱{data['total_gross_pay']:,.2f}",
                f"₱{data['total_deductions']:,.2f}",
                f"₱{data['total_benefits']:,.2f}",
                f"₱{data['total_net_pay']:,.2f}",
                str(data["payroll_periods"]),
            ])

        # Create table
        table = Table(table_data, colWidths=[1.2*inch, 1.5*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.2*inch, 0.8*inch])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f8fafc')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#1f2937')),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.white),
            ('GRID', (0, 0), (-1, -1), 1, colors.HexColor('#e5e7eb')),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8fafc')]),
        ]))

        elements.append(table)

        # Build PDF
        doc.build(elements)
        buffer.seek(0)

        # Return response
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="end_of_year_report_{year}.pdf"'
        return response

    except ImportError:
        # If reportlab is not installed, return error
        return JsonResponse(
            {"error": "PDF export is not available. Please use CSV export instead."},
            status=400
        )


@login_required
def biometric_station(request):
    """Biometric time in/out station page"""
    context = {
        "user": request.user,
    }
    return render(request, "ui/biometric_station.html", context)


def fingerprint_test(request):
    """Fingerprint scanner test page - no login required for testing"""
    return render(request, "fingerprint_test.html")
