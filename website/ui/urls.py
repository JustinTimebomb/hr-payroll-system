from django.urls import path
from . import views
from .employee_add_new import employee_add
from .employee_views_new import employee_list
from .employee_views import archived_employees_list

urlpatterns = [
    path("reports/", views.reports, name="reports"),
    path("fingerprint-scanner/", views.fingerprint_scanner, name="fingerprint_scanner"),
    path(
        "api/reports/generate/", views.generate_report_api, name="generate_report_api"
    ),
    path(
        "api/reports/statutory/",
        views.get_statutory_reports_api,
        name="get_statutory_reports_api",
    ),
    path(
        "api/reports/statutory/export/",
        views.export_statutory_report,
        name="export_statutory_report",
    ),
    path(
        "api/reports/end-of-year/",
        views.end_of_year_report_api,
        name="end_of_year_report_api",
    ),
    path(
        "api/reports/end-of-year/export/",
        views.export_end_of_year_report,
        name="export_end_of_year_report",
    ),
    path("api/payroll/process/", views.process_payroll_api, name="process_payroll_api"),
    # Analytics
    path(
        "api/analytics/dashboard/",
        views.analytics_dashboard_api,
        name="analytics_dashboard_api",
    ),
    path("api/reports/leave/", views.leave_report_api, name="leave_report_api"),
    path(
        "api/reports/attendance/",
        views.attendance_report_api,
        name="attendance_report_api",
    ),
    path(
        "api/leave/approve/<int:leave_id>/", views.approve_leave, name="approve_leave"
    ),
    path("api/leave/reject/<int:leave_id>/", views.reject_leave, name="reject_leave"),
    path(
        "api/employee/department/",
        views.get_employee_department_api,
        name="get_employee_department_api",
    ),
    path(
        "api/positions/<int:department_id>/",
        views.get_positions_for_department,
        name="api_get_positions_for_department",
    ),
    path(
        "api/get_employee_data/<int:employee_id>/",
        views.get_employee_data,
        name="api_get_employee_data",
    ),
    path(
        "api/update_employee_data/<int:employee_id>/",
        views.update_employee_data,
        name="api_update_employee_data",
    ),
    path("payroll_calendar/", views.payroll_calendar, name="payroll_calendar"),
    # Main calendar endpoints
    path("ajax/calendar/", views.ajax_calendar, name="ajax_calendar"),
    path(
        "events/add/", views.add_calendar_event, name="add_event"
    ),  # Renamed for consistency
    path("events/delete/<int:event_id>/", views.delete_event, name="delete_event"),
    path(
        "events/update_special_day/",
        views.update_special_day,
        name="update_special_day",
    ),
    path("api/payroll_dates/", views.get_payroll_dates, name="get_payroll_dates"),
    path(
        "api/employee/upcoming_dates/",
        views.get_employee_upcoming_dates,
        name="get_employee_upcoming_dates",
    ),
    path(
        "api/employee/attendance_data/",
        views.get_employee_attendance_data,
        name="get_employee_attendance_data",
    ),
    path("employee/attendance/", views.employee_attendance, name="employee_attendance"),
    path("employee/payroll/", views.employee_payroll, name="employee_payroll"),
    path(
        "events/move_payroll_date/", views.move_payroll_date, name="move_payroll_date"
    ),
    path(
        "events/restore_payroll_defaults/",
        views.restore_payroll_defaults,
        name="restore_payroll_defaults",
    ),
    path(
        "employee/time-in-out/", views.employee_time_in_out, name="employee_time_in_out"
    ),
    path(
        "employee/leave-request/",
        views.employee_leave_request,
        name="employee_leave_request",
    ),
    path("employee/payslip/", views.employee_payslip, name="employee_payslip"),
    path("", views.dashboard, name="home"),  # Root URL now shows dashboard
    path("dashboard/", views.dashboard, name="dashboard"),  # Named route for dashboard
    path("profile/", views.user_profile, name="user_profile"),  # User profile page
    path(
        "employee/profile/", views.employee_profile, name="employee_profile"
    ),  # Employee profile page
    path(
        "profile/change-password/", views.change_password, name="change_password"
    ),  # Change password
    path("login/", views.user_login, name="login"),
    path("login/employee/", views.employee_login, name="employee_login"),
    path("login/hradmin/", views.hradmin_login, name="hradmin_login"),
    path("forgot_password/", views.forgot_password, name="forgot_password"),
    path(
        "forgot_password/confirm/",
        views.forgot_password_confirm,
        name="forgot_password_confirm",
    ),
    path(
        "forgot_password/send_otp/",
        views.forgot_password_send_otp,
        name="forgot_password_send_otp",
    ),
    path(
        "forgot_password/verify_otp/",
        views.forgot_password_verify_otp,
        name="forgot_password_verify_otp",
    ),
    path(
        "forgot_password/reset/",
        views.forgot_password_reset,
        name="forgot_password_reset",
    ),
    path("attendance/", views.attendance, name="attendance"),
    path(
        "attendance/edit/<int:attendance_id>/",
        views.attendance_edit,
        name="attendance_edit",
    ),
    path("attendance/create/", views.attendance_create, name="attendance_create"),
    path("attendance/shifts/", views.get_shifts, name="get_shifts"),
    path("attendance/print-timesheet/", views.print_timesheet, name="print_timesheet"),
    path("biometric/monitor/", views.biometric_live_monitor, name="biometric_monitor"),
    path(
        "api/biometric/events/", views.biometric_events_api, name="biometric_events_api"
    ),
    path(
        "batch_upload_attendance/",
        views.batch_upload_attendance,
        name="batch_upload_attendance",
    ),
    path(
        "save_uploaded_attendance/",
        views.save_uploaded_attendance,
        name="save_uploaded_attendance",
    ),
    path(
        "download_attendance_template/",
        views.download_attendance_template,
        name="download_attendance_template",
    ),
    path("clear_attendance/", views.clear_attendance, name="clear_attendance"),
    path(
        "manage_employees/", employee_list, name="manage_employees"
    ),  # Updated to use new function
    path(
        "payroll_computations/", views.payroll_computations, name="payroll_computations"
    ),
    path(
        "payroll_computations/export/",
        views.export_payroll_to_excel,
        name="export_payroll_to_excel",
    ),
    path("personnel_profile/", views.personnel_profile, name="personnel_profile"),
    path("user_profile/", views.user_profile, name="user_profile"),
    path("edit_profile/", views.edit_profile, name="edit_profile"),
    path(
        "get_dashboard_profile_data/",
        views.get_dashboard_profile_data,
        name="get_dashboard_profile_data",
    ),
    path("remove_employees/", views.remove_employees, name="remove_employees"),
    path(
        "employees/", employee_list, name="employee_list"
    ),  # Updated to use new function
    path(
        "employees/archive/<int:personnel_id>/",
        views.archive_employee,
        name="archive_employee",
    ),
    path(
        "employees/restore/<int:personnel_id>/",
        views.restore_employee,
        name="restore_employee",
    ),
    path(
        "employees/delete/<int:personnel_id>/",
        views.delete_employee,
        name="delete_employee",
    ),
    path(
        "employees/archived/", archived_employees_list, name="archived_employees_list"
    ),
    path(
        "file_maintenance/",
        views.file_maintenance_dashboard,
        name="file_maintenance_dashboard",
    ),
    # Department Management
    path(
        "file_maintenance/departments/", views.department_list, name="department_list"
    ),
    path(
        "file_maintenance/departments/add/", views.department_add, name="department_add"
    ),
    path(
        "file_maintenance/departments/edit/<int:dept_id>/",
        views.department_edit,
        name="department_edit",
    ),
    path(
        "file_maintenance/departments/delete/<int:dept_id>/",
        views.department_delete,
        name="department_delete",
    ),
    # Shift Management
    path("file_maintenance/shifts/", views.shift_list, name="shift_list"),
    path("file_maintenance/shifts/add/", views.shift_add, name="shift_add"),
    path(
        "file_maintenance/shifts/<int:shift_id>/", views.shift_edit, name="shift_edit"
    ),
    path(
        "file_maintenance/shifts/delete/<int:shift_id>/",
        views.shift_delete,
        name="shift_delete",
    ),
    # Position Management
    path("file_maintenance/positions/", views.position_list, name="position_list"),
    path("file_maintenance/positions/add/", views.position_add, name="position_add"),
    path(
        "file_maintenance/positions/edit/<int:position_id>/",
        views.position_edit,
        name="position_edit",
    ),
    path(
        "file_maintenance/positions/delete/<int:position_id>/",
        views.position_delete,
        name="position_delete",
    ),
    # Employee Maintenance URLs - Updated to use new function
    path(
        "file_maintenance/employees/",
        views.employee_maintenance,
        name="employee_maintenance",
    ),
    path("file_maintenance/employees/add/", employee_add, name="employee_add"),
    path(
        "file_maintenance/employees/edit/<int:employee_id>/",
        views.employee_edit,
        name="employee_edit",
    ),
    path(
        "file_maintenance/employees/view/<int:employee_id>/",
        views.employee_view,
        name="employee_view",
    ),
    path(
        "file_maintenance/employees/delete/<int:employee_id>/",
        views.employee_delete,
        name="employee_delete",
    ),
    # Statutory Contributions Management
    path(
        "file_maintenance/statutory-contributions/",
        views.statutory_contributions_list,
        name="statutory_contributions_list",
    ),
    path(
        "file_maintenance/statutory-contributions/add/",
        views.statutory_contribution_add,
        name="statutory_contribution_add",
    ),
    path(
        "file_maintenance/statutory-contributions/edit/<int:contribution_id>/",
        views.statutory_contribution_edit,
        name="statutory_contribution_edit",
    ),
    path(
        "file_maintenance/statutory-contributions/delete/<int:contribution_id>/",
        views.statutory_contribution_delete,
        name="statutory_contribution_delete",
    ),
    # Reference Tables Management
    path(
        "file_maintenance/reference_tables/",
        views.reference_tables_list,
        name="reference_tables_list",
    ),
    path(
        "file_maintenance/reference_tables/edit/<int:ref_id>/",
        views.reference_table_edit,
        name="reference_table_edit",
    ),
    # Notifications API
    path("api/notifications/", views.notifications_list, name="notifications_list"),
    path(
        "api/notifications/<int:pk>/read/",
        views.notification_mark_read,
        name="notification_mark_read",
    ),
    path(
        "api/notifications/<int:pk>/unread/",
        views.notification_mark_unread,
        name="notification_mark_unread",
    ),
    path(
        "api/notifications/read-all/",
        views.notifications_mark_all_read,
        name="notifications_mark_all_read",
    ),
    # Biometric Fingerprint API
    path(
        "api/fingerprint/register/",
        views.register_fingerprint,
        name="register_fingerprint",
    ),
    path(
        "api/fingerprint/templates/",
        views.get_all_fingerprint_templates,
        name="get_fingerprint_templates",
    ),
    path(
        "api/fingerprint/delete/<int:employee_id>/",
        views.delete_fingerprint,
        name="delete_fingerprint",
    ),
    path(
        "api/fingerprint/image/<int:employee_id>/",
        views.get_fingerprint_image,
        name="get_fingerprint_image",
    ),
    path(
        "api/biometric/identify/", views.biometric_identify, name="biometric_identify"
    ),
    path(
        "api/biometric/time-inout/",
        views.biometric_time_inout,
        name="biometric_time_inout",
    ),
    path("biometric/station/", views.biometric_station, name="biometric_station"),
    path("biometric/test/", views.fingerprint_test, name="fingerprint_test"),
    # Employee Self-Service Fingerprint API
    path(
        "employee/fingerprint/test/",
        views.employee_fingerprint_test,
        name="employee_fingerprint_test",
    ),
    path(
        "employee/fingerprint/capture/",
        views.employee_fingerprint_capture,
        name="employee_fingerprint_capture",
    ),
    path(
        "employee/fingerprint/register/",
        views.employee_fingerprint_register,
        name="employee_fingerprint_register",
    ),
    path(
        "employee/fingerprint/attendance/",
        views.employee_fingerprint_attendance,
        name="employee_fingerprint_attendance",
    ),
    path(
        "employee/fingerprint/status/",
        views.employee_check_fingerprint_status,
        name="employee_fingerprint_status",
    ),
    path("logout/", views.user_logout, name="logout"),
]
