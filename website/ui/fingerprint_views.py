"""
Fingerprint Management Views for U.are.U 4500 Integration
Handles enrollment, verification, and attendance tracking with fingerprint biometrics

Author: System Integration
Date: 2024
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.core.files.base import ContentFile
from django.utils import timezone
from django.db import transaction
from django.contrib import messages
import base64
import logging
from datetime import datetime, timedelta

from .models import Personnel, Attendance, BiometricEvent, BiometricDevice
from .digitalpersona_wrapper import get_reader, is_reader_available

logger = logging.getLogger(__name__)


# ============================================================================
# ENROLLMENT VIEWS
# ============================================================================


@login_required
def fingerprint_enrollment_page(request, personnel_id=None):
    """
    Page for enrolling employee fingerprints
    Shows list of employees or specific employee enrollment form
    """
    context = {
        "reader_available": is_reader_available(),
    }

    if personnel_id:
        personnel = get_object_or_404(Personnel, id=personnel_id)
        context["personnel"] = personnel
        context["has_existing_fingerprint"] = personnel.has_fingerprint()
        return render(request, "ui/fingerprint_enroll_single.html", context)
    else:
        # Show list of all employees
        employees = Personnel.objects.filter(is_archived=False).order_by("name")
        context["employees"] = employees
        return render(request, "ui/fingerprint_enroll_list.html", context)


@login_required
@require_http_methods(["POST"])
def fingerprint_capture_ajax(request):
    """
    AJAX endpoint to capture fingerprint from U.are.U 4500 reader
    Returns JSON with captured fingerprint data
    """
    try:
        personnel_id = request.POST.get("personnel_id")

        if not personnel_id:
            return JsonResponse(
                {"success": False, "error": "Personnel ID is required"}, status=400
            )

        personnel = get_object_or_404(Personnel, id=personnel_id)

        # Check if reader is available
        reader = get_reader()
        if not reader.is_available():
            return JsonResponse(
                {
                    "success": False,
                    "error": "Fingerprint reader not available. Please check connection.",
                },
                status=503,
            )

        # Capture fingerprint
        logger.info(
            f"Starting fingerprint capture for {personnel.name} (ID: {personnel.employee_id})"
        )

        success, image_b64, template_b64, quality, message = reader.capture_fingerprint(
            user_id=personnel.employee_id
        )

        if success:
            # Quality check
            if quality < 50:
                return JsonResponse(
                    {
                        "success": False,
                        "error": f"Fingerprint quality too low ({quality}%). Please clean your finger and try again.",
                        "quality": quality,
                    }
                )

            return JsonResponse(
                {
                    "success": True,
                    "message": message,
                    "quality": quality,
                    "image": image_b64,
                    "template": template_b64,
                    "personnel_name": personnel.name,
                    "employee_id": personnel.employee_id,
                }
            )
        else:
            return JsonResponse({"success": False, "error": message})

    except Exception as e:
        logger.error(f"Error during fingerprint capture: {e}", exc_info=True)
        return JsonResponse(
            {"success": False, "error": f"System error: {str(e)}"}, status=500
        )


@login_required
@require_http_methods(["POST"])
def fingerprint_save_enrollment(request):
    """
    Save captured fingerprint template to employee record
    """
    try:
        personnel_id = request.POST.get("personnel_id")
        template_b64 = request.POST.get("template")
        image_b64 = request.POST.get("image")
        quality = request.POST.get("quality", 0)

        if not all([personnel_id, template_b64]):
            return JsonResponse(
                {"success": False, "error": "Missing required data"}, status=400
            )

        personnel = get_object_or_404(Personnel, id=personnel_id)

        with transaction.atomic():
            # Decode and save template (binary data)
            template_binary = base64.b64decode(template_b64)
            personnel.fingerprint_template = template_binary

            # Save image if provided
            if image_b64:
                try:
                    image_binary = base64.b64decode(image_b64)
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    filename = f"fingerprint_{personnel.employee_id}_{timestamp}.png"
                    personnel.fingerprint_image.save(
                        filename, ContentFile(image_binary), save=False
                    )
                except Exception as e:
                    logger.warning(f"Failed to save fingerprint image: {e}")

            # Update metadata
            personnel.fingerprint_registered_at = timezone.now()
            personnel.fingerprint_registered_by = request.user
            personnel.save()

        logger.info(
            f"Fingerprint enrolled successfully for {personnel.name} (Quality: {quality}%)"
        )

        return JsonResponse(
            {
                "success": True,
                "message": f"Fingerprint registered successfully for {personnel.name}",
                "personnel_id": personnel.id,
                "employee_id": personnel.employee_id,
                "registered_at": personnel.fingerprint_registered_at.isoformat(),
            }
        )

    except Exception as e:
        logger.error(f"Error saving fingerprint enrollment: {e}", exc_info=True)
        return JsonResponse(
            {"success": False, "error": f"Failed to save fingerprint: {str(e)}"},
            status=500,
        )


@login_required
@require_http_methods(["POST"])
def fingerprint_delete(request, personnel_id):
    """
    Delete fingerprint data for an employee
    """
    try:
        personnel = get_object_or_404(Personnel, id=personnel_id)

        # Delete fingerprint data
        personnel.fingerprint_template = None
        if personnel.fingerprint_image:
            personnel.fingerprint_image.delete()
        personnel.fingerprint_registered_at = None
        personnel.fingerprint_registered_by = None
        personnel.save()

        logger.info(
            f"Fingerprint deleted for {personnel.name} by {request.user.username}"
        )
        messages.success(request, f"Fingerprint data deleted for {personnel.name}")

        return JsonResponse(
            {"success": True, "message": "Fingerprint deleted successfully"}
        )

    except Exception as e:
        logger.error(f"Error deleting fingerprint: {e}", exc_info=True)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


# ============================================================================
# VERIFICATION VIEWS
# ============================================================================


@login_required
def fingerprint_verification_page(request):
    """
    Page for verifying fingerprints (1:1 verification)
    Used for manual verification checks
    """
    context = {
        "reader_available": is_reader_available(),
        "enrolled_employees": Personnel.objects.filter(
            is_archived=False, fingerprint_template__isnull=False
        ).order_by("name"),
    }
    return render(request, "ui/fingerprint_verify.html", context)


@login_required
@require_http_methods(["POST"])
def fingerprint_verify_ajax(request):
    """
    AJAX endpoint to verify captured fingerprint against employee record (1:1)
    """
    try:
        personnel_id = request.POST.get("personnel_id")

        if not personnel_id:
            return JsonResponse(
                {"success": False, "error": "Personnel ID is required"}, status=400
            )

        personnel = get_object_or_404(Personnel, id=personnel_id)

        if not personnel.has_fingerprint():
            return JsonResponse(
                {
                    "success": False,
                    "error": "This employee has no registered fingerprint",
                }
            )

        # Get stored template
        template_b64 = base64.b64encode(personnel.fingerprint_template).decode("utf-8")

        # Verify against newly captured fingerprint
        reader = get_reader()
        matched, confidence, message = reader.verify_fingerprint(template_b64)

        if matched:
            logger.info(
                f"Fingerprint verified for {personnel.name} (Confidence: {confidence:.2%})"
            )
            return JsonResponse(
                {
                    "success": True,
                    "matched": True,
                    "confidence": confidence,
                    "message": f"Verified: {personnel.name}",
                    "personnel": {
                        "id": personnel.id,
                        "name": personnel.name,
                        "employee_id": personnel.employee_id,
                        "department": personnel.employment_details.first().department.name
                        if personnel.employment_details.exists()
                        else "N/A",
                    },
                }
            )
        else:
            logger.warning(f"Fingerprint verification failed for {personnel.name}")
            return JsonResponse(
                {
                    "success": True,
                    "matched": False,
                    "confidence": confidence,
                    "message": "Fingerprint does not match",
                }
            )

    except Exception as e:
        logger.error(f"Error during fingerprint verification: {e}", exc_info=True)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


# ============================================================================
# IDENTIFICATION VIEWS (1:N Matching)
# ============================================================================


@login_required
def fingerprint_identification_page(request):
    """
    Page for fingerprint identification (1:N matching)
    Scan finger and identify which employee it belongs to
    """
    context = {
        "reader_available": is_reader_available(),
        "total_enrolled": Personnel.objects.filter(
            is_archived=False, fingerprint_template__isnull=False
        ).count(),
    }
    return render(request, "ui/fingerprint_identify.html", context)


@login_required
@require_http_methods(["POST"])
def fingerprint_identify_ajax(request):
    """
    AJAX endpoint to identify employee by fingerprint (1:N search)
    Captures fingerprint and searches all enrolled employees
    """
    try:
        # Capture fingerprint
        reader = get_reader()
        success, image_b64, template_b64, quality, message = (
            reader.capture_fingerprint()
        )

        if not success:
            return JsonResponse({"success": False, "error": message})

        # Get all enrolled employees
        enrolled_employees = Personnel.objects.filter(
            is_archived=False, fingerprint_template__isnull=False
        )

        if not enrolled_employees.exists():
            return JsonResponse(
                {
                    "success": False,
                    "error": "No employees with enrolled fingerprints found",
                }
            )

        # Search for match
        best_match = None
        best_confidence = 0.0
        threshold = 0.6  # 60% confidence threshold

        template_binary = base64.b64decode(template_b64)

        for employee in enrolled_employees:
            try:
                # Compare templates
                stored_template_b64 = base64.b64encode(
                    employee.fingerprint_template
                ).decode("utf-8")
                matched, confidence = reader.match_templates(
                    template_b64, stored_template_b64
                )

                if confidence > best_confidence:
                    best_confidence = confidence
                    best_match = employee

            except Exception as e:
                logger.warning(f"Error matching fingerprint for {employee.name}: {e}")
                continue

        # Check if match meets threshold
        if best_match and best_confidence >= threshold:
            logger.info(
                f"Fingerprint identified: {best_match.name} (Confidence: {best_confidence:.2%})"
            )

            employment = best_match.employment_details.first()

            return JsonResponse(
                {
                    "success": True,
                    "matched": True,
                    "confidence": best_confidence,
                    "personnel": {
                        "id": best_match.id,
                        "name": best_match.name,
                        "employee_id": best_match.employee_id,
                        "department": employment.department.name
                        if employment and employment.department
                        else "N/A",
                        "position": employment.position.position_name
                        if employment and employment.position
                        else "N/A",
                        "has_photo": bool(best_match.picture),
                        "photo_url": best_match.picture.url
                        if best_match.picture
                        else None,
                    },
                }
            )
        else:
            return JsonResponse(
                {
                    "success": True,
                    "matched": False,
                    "message": "No matching fingerprint found in database",
                    "best_confidence": best_confidence,
                }
            )

    except Exception as e:
        logger.error(f"Error during fingerprint identification: {e}", exc_info=True)
        return JsonResponse({"success": False, "error": str(e)}, status=500)


# ============================================================================
# ATTENDANCE TRACKING VIEWS
# ============================================================================


@login_required
def fingerprint_attendance_page(request):
    """
    Page for fingerprint-based attendance tracking
    Real-time attendance logging with fingerprint scan
    """
    context = {
        "reader_available": is_reader_available(),
        "today": timezone.now().date(),
        "recent_attendance": Attendance.objects.filter(
            date=timezone.now().date()
        ).order_by("-time_in")[:10],
    }
    return render(request, "ui/fingerprint_attendance.html", context)


@login_required
@require_http_methods(["POST"])
def fingerprint_attendance_log(request):
    """
    Log attendance via fingerprint scan
    Identifies employee and records time in/out
    """
    try:
        # Identify employee by fingerprint
        reader = get_reader()
        success, image_b64, template_b64, quality, message = (
            reader.capture_fingerprint()
        )

        if not success:
            return JsonResponse({"success": False, "error": message})

        # Find matching employee (simplified - reuse identify logic)
        enrolled_employees = Personnel.objects.filter(
            is_archived=False, fingerprint_template__isnull=False
        )

        best_match = None
        best_confidence = 0.0
        threshold = 0.65  # Higher threshold for attendance

        for employee in enrolled_employees:
            try:
                stored_template_b64 = base64.b64encode(
                    employee.fingerprint_template
                ).decode("utf-8")
                matched, confidence = reader.match_templates(
                    template_b64, stored_template_b64
                )

                if confidence > best_confidence:
                    best_confidence = confidence
                    best_match = employee
            except:
                continue

        if not best_match or best_confidence < threshold:
            return JsonResponse(
                {
                    "success": False,
                    "error": "Fingerprint not recognized. Please try again or contact HR.",
                }
            )

        # Log attendance
        today = timezone.now().date()
        current_time = timezone.now()

        with transaction.atomic():
            # Check if already has attendance today
            attendance, created = Attendance.objects.get_or_create(
                personnel=best_match,
                date=today,
                defaults={"time_in": current_time, "created_at": current_time},
            )

            if created:
                action = "TIME IN"
                logger.info(f"Attendance TIME IN: {best_match.name} at {current_time}")
            else:
                # Update time out if time in exists
                if attendance.time_in and not attendance.time_out:
                    attendance.time_out = current_time
                    attendance.save()
                    action = "TIME OUT"
                    logger.info(
                        f"Attendance TIME OUT: {best_match.name} at {current_time}"
                    )
                else:
                    return JsonResponse(
                        {
                            "success": False,
                            "error": "Attendance already completed for today",
                        }
                    )

            # Create biometric event record
            BiometricEvent.objects.create(
                device=BiometricDevice.objects.first()
                or None,  # Assuming single device or None
                personnel=best_match,
                event_time=current_time,
                event_type="fingerprint_scan",
                verified=True,
                processed=True,
                raw_data=f"Fingerprint {action} - Confidence: {best_confidence:.2%}",
            )

        return JsonResponse(
            {
                "success": True,
                "action": action,
                "personnel": {
                    "name": best_match.name,
                    "employee_id": best_match.employee_id,
                    "department": best_match.employment_details.first().department.name
                    if best_match.employment_details.exists()
                    else "N/A",
                },
                "timestamp": current_time.strftime("%Y-%m-%d %H:%M:%S"),
                "confidence": best_confidence,
            }
        )

    except Exception as e:
        logger.error(f"Error logging fingerprint attendance: {e}", exc_info=True)
        return JsonResponse(
            {"success": False, "error": f"System error: {str(e)}"}, status=500
        )


# ============================================================================
# UTILITY VIEWS
# ============================================================================


@login_required
def fingerprint_reader_status(request):
    """
    Check fingerprint reader status (AJAX endpoint)
    """
    try:
        reader = get_reader()
        available = reader.is_available()
        info = reader.get_reader_info() if available else {}

        return JsonResponse({"success": True, "available": available, "info": info})
    except Exception as e:
        return JsonResponse({"success": False, "error": str(e)})


@login_required
def fingerprint_statistics(request):
    """
    Display fingerprint enrollment statistics
    """
    total_employees = Personnel.objects.filter(is_archived=False).count()
    enrolled_count = Personnel.objects.filter(
        is_archived=False, fingerprint_template__isnull=False
    ).count()

    context = {
        "total_employees": total_employees,
        "enrolled_count": enrolled_count,
        "enrollment_percentage": (enrolled_count / total_employees * 100)
        if total_employees > 0
        else 0,
        "not_enrolled_count": total_employees - enrolled_count,
        "recent_enrollments": Personnel.objects.filter(
            fingerprint_registered_at__isnull=False
        ).order_by("-fingerprint_registered_at")[:10],
    }

    return render(request, "ui/fingerprint_statistics.html", context)
