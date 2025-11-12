"""
URL Configuration for Fingerprint Biometric System
Maps URLs to fingerprint enrollment, verification, and attendance views

Author: System Integration
Date: 2024
"""

from django.urls import path
from . import fingerprint_views

app_name = "fingerprint"

urlpatterns = [
    # ============================================================================
    # ENROLLMENT URLS
    # ============================================================================
    # List all employees for enrollment
    path(
        "enroll/", fingerprint_views.fingerprint_enrollment_page, name="enrollment_list"
    ),
    # Enroll specific employee
    path(
        "enroll/<int:personnel_id>/",
        fingerprint_views.fingerprint_enrollment_page,
        name="enrollment_single",
    ),
    # AJAX: Capture fingerprint
    path(
        "api/capture/", fingerprint_views.fingerprint_capture_ajax, name="capture_ajax"
    ),
    # AJAX: Save enrollment
    path(
        "api/save-enrollment/",
        fingerprint_views.fingerprint_save_enrollment,
        name="save_enrollment",
    ),
    # Delete fingerprint
    path(
        "api/delete/<int:personnel_id>/",
        fingerprint_views.fingerprint_delete,
        name="delete_fingerprint",
    ),
    # ============================================================================
    # VERIFICATION URLS
    # ============================================================================
    # 1:1 Verification page
    path(
        "verify/", fingerprint_views.fingerprint_verification_page, name="verification"
    ),
    # AJAX: Verify fingerprint
    path("api/verify/", fingerprint_views.fingerprint_verify_ajax, name="verify_ajax"),
    # ============================================================================
    # IDENTIFICATION URLS (1:N Matching)
    # ============================================================================
    # Identification page
    path(
        "identify/",
        fingerprint_views.fingerprint_identification_page,
        name="identification",
    ),
    # AJAX: Identify employee by fingerprint
    path(
        "api/identify/",
        fingerprint_views.fingerprint_identify_ajax,
        name="identify_ajax",
    ),
    # ============================================================================
    # ATTENDANCE TRACKING URLS
    # ============================================================================
    # Attendance logging page
    path(
        "attendance/", fingerprint_views.fingerprint_attendance_page, name="attendance"
    ),
    # AJAX: Log attendance via fingerprint
    path(
        "api/attendance/log/",
        fingerprint_views.fingerprint_attendance_log,
        name="attendance_log",
    ),
    # ============================================================================
    # UTILITY URLS
    # ============================================================================
    # Check reader status
    path(
        "api/status/", fingerprint_views.fingerprint_reader_status, name="reader_status"
    ),
    # Statistics dashboard
    path("statistics/", fingerprint_views.fingerprint_statistics, name="statistics"),
]
