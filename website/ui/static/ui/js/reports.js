document.addEventListener('DOMContentLoaded', function() {
    // Initialize Flatpickr (guard if elements are absent)
    function initFlatpickrIfExists(selector, options) {
        const el = document.querySelector(selector);
        return el ? flatpickr(el, options) : null;
    }
    const dateFromPicker = initFlatpickrIfExists("#date-from", { dateFormat: "Y-m-d" });
    const dateToPicker = initFlatpickrIfExists("#date-to", { dateFormat: "Y-m-d" });

    // Semi-month calendar navigation state
    let currentStart = null; // Date
    let currentEnd = null;   // Date

    function lastDayOfMonth(d) {
        const dt = new Date(d.getFullYear(), d.getMonth() + 1, 0);
        dt.setHours(0,0,0,0);
        return dt;
    }

    function getSemiMonthlyRangeForDate(d) {
        const date = new Date(d.getFullYear(), d.getMonth(), d.getDate());
        date.setHours(0,0,0,0);
        if (date.getDate() <= 15) {
            return {
                start: new Date(date.getFullYear(), date.getMonth(), 1),
                end: new Date(date.getFullYear(), date.getMonth(), 15)
            };
        } else {
            return {
                start: new Date(date.getFullYear(), date.getMonth(), 16),
                end: lastDayOfMonth(date)
            };
        }
    }

    function setCurrentRange(start, end, {syncPickers=true} = {}) {
        currentStart = new Date(start.getTime());
        currentEnd = new Date(end.getTime());
        if (syncPickers) {
            if (dateFromPicker && dateFromPicker.setDate) dateFromPicker.setDate(formatYMD(currentStart), true);
            if (dateToPicker && dateToPicker.setDate) dateToPicker.setDate(formatYMD(currentEnd), true);
        }
    }

    function formatYMD(d) {
        const y = d.getFullYear();
        const m = String(d.getMonth() + 1).padStart(2, '0');
        const day = String(d.getDate()).padStart(2, '0');
        return `${y}-${m}-${day}`;
    }

    function moveRangePrev() {
        if (!currentStart || !currentEnd) return;
        let newStart, newEnd;
        if (currentStart.getDate() === 1) {
            // move to previous 16th - last day of previous month
            const prevMonth = new Date(currentStart.getFullYear(), currentStart.getMonth(), 0); // last day prev month
            newEnd = new Date(prevMonth.getFullYear(), prevMonth.getMonth(), prevMonth.getDate());
            newStart = new Date(prevMonth.getFullYear(), prevMonth.getMonth(), 16);
        } else {
            // move to 1st - 15th of same month
            newStart = new Date(currentStart.getFullYear(), currentStart.getMonth(), 1);
            newEnd = new Date(currentStart.getFullYear(), currentStart.getMonth(), 15);
        }
        setCurrentRange(newStart, newEnd);
        generateReport();
    }

    function moveRangeNext() {
        if (!currentStart || !currentEnd) return;
        let newStart, newEnd;
        if (currentStart.getDate() === 1) {
            // move to 16th - last day same month
            const monthRef = currentStart;
            newStart = new Date(monthRef.getFullYear(), monthRef.getMonth(), 16);
            newEnd = lastDayOfMonth(monthRef);
        } else {
            // move to next month 1st - 15th
            const nextMonth = new Date(currentStart.getFullYear(), currentStart.getMonth() + 1, 1);
            newStart = new Date(nextMonth.getFullYear(), nextMonth.getMonth(), 1);
            newEnd = new Date(nextMonth.getFullYear(), nextMonth.getMonth(), 15);
        }
        // Do not go beyond current semi-month period end
        const today = new Date(); today.setHours(0,0,0,0);
        const { start: curStart, end: curEnd } = getSemiMonthlyRangeForDate(today);
        if (newStart > curStart) { // beyond latest period start
            setCurrentRange(curStart, curEnd);
        } else {
            setCurrentRange(newStart, newEnd);
        }
        generateReport();
    }

    // Initialize attendance date pickers with default values
    const today = new Date();
    const firstDayOfMonth = new Date(today.getFullYear(), today.getMonth(), 1);
    const attendanceDateFromPicker = flatpickr("#attendance-date-from", {
        dateFormat: "Y-m-d",
        defaultDate: firstDayOfMonth
    });
    const attendanceDateToPicker = flatpickr("#attendance-date-to", {
        dateFormat: "Y-m-d",
        defaultDate: today
    });

    // Tab functionality
    const tabButtons = document.querySelectorAll('.tab-button');
    const tabPanels = document.querySelectorAll('.tab-panel');

    tabButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            e.preventDefault();
            const targetId = this.getAttribute('data-tab');

            tabButtons.forEach(item => item.classList.remove('active'));
            this.classList.add('active');

            tabPanels.forEach(panel => {
                panel.classList.remove('active');
            });

            const targetPanel = document.getElementById(targetId);
            if (targetPanel) {
                targetPanel.classList.add('active');

                // Auto-load data when switching to payroll summary tab
                if (targetId === 'payroll-summary') {
                    // Ensure report data loads when tab is activated
                    generateReport();
                } else if (targetId === 'analytics') {
                    // Initialize analytics dashboards when Analytics tab is opened
                    initAnalyticsDashboard(false);
                }
            }
        });
    });

    // Statutory Tab functionality
    const statutoryTabButtons = document.querySelectorAll('.statutory-tab-btn');
    const statutoryTabPanels = document.querySelectorAll('.statutory-tab-panel');

    statutoryTabButtons.forEach(button => {
        button.addEventListener('click', function(e) {
            e.preventDefault();
            const targetId = this.getAttribute('data-target');

            // Remove active class from all statutory tab buttons
            statutoryTabButtons.forEach(btn => btn.classList.remove('active'));
            this.classList.add('active');

            // Hide all statutory tab panels
            statutoryTabPanels.forEach(panel => {
                panel.classList.remove('active');
            });

            // Show target panel
            const targetPanel = document.getElementById(targetId);
            if (targetPanel) {
                targetPanel.classList.add('active');
            }
        });
    });

    const generateReportBtn = document.getElementById('generate-report-btn');
    const previousPeriodBtn = document.getElementById('previous-period-btn');
    const nextPeriodBtn = document.getElementById('next-period-btn');
    const payrollTableBody = document.getElementById('payroll-summary-tbody');
    const employeeFilter = document.getElementById('employee-filter');
    const departmentFilter = document.getElementById('department-filter');
    const dateRangeGroup = document.getElementById('date-range-picker');

    // Employee selection auto-department functionality
    if (employeeFilter) {
        employeeFilter.addEventListener('change', function() {
            const selectedOption = this.options[this.selectedIndex];

            if (selectedOption && selectedOption.value !== 'all') {
                // Use data attribute for faster selection
                const departmentId = selectedOption.getAttribute('data-department-id');
                if (departmentId && departmentFilter) {
                    departmentFilter.value = departmentId;
                }
            } else {
                // Reset department to "All Departments" when "All Employees" is selected
                if (departmentFilter) {
                    departmentFilter.value = 'all';
                }
            }
        });
    }

    // Generate Report Logic
    async function generateReport() {
        const employeeId = employeeFilter ? employeeFilter.value : 'all';
        const departmentId = departmentFilter ? departmentFilter.value : 'all';
        const startDate = (dateFromPicker && dateFromPicker.input) ? dateFromPicker.input.value : '';
        const endDate = (dateToPicker && dateToPicker.input) ? dateToPicker.input.value : '';

        // Construct URL with query parameters
        const url = new URL(`${window.location.origin}/api/reports/generate/`);
        url.searchParams.append('employee_id', employeeId);
        url.searchParams.append('department_id', departmentId);
        url.searchParams.append('pay_period', 'custom');

        // Always add date range since it's now always visible
        if (startDate) url.searchParams.append('start_date', startDate);
        if (endDate) url.searchParams.append('end_date', endDate);
        
        // Add cache-busting parameter to force fresh data from database
        url.searchParams.append('_t', new Date().getTime());

        setLoadingState(true);

        try {
            const response = await fetch(url, {
                method: 'GET',
                headers: {
                    'Accept': 'application/json',
                    'X-CSRFToken': getCsrfToken(),
                    'Cache-Control': 'no-cache, no-store, must-revalidate',
                    'Pragma': 'no-cache',
                    'Expires': '0'
                },
            });

            if (!response.ok) {
                const errorData = await response.json().catch(() => ({}));
                throw new Error(errorData.error || `HTTP error! status: ${response.status}`);
            }

            const data = await response.json();
            updateDashboard(data);

        } catch (error) {
            console.error('Error fetching report data:', error);
            showErrorMessage(error.message || 'Failed to generate report. Please check the console for details.');
        } finally {
            setLoadingState(false);
        }
    }

    // Helper function to get CSRF token
    function getCsrfToken() {
        const csrfToken = document.querySelector('[name=csrfmiddlewaretoken]');
        return csrfToken ? csrfToken.value : '';
    }

    // Update UI with fetched data
    function updateDashboard(data) {
        // Summary Cards
        if (data.summary_metrics) {
            const totalPayrollElement = document.getElementById('total-payroll-cost');
            const totalEmployeesElement = document.getElementById('total-employees-paid');
            const averageAttendanceElement = document.getElementById('average-attendance');
            const pendingLeavesElement = document.getElementById('pending-leaves');
            const totalNetPayElement = document.getElementById('total-net-pay');
            const totalDeductionsElement = document.getElementById('total-deductions');

            if (totalPayrollElement) {
                totalPayrollElement.textContent = data.summary_metrics.total_payroll_cost || '₱0.00';
            }
            if (totalEmployeesElement) {
                totalEmployeesElement.textContent = data.summary_metrics.total_employees_paid || '0';
            }
            if (averageAttendanceElement) {
                averageAttendanceElement.textContent = data.summary_metrics.average_attendance || 'N/A';
            }
            if (pendingLeavesElement) {
                pendingLeavesElement.textContent = data.summary_metrics.pending_leaves || 'N/A';
            }
            if (totalNetPayElement && data.summary_metrics.total_net_pay) {
                totalNetPayElement.textContent = data.summary_metrics.total_net_pay;
            }
            if (totalDeductionsElement && data.summary_metrics.total_deductions) {
                totalDeductionsElement.textContent = data.summary_metrics.total_deductions;
            }
        }

        // Always fetch pending leaves count for real-time updates
        fetchPendingLeavesCount();
        
        // Always fetch average attendance for real-time updates
        fetchAverageAttendance();

        // Payroll Table
        updatePayrollTable(data.payroll_summary || []);
    }

    // Function to fetch pending leaves count
    async function fetchPendingLeavesCount() {
        try {
            const url = new URL(`${window.location.origin}/api/reports/leave/`);
            url.searchParams.append('status', 'Pending');
            url.searchParams.append('_t', new Date().getTime()); // Cache-busting
            
            const response = await fetch(url, {
                method: 'GET',
                headers: { 
                    'Accept': 'application/json',
                    'Cache-Control': 'no-cache, no-store, must-revalidate'
                }
            });
            if (response.ok) {
                const data = await response.json();
                if (data.success && data.statistics) {
                    const pendingLeavesElement = document.getElementById('pending-leaves');
                    if (pendingLeavesElement) {
                        pendingLeavesElement.textContent = data.statistics.pending_requests || '0';
                    }
                }
            }
        } catch (error) {
            console.error('Error fetching pending leaves count:', error);
        }
    }

    // Function to fetch average attendance
    async function fetchAverageAttendance() {
        try {
            // Get attendance data for the current month to calculate average
            const today = new Date();
            const firstDayOfMonth = new Date(today.getFullYear(), today.getMonth(), 1);
            const startDate = formatDateForInput(firstDayOfMonth);
            const endDate = formatDateForInput(today);
            
            const url = new URL(`${window.location.origin}/api/reports/attendance/`);
            url.searchParams.append('employee_id', 'all');
            url.searchParams.append('start_date', startDate);
            url.searchParams.append('end_date', endDate);
            url.searchParams.append('_t', new Date().getTime()); // Cache-busting

            const response = await fetch(url, {
                method: 'GET',
                headers: { 
                    'Accept': 'application/json',
                    'Cache-Control': 'no-cache, no-store, must-revalidate'
                }
            });
            
            if (response.ok) {
                const data = await response.json();
                if (data.success && data.statistics) {
                    const averageAttendanceElement = document.getElementById('average-attendance');
                    if (averageAttendanceElement) {
                        if (data.statistics.average_attendance !== undefined) {
                            averageAttendanceElement.textContent = data.statistics.average_attendance;
                        } else if (data.statistics.total_records && data.statistics.total_present) {
                            // Calculate average attendance percentage if not provided
                            const attendanceRate = ((data.statistics.total_present / data.statistics.total_records) * 100).toFixed(1) + '%';
                            averageAttendanceElement.textContent = attendanceRate;
                        } else {
                            averageAttendanceElement.textContent = '0%';
                        }
                    }
                }
            }
        } catch (error) {
            console.error('Error fetching average attendance:', error);
        }
    }

    function updatePayrollTable(payrollData) {
        if (!payrollTableBody) return;

        payrollTableBody.innerHTML = '';
        if (payrollData && payrollData.length > 0) {
            payrollData.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.employee_id || 'N/A'}</td>
                    <td>${row.pay_period || 'N/A'}</td>
                    <td>
                        <span class="badge ${statusToClass(row.status)}">${row.status_display || row.status || '—'}</span>
                    </td>
                    <td class="text-right">₱${row.gross_pay || '0.00'}</td>
                    <td class="text-right">₱${row.deductions || '0.00'}</td>
                    <td class="text-right">₱${row.net_pay || '0.00'}</td>
                `;
                payrollTableBody.appendChild(tr);
            });
        } else {
            payrollTableBody.innerHTML = `
                <tr>
                    <td colspan="7" class="no-data">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">analytics</span>
                            <p>No payroll data found for the selected filters.</p>
                            <small>Try adjusting your filters or ensure payroll has been processed for the selected period.</small>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    // Map status to badge class
    function statusToClass(status) {
        const s = (status || '').toLowerCase();
        if (s === 'processed' || s === 'finalized') return 'badge-success';
        if (s === 'computed') return 'badge-warning';
        return 'badge-secondary';
    }

    // UI State Management
    function setLoadingState(isLoading) {
        const originalBtnHtml = '<span class="material-symbols-outlined">analytics</span> Generate Report';
        if (isLoading) {
            if (generateReportBtn) {
                generateReportBtn.disabled = true;
                generateReportBtn.innerHTML = '<span class="material-symbols-outlined">hourglass_empty</span> Generating...';
            }
            if (payrollTableBody) {
                payrollTableBody.innerHTML = '<tr><td colspan="7" class="no-data"><div class="empty-state"><span class="material-symbols-outlined">hourglass_empty</span><p>Loading report data...</p></div></td></tr>';
            }
        } else {
            if (generateReportBtn) {
                generateReportBtn.disabled = false;
                generateReportBtn.innerHTML = originalBtnHtml;
            }
        }
    }

    function showErrorMessage(message) {
        payrollTableBody.innerHTML = `<tr><td colspan="7" class="no-data"><div class="empty-state"><span class="material-symbols-outlined">error</span><p>${message}</p></div></td></tr>`;
    }

    // Reset filters functionality
    function resetFilters() {
        if (employeeFilter) employeeFilter.value = 'all';
        if (departmentFilter) departmentFilter.value = 'all';
        if (dateFromPicker && dateFromPicker.clear) dateFromPicker.clear();
        if (dateToPicker && dateToPicker.clear) dateToPicker.clear();

        // Regenerate report with reset filters
        generateReport();
    }

    // Event Listeners
    if (generateReportBtn) {
        generateReportBtn.addEventListener('click', generateReport);
    }
    if (previousPeriodBtn) previousPeriodBtn.addEventListener('click', moveRangePrev);
    if (nextPeriodBtn) nextPeriodBtn.addEventListener('click', moveRangeNext);

    const resetFiltersBtn = document.getElementById('reset-filters-btn');
    if (resetFiltersBtn) {
        resetFiltersBtn.addEventListener('click', resetFilters);
    }

    // Set initial state and load initial data
    const initialTab = document.querySelector('.tab-button[data-tab="payroll-summary"]');
    if (initialTab) {
        initialTab.click();
    }

    // Initialize current range to current semi-month period and sync pickers
    (function initRange() {
        const todayInit = new Date();
        const rng = getSemiMonthlyRangeForDate(todayInit);
        setCurrentRange(rng.start, rng.end);
    })();

    // Load initial report data for current period
    // Wait for date pickers to be ready before generating report
    setTimeout(() => {
        // Ensure date pickers have values before generating report
        if (dateFromPicker && dateToPicker) {
            generateReport();
        }
    }, 100);
    
    // Load initial dashboard metrics
    fetchAverageAttendance();

    // Attendance Report Functionality
    const generateAttendanceReportBtn = document.getElementById('generate-attendance-report');
    const attendanceEmployeeFilter = document.getElementById('attendance-employee-filter');
    const attendanceDateFromInput = document.getElementById('attendance-date-from');
    const attendanceDateToInput = document.getElementById('attendance-date-to');
    const attendanceTableBody = document.getElementById('attendance-table-body');
    const attendanceTableContainer = document.getElementById('attendance-table-container');
    const attendanceReportContent = document.getElementById('attendance-report-content');
    const attendanceStatistics = document.getElementById('attendance-statistics');

    function setAttendanceLoading(isLoading) {
        if (!generateAttendanceReportBtn || !attendanceTableBody) return;
        if (isLoading) {
            generateAttendanceReportBtn.disabled = true;
            generateAttendanceReportBtn.innerHTML = '<span class="material-symbols-outlined">hourglass_empty</span> Generating...';
            attendanceTableBody.innerHTML = `
                <tr>
                    <td colspan="9" class="no-data">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">hourglass_empty</span>
                            <p>Loading attendance data...</p>
                        </div>
                    </td>
                </tr>
            `;
        } else {
            generateAttendanceReportBtn.disabled = false;
            generateAttendanceReportBtn.innerHTML = '<span class="material-symbols-outlined">refresh</span> Generate Report';
        }
    }

    function populateAttendanceReport(rows, stats) {
        // Toggle visibility
        if (attendanceReportContent) attendanceReportContent.style.display = 'none';
        if (attendanceTableContainer) attendanceTableContainer.style.display = 'block';
        if (attendanceStatistics) attendanceStatistics.style.display = 'block';

        // Update statistics
        const setText = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
        if (stats) {
            setText('total-attendance-records', stats.total_records ?? 0);
            setText('total-present-days', stats.total_present ?? 0);
            setText('total-absent-days', stats.total_absent ?? 0);
            setText('total-late-days', stats.total_late ?? 0);
            setText('total-worked-hours', stats.total_worked_hours ?? '0.00');
            setText('total-overtime-hours', stats.total_overtime_hours ?? '0.00');
            
            // Update main dashboard Average Attendance
            if (stats.average_attendance !== undefined) {
                setText('average-attendance', stats.average_attendance);
            } else if (stats.total_records && stats.total_present) {
                // Calculate average attendance percentage if not provided
                const attendanceRate = ((stats.total_present / stats.total_records) * 100).toFixed(1) + '%';
                setText('average-attendance', attendanceRate);
            }
        }

        // Populate table
        if (!attendanceTableBody) return;
        attendanceTableBody.innerHTML = '';
        if (!rows || rows.length === 0) {
            attendanceTableBody.innerHTML = `
                <tr>
                    <td colspan="9" class="no-data">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">info</span>
                            <p>No attendance data found for the selected filters.</p>
                        </div>
                    </td>
                </tr>
            `;
            return;
        }

        rows.forEach(r => {
            const tr = document.createElement('tr');
            const statusBadge = `<span class="badge badge-${(r.status_class || 'secondary')}">${r.status || 'N/A'}</span>`;
            tr.innerHTML = `
                <td>${r.employee_id || '--'}</td>
                <td>${r.employee_name || 'N/A'}</td>
                <td>${r.date_display || r.date || 'N/A'}</td>
                <td>${r.shift || '--'}</td>
                <td>${r.time_in || '--'}</td>
                <td>${r.time_out || '--'}</td>
                <td>${statusBadge}</td>
                <td class="text-right">${r.worked_hours || '0.00'}</td>
                <td class="text-right">${r.overtime_hours || '0.00'}</td>
            `;
            attendanceTableBody.appendChild(tr);
        });
    }

    async function generateAttendanceReport() {
        const employeeId = attendanceEmployeeFilter ? attendanceEmployeeFilter.value : 'all';
        const startDate = attendanceDateFromInput ? attendanceDateFromInput.value : '';
        const endDate = attendanceDateToInput ? attendanceDateToInput.value : '';

        const params = new URLSearchParams();
        params.append('employee_id', employeeId || 'all');
        if (startDate) params.append('start_date', startDate);
        if (endDate) params.append('end_date', endDate);

        setAttendanceLoading(true);
        try {
            const res = await fetch(`/api/reports/attendance/?${params.toString()}`, {
                method: 'GET',
                headers: { 'Accept': 'application/json' }
            });
            if (!res.ok) throw new Error(`HTTP error! status: ${res.status}`);
            const data = await res.json();
            if (data && data.success) {
                populateAttendanceReport(data.attendance_data || [], data.statistics || null);
            } else {
                throw new Error(data.error || 'Failed to load attendance report');
            }
        } catch (err) {
            console.error('Error generating attendance report:', err);
            if (attendanceTableBody) {
                attendanceTableBody.innerHTML = `
                    <tr>
                        <td colspan="9" class="no-data">
                            <div class="empty-state">
                                <span class="material-symbols-outlined">error</span>
                                <p>${err.message || 'Error generating attendance report'}</p>
                            </div>
                        </td>
                    </tr>
                `;
            }
        } finally {
            setAttendanceLoading(false);
        }
    }

    if (generateAttendanceReportBtn) {
        generateAttendanceReportBtn.addEventListener('click', generateAttendanceReport);
    }

    // Attendance Navigation Functions
    function moveAttendanceRangePrev() {
        const fromInput = document.getElementById('attendance-date-from');
        const toInput = document.getElementById('attendance-date-to');
        
        if (fromInput && toInput && fromInput.value && toInput.value) {
            const fromDate = new Date(fromInput.value);
            const toDate = new Date(toInput.value);
            const rangeDays = Math.ceil((toDate - fromDate) / (1000 * 60 * 60 * 24));
            
            // Move range backward by the same number of days
            const newFromDate = new Date(fromDate);
            newFromDate.setDate(newFromDate.getDate() - rangeDays - 1);
            const newToDate = new Date(toDate);
            newToDate.setDate(newToDate.getDate() - rangeDays - 1);
            
            fromInput.value = formatDateForInput(newFromDate);
            toInput.value = formatDateForInput(newToDate);
            
            generateAttendanceReport();
        }
    }

    function moveAttendanceRangeNext() {
        const fromInput = document.getElementById('attendance-date-from');
        const toInput = document.getElementById('attendance-date-to');
        
        if (fromInput && toInput && fromInput.value && toInput.value) {
            const fromDate = new Date(fromInput.value);
            const toDate = new Date(toInput.value);
            const rangeDays = Math.ceil((toDate - fromDate) / (1000 * 60 * 60 * 24));
            
            // Don't move beyond today
            const today = new Date();
            const newToDate = new Date(toDate);
            newToDate.setDate(newToDate.getDate() + rangeDays + 1);
            
            if (newToDate <= today) {
                const newFromDate = new Date(fromDate);
                newFromDate.setDate(newFromDate.getDate() + rangeDays + 1);
                
                fromInput.value = formatDateForInput(newFromDate);
                toInput.value = formatDateForInput(newToDate);
                
                generateAttendanceReport();
            }
        }
    }

    function resetAttendanceFilters() {
        const fromInput = document.getElementById('attendance-date-from');
        const toInput = document.getElementById('attendance-date-to');
        const employeeFilter = document.getElementById('attendance-employee-filter');
        
        if (employeeFilter) employeeFilter.value = 'all';
        if (fromInput) fromInput.value = '';
        if (toInput) toInput.value = '';
        
        // Hide report and show placeholder
        if (attendanceReportContent) attendanceReportContent.style.display = 'block';
        if (attendanceTableContainer) attendanceTableContainer.style.display = 'none';
        if (attendanceStatistics) attendanceStatistics.style.display = 'none';
    }

    // Helper function to format date for input
    function formatDateForInput(date) {
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const day = String(date.getDate()).padStart(2, '0');
        return `${year}-${month}-${day}`;
    }

    // Attendance navigation event listeners
    const attendancePreviousBtn = document.getElementById('attendance-previous-period-btn');
    const attendanceNextBtn = document.getElementById('attendance-next-period-btn');
    const resetAttendanceFiltersBtn = document.getElementById('reset-attendance-filters-btn');

    if (attendancePreviousBtn) {
        attendancePreviousBtn.addEventListener('click', moveAttendanceRangePrev);
    }
    if (attendanceNextBtn) {
        attendanceNextBtn.addEventListener('click', moveAttendanceRangeNext);
    }
    if (resetAttendanceFiltersBtn) {
        resetAttendanceFiltersBtn.addEventListener('click', resetAttendanceFilters);
    }

    // Leave Report Functionality
    const generateLeaveReportBtn = document.getElementById('generate-leave-report');
    const leaveStatusFilter = document.getElementById('leave-status-filter');
    const leaveTypeFilter = document.getElementById('leave-type-filter');
    const leaveTableBody = document.getElementById('leave-table-body');
    const leaveTableContainer = document.getElementById('leave-table-container');
    const leaveStatistics = document.getElementById('leave-statistics');
    const leaveReportContent = document.getElementById('leave-report-content');

    // Leave report generation
    function generateLeaveReport() {
        const status = leaveStatusFilter ? leaveStatusFilter.value : 'all';
        const leaveType = leaveTypeFilter ? leaveTypeFilter.value : 'all';

        const params = new URLSearchParams({
            employee_id: 'all',
            department_id: 'all',
            status: status,
            leave_type: leaveType
        });

        fetch(`/api/reports/leave/?${params}`)
            .then(response => {
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                if (data.success) {
                    populateLeaveReport(data.data, data.statistics);
                } else {
                    console.error('Error generating leave report:', data.error);
                    alert('Error generating leave report: ' + (data.error || 'Unknown error'));
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Error generating leave report: ' + error.message);
            });
    }

    // Populate leave report table
    function populateLeaveReport(leaveData, statistics) {
        // Hide placeholder and show table
        if (leaveReportContent) {
            leaveReportContent.style.display = 'none';
        }
        if (leaveTableContainer) {
            leaveTableContainer.style.display = 'block';
        }
        if (leaveStatistics) {
            leaveStatistics.style.display = 'block';
        }

        // Update statistics
        if (statistics) {
            updateElement('total-leave-requests', statistics.total_requests);
            updateElement('pending-leave-requests', statistics.pending_requests);
            updateElement('approved-leave-requests', statistics.approved_requests);
            updateElement('rejected-leave-requests', statistics.rejected_requests);

            // Update main dashboard pending leaves
            updateElement('pending-leaves', statistics.pending_requests);
        }

        // Clear existing table data
        if (leaveTableBody) {
            leaveTableBody.innerHTML = '';

            if (leaveData.length === 0) {
                leaveTableBody.innerHTML = `
                    <tr>
                        <td colspan="9" class="text-center">No leave requests found</td>
                    </tr>
                `;
                return;
            }

            // Populate table with leave data
            leaveData.forEach(leave => {
                const row = document.createElement('tr');

                // Status badge styling
                let statusClass = 'badge-secondary';
                if (leave.status === 'Approved') statusClass = 'badge-success';
                else if (leave.status === 'Rejected') statusClass = 'badge-danger';
                else if (leave.status === 'Pending') statusClass = 'badge-warning';

                // Action buttons based on status
                let actionButtons = '';

                // View reason button (always available)
                const viewReasonBtn = `
                    <button class="btn btn-sm btn-info view-reason-btn" data-leave-id="${leave.id}"
                            data-employee-name="${leave.employee_name}"
                            data-leave-type="${leave.leave_type}"
                            data-duration="${leave.duration} day(s)"
                            data-dates="${leave.start_date} to ${leave.end_date}"
                            data-reason="${leave.reason || 'No reason provided'}"
                            title="View Reason">
                        <span class="material-symbols-outlined" style="font-size: 16px;">visibility</span>
                    </button>
                `;

                if (leave.status === 'Pending') {
                    actionButtons = `
                        ${viewReasonBtn}
                        <button class="btn btn-sm btn-success approve-leave-btn" data-leave-id="${leave.id}"
                                data-employee-name="${leave.employee_name}"
                                data-leave-type="${leave.leave_type}"
                                data-duration="${leave.duration} day(s)"
                                data-dates="${leave.start_date} to ${leave.end_date}"
                                data-reason="${leave.reason}">
                            Approve
                        </button>
                        <button class="btn btn-sm btn-danger reject-leave-btn" data-leave-id="${leave.id}"
                                data-employee-name="${leave.employee_name}"
                                data-leave-type="${leave.leave_type}"
                                data-duration="${leave.duration} day(s)"
                                data-dates="${leave.start_date} to ${leave.end_date}"
                                data-reason="${leave.reason}">
                            Reject
                        </button>
                    `;
                } else {
                    actionButtons = `${viewReasonBtn}`;
                }

                row.innerHTML = `
                    <td>${leave.employee_name}</td>
                    <td>${leave.department}</td>
                    <td>${leave.leave_type}</td>
                    <td>${leave.start_date}</td>
                    <td>${leave.end_date}</td>
                    <td>${leave.duration} day(s)</td>
                    <td><span class="badge ${statusClass}">${leave.status}</span></td>
                    <td>${leave.date_requested}</td>
                    <td>${actionButtons}</td>
                `;

                leaveTableBody.appendChild(row);
            });

            // Add event listeners for approve/reject buttons
            addLeaveActionListeners();
        }
    }

    // Add event listeners for leave action buttons
    function addLeaveActionListeners() {
        // View reason buttons
        document.querySelectorAll('.view-reason-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const leaveId = this.getAttribute('data-leave-id');
                const employeeName = this.getAttribute('data-employee-name');
                const leaveType = this.getAttribute('data-leave-type');
                const duration = this.getAttribute('data-duration');
                const dates = this.getAttribute('data-dates');
                const reason = this.getAttribute('data-reason');

                showViewReasonModal(leaveId, employeeName, leaveType, duration, dates, reason);
            });
        });

        // Approve buttons
        document.querySelectorAll('.approve-leave-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const leaveId = this.getAttribute('data-leave-id');
                const employeeName = this.getAttribute('data-employee-name');
                const leaveType = this.getAttribute('data-leave-type');
                const duration = this.getAttribute('data-duration');
                const dates = this.getAttribute('data-dates');
                const reason = this.getAttribute('data-reason');

                showApproveModal(leaveId, employeeName, leaveType, duration, dates, reason);
            });
        });

        // Reject buttons
        document.querySelectorAll('.reject-leave-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const leaveId = this.getAttribute('data-leave-id');
                const employeeName = this.getAttribute('data-employee-name');
                const leaveType = this.getAttribute('data-leave-type');
                const duration = this.getAttribute('data-duration');
                const dates = this.getAttribute('data-dates');
                const reason = this.getAttribute('data-reason');

                showRejectModal(leaveId, employeeName, leaveType, duration, dates, reason);
            });
        });
    }

    // Leave report event listener
    if (generateLeaveReportBtn) {
        generateLeaveReportBtn.addEventListener('click', generateLeaveReport);
    }

    // Modal functionality for leave approval/rejection
    const approveModal = document.getElementById('approveLeaveModal');
    const rejectModal = document.getElementById('rejectLeaveModal');
    const viewReasonModal = document.getElementById('viewReasonModal');
    let currentLeaveId = null;

    // Show view reason modal
    function showViewReasonModal(leaveId, employeeName, leaveType, duration, dates, reason) {
        document.getElementById('view-reason-employee-name').textContent = employeeName;
        document.getElementById('view-reason-leave-type').textContent = leaveType;
        document.getElementById('view-reason-duration').textContent = duration;
        document.getElementById('view-reason-dates').textContent = dates;
        document.getElementById('view-reason-text').textContent = reason || 'No reason provided';

        if (viewReasonModal) {
            viewReasonModal.style.display = 'block';
        }
    }

    // Show approve modal
    function showApproveModal(leaveId, employeeName, leaveType, duration, dates, reason) {
        currentLeaveId = leaveId;

        document.getElementById('approve-employee-name').textContent = employeeName;
        document.getElementById('approve-leave-type').textContent = leaveType;
        document.getElementById('approve-leave-duration').textContent = duration;
        document.getElementById('approve-leave-dates').textContent = dates;
        document.getElementById('approve-leave-reason').textContent = reason || 'No reason provided';

        if (approveModal) {
            approveModal.style.display = 'block';
        }
    }

    // Show reject modal
    function showRejectModal(leaveId, employeeName, leaveType, duration, dates, reason) {
        currentLeaveId = leaveId;

        document.getElementById('reject-employee-name').textContent = employeeName;
        document.getElementById('reject-leave-type').textContent = leaveType;
        document.getElementById('reject-leave-duration').textContent = duration;
        document.getElementById('reject-leave-dates').textContent = dates;
        document.getElementById('reject-leave-reason').textContent = reason || 'No reason provided';
        document.getElementById('rejection-reason').value = '';

        if (rejectModal) {
            rejectModal.style.display = 'block';
        }
    }

    // Close modals
    function closeModals() {
        if (approveModal) approveModal.style.display = 'none';
        if (rejectModal) rejectModal.style.display = 'none';
        if (viewReasonModal) viewReasonModal.style.display = 'none';
        currentLeaveId = null;
    }

    // Modal event listeners
    document.getElementById('closeApproveModal')?.addEventListener('click', closeModals);
    document.getElementById('cancelApproveBtn')?.addEventListener('click', closeModals);
    document.getElementById('closeRejectModal')?.addEventListener('click', closeModals);
    document.getElementById('cancelRejectBtn')?.addEventListener('click', closeModals);
    document.getElementById('closeViewReasonModal')?.addEventListener('click', closeModals);
    document.getElementById('closeViewReasonBtn')?.addEventListener('click', closeModals);

    // Approve leave
    document.getElementById('confirmApproveBtn')?.addEventListener('click', function() {
        if (currentLeaveId) {
            fetch(`/api/leave/approve/${currentLeaveId}/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                }
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('Leave request approved successfully');
                    closeModals();
                    generateLeaveReport(); // Refresh the report
                } else {
                    alert('Error approving leave: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Error approving leave');
            });
        }
    });

    // Reject leave
    document.getElementById('confirmRejectBtn')?.addEventListener('click', function() {
        const reason = document.getElementById('rejection-reason').value.trim();

        if (!reason) {
            alert('Please provide a reason for rejection');
            return;
        }

        if (currentLeaveId) {
            fetch(`/api/leave/reject/${currentLeaveId}/`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify({ reason: reason })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    alert('Leave request rejected successfully');
                    closeModals();
                    generateLeaveReport(); // Refresh the report
                } else {
                    alert('Error rejecting leave: ' + data.error);
                }
            })
            .catch(error => {
                console.error('Error:', error);
                alert('Error rejecting leave');
            });
        }
    });

    // Close modals when clicking outside
    window.addEventListener('click', function(event) {
        if (event.target === approveModal || event.target === rejectModal) {
            closeModals();
        }
    });

    // Helper function to update element content
    function updateElement(elementId, value) {
        const element = document.getElementById(elementId);
        if (element) {
            element.textContent = value;
        }
    }

    // CSRF token helper function
    function getCookie(name) {
        let cookieValue = null;
        if (document.cookie && document.cookie !== '') {
            const cookies = document.cookie.split(';');
            for (let i = 0; i < cookies.length; i++) {
                const cookie = cookies[i].trim();
                if (cookie.substring(0, name.length + 1) === (name + '=')) {
                    cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                    break;
                }
            }
        }
        return cookieValue;
    }

    // Statutory Reports Functions
    window.generateStatutoryReports = function() {
        const month = document.getElementById('statutory-month').value;
        const year = document.getElementById('statutory-year').value;

        if (!month || !year) {
            alert('Please select both month and year');
            return;
        }

        // Show loading state
        showStatutoryLoading(true);

        // Fetch statutory reports data
        fetch(`/api/reports/statutory/?month=${month}&year=${year}`)
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    alert('Error: ' + data.error);
                    return;
                }

                // Update all three reports
                updateSSSReport(data.sss_report || []);
                updatePhilHealthReport(data.philhealth_report || []);
                updatePagIBIGReport(data.pagibig_report || []);
            })
            .catch(error => {
                console.error('Error fetching statutory reports:', error);
                alert('An error occurred while generating reports');
            })
            .finally(() => {
                showStatutoryLoading(false);
            });
    };

    function updateSSSReport(data) {
        const tbody = document.getElementById('sss-report-tbody');
        if (!tbody) return;

        tbody.innerHTML = '';
        if (data && data.length > 0) {
            data.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.sss_number || 'N/A'}</td>
                    <td class="text-end">₱${row.monthly_salary || '0.00'}</td>
                    <td>${row.salary_bracket || 'N/A'}</td>
                    <td class="text-end">₱${row.employee_share || '0.00'}</td>
                    <td class="text-end">₱${row.employer_share || '0.00'}</td>
                    <td class="text-end">₱${row.total_contribution || '0.00'}</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            tbody.innerHTML = `
                <tr>
                    <td colspan="7" class="text-center py-5">
                        <div class="empty-state">
                            <i class="fas fa-info-circle text-muted mb-3" style="font-size: 3rem;"></i>
                            <p class="text-muted mb-0">No SSS contribution data found for the selected period</p>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    function updatePhilHealthReport(data) {
        const tbody = document.getElementById('philhealth-report-tbody');
        if (!tbody) return;

        tbody.innerHTML = '';
        if (data && data.length > 0) {
            data.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.philhealth_number || 'N/A'}</td>
                    <td class="text-end">₱${row.monthly_salary || '0.00'}</td>
                    <td class="text-end">₱${row.employee_share || '0.00'}</td>
                    <td class="text-end">₱${row.employer_share || '0.00'}</td>
                    <td class="text-end">₱${row.total_contribution || '0.00'}</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="text-center py-5">
                        <div class="empty-state">
                            <i class="fas fa-info-circle text-muted mb-3" style="font-size: 3rem;"></i>
                            <p class="text-muted mb-0">No PhilHealth contribution data found for the selected period</p>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    function updatePagIBIGReport(data) {
        const tbody = document.getElementById('pagibig-report-tbody');
        if (!tbody) return;

        tbody.innerHTML = '';
        if (data && data.length > 0) {
            data.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.pagibig_number || 'N/A'}</td>
                    <td class="text-end">₱${row.employee_share || '100.00'}</td>
                    <td class="text-end">₱${row.employer_share || '100.00'}</td>
                    <td class="text-end">₱${row.total_contribution || '200.00'}</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            tbody.innerHTML = `
                <tr>
                    <td colspan="5" class="text-center py-5">
                        <div class="empty-state">
                            <i class="fas fa-info-circle text-muted mb-3" style="font-size: 3rem;"></i>
                            <p class="text-muted mb-0">No Pag-IBIG contribution data found for the selected period</p>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    function showStatutoryLoading(isLoading) {
        const generateBtn = document.querySelector('button[onclick="generateStatutoryReports()"]');
        if (generateBtn) {
            if (isLoading) {
                generateBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Generating...';
                generateBtn.disabled = true;
            } else {
                generateBtn.innerHTML = '<i class="fas fa-sync-alt me-2"></i>Generate Reports';
                generateBtn.disabled = false;
            }
        }
    }

    window.exportStatutoryReport = function(reportType, format) {
        const month = document.getElementById('statutory-month').value;
        const year = document.getElementById('statutory-year').value;

        if (!month || !year) {
            alert('Please generate reports first by selecting month and year');
            return;
        }

        // Create download URL
        const url = `/api/reports/statutory/export/?type=${reportType}&format=${format}&month=${month}&year=${year}`;

        // Create temporary link and trigger download
        const link = document.createElement('a');
        link.href = url;
        link.download = `${reportType}_report_${year}_${month.padStart(2, '0')}.${format}`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    };

    // Auto-load payroll summary data function
    function loadPayrollSummaryData() {
        console.log('Loading payroll summary data...');

        // Check if we have payroll data available
        const hasPayrollData = document.querySelector('#payroll-summary-tbody');
        if (!hasPayrollData) return;

        // Show loading state
        hasPayrollData.innerHTML = `
            <tr>
                <td colspan="6" class="no-data">
                    <div class="empty-state">
                        <span class="material-symbols-outlined">hourglass_empty</span>
                        <p>Loading payroll data...</p>
                        <small>Please wait while we fetch the latest payroll information.</small>
                    </div>
                </td>
            </tr>
        `;

        // Fetch payroll data from the API
        fetch('/api/reports/generate/?pay_period=current', {
            method: 'GET',
            headers: {
                'Accept': 'application/json',
                'X-CSRFToken': getCsrfToken(),
            },
        })
        .then(response => {
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            return response.json();
        })
        .then(data => {
            console.log('Payroll data received:', data);
            updatePayrollSummaryTable(data.payroll_summary || []);
        })
        .catch(error => {
            console.error('Error loading payroll data:', error);
            hasPayrollData.innerHTML = `
                <tr>
                    <td colspan="6" class="no-data">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">error</span>
                            <p>Error loading payroll data</p>
                            <small>Please try refreshing the page or contact support.</small>
                        </div>
                    </td>
                </tr>
            `;
        });
    }

    // Update payroll summary table with data
    function updatePayrollSummaryTable(payrollData) {
        const tbody = document.getElementById('payroll-summary-tbody');
        if (!tbody) return;

        tbody.innerHTML = '';

        if (payrollData && payrollData.length > 0) {
            payrollData.forEach(row => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.employee_id || 'N/A'}</td>
                    <td>${row.pay_period || 'N/A'}</td>
                    <td class="text-right">₱${row.gross_pay || '0.00'}</td>
                    <td class="text-right">₱${row.deductions || '0.00'}</td>
                    <td class="text-right">₱${row.net_pay || '0.00'}</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            tbody.innerHTML = `
                <tr>
                    <td colspan="6" class="no-data">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">info</span>
                            <p>No payroll data found</p>
                            <small>Process payroll computations to see data here.</small>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    // Auto-load payroll summary data if we're on the payroll summary tab
    const payrollTab = document.querySelector('[data-tab="payroll-summary"]');
    if (payrollTab && payrollTab.classList.contains('active')) {
        loadPayrollSummaryData();
    }

    // ==========================
    // Analytics Dashboard (Charts)
    // ==========================
    let analyticsCharts = {
        payrollCost: null,
        attendanceByDept: null,
        overtimeByDept: null,
        leaveType: null,
    };
    let analyticsInitialized = false;

    function destroyChart(chart) {
        try { chart && chart.destroy && chart.destroy(); } catch (_) {}
    }

    function getCtx(id) {
        const el = document.getElementById(id);
        return el ? el.getContext('2d') : null;
    }

    // Helpers for charts
    function getPalette(n) {
        const base = ['#3b82f6','#10b981','#f59e0b','#ef4444','#8b5cf6','#06b6d4','#84cc16','#f97316'];
        const out = [];
        for (let i=0;i<n;i++) out.push(base[i % base.length]);
        return out;
    }

    function clearEmptyMessage(container) {
        const msg = container?.querySelector('.chart-empty');
        if (msg) msg.remove();
    }

    function showEmptyMessage(container, message) {
        if (!container) return;
        clearEmptyMessage(container);
        const d = document.createElement('div');
        d.className = 'chart-empty';
        d.style.position = 'absolute';
        d.style.inset = '0';
        d.style.display = 'flex';
        d.style.alignItems = 'center';
        d.style.justifyContent = 'center';
        d.style.color = '#6b7280';
        d.style.fontSize = '0.9rem';
        d.textContent = message || 'No data';
        container.appendChild(d);
    }

    // Compute semi-month range from Analytics controls
    function getAnalyticsRangeFromControls() {
        const monthEl = document.getElementById('analytics-month');
        const periodEl = document.getElementById('analytics-period');
        const today = new Date();
        let ym = monthEl && monthEl.value ? monthEl.value : `${today.getFullYear()}-${String(today.getMonth()+1).padStart(2,'0')}`;
        let per = periodEl && periodEl.value ? periodEl.value : (today.getDate() <= 15 ? 'first' : 'second');
        const [yStr, mStr] = ym.split('-');
        const y = parseInt(yStr, 10);
        const m = parseInt(mStr, 10) - 1; // 0-based
        const start = new Date(y, m, per === 'first' ? 1 : 16);
        const end = per === 'first' ? new Date(y, m, 15) : lastDayOfMonth(new Date(y, m, 1));
        return { start: formatYMD(start), end: formatYMD(end) };
    }

    function setAnalyticsControls(ymStr, period) {
        const monthEl = document.getElementById('analytics-month');
        const periodEl = document.getElementById('analytics-period');
        if (monthEl) monthEl.value = ymStr;
        if (periodEl) periodEl.value = period;
    }

    function analyticsControlsToDateRange() {
        const rng = getAnalyticsRangeFromControls();
        return { start: new Date(rng.start), end: new Date(rng.end) };
    }

    function analyticsMovePrev() {
        const monthEl = document.getElementById('analytics-month');
        const periodEl = document.getElementById('analytics-period');
        if (!monthEl || !periodEl) return;
        const [yStr, mStr] = (monthEl.value || '').split('-');
        let y = parseInt(yStr || '0', 10);
        let m = parseInt(mStr || '1', 10); // 1-based for ym string
        let per = periodEl.value || 'first';
        if (per === 'second') {
            per = 'first';
        } else {
            // go to previous month, second half
            m -= 1;
            if (m < 1) { m = 12; y -= 1; }
            per = 'second';
        }
        const ym = `${y}-${String(m).padStart(2,'0')}`;
        setAnalyticsControls(ym, per);
        initAnalyticsDashboard(true);
    }

    function analyticsMoveNext() {
        const monthEl = document.getElementById('analytics-month');
        const periodEl = document.getElementById('analytics-period');
        if (!monthEl || !periodEl) return;
        const [yStr, mStr] = (monthEl.value || '').split('-');
        let y = parseInt(yStr || '0', 10);
        let m = parseInt(mStr || '1', 10); // 1-based for ym string
        let per = periodEl.value || 'first';
        if (per === 'first') {
            per = 'second';
        } else {
            m += 1;
            if (m > 12) { m = 1; y += 1; }
            per = 'first';
        }
        // Guard: do not go past current semi-month period
        const today = new Date(); today.setHours(0,0,0,0);
        const cur = getSemiMonthlyRangeForDate(today);
        const newStart = new Date(y, m-1, per === 'first' ? 1 : 16);
        if (newStart > cur.start) {
            setAnalyticsControls(`${cur.start.getFullYear()}-${String(cur.start.getMonth()+1).padStart(2,'0')}`, cur.start.getDate() === 1 ? 'first' : 'second');
        } else {
            const ym = `${y}-${String(m).padStart(2,'0')}`;
            setAnalyticsControls(ym, per);
        }
        initAnalyticsDashboard(true);
    }

    // Initialize default picker values for Analytics
    (function initAnalyticsPickersDefaults() {
        const monthEl = document.getElementById('analytics-month');
        const periodEl = document.getElementById('analytics-period');
        if (monthEl) {
            const d = new Date();
            monthEl.value = `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}`;
        }
        if (periodEl) {
            const d = new Date();
            periodEl.value = d.getDate() <= 15 ? 'first' : 'second';
        }
    })();

    // Fetch real analytics data from the backend
    async function fetchAnalyticsData() {
        const url = new URL(`${window.location.origin}/api/analytics/dashboard/`);
        const range = getAnalyticsRangeFromControls();
        if (range.start) url.searchParams.append('start_date', range.start);
        if (range.end) url.searchParams.append('end_date', range.end);
        // Include statuses so distribution reflects all records in range by default
        url.searchParams.append('statuses', 'Approved,Pending,Rejected');
        const res = await fetch(url, { headers: { 'Accept': 'application/json' } });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!data.success) throw new Error(data.error || 'Failed to load analytics');
        return {
            payrollCost: data.payroll_cost,
            attendanceByDept: data.attendance_by_dept,
            overtimeByDept: data.overtime_by_dept,
            leaveTypeDistribution: data.leave_distribution,
            topOvertimeEmployees: data.top_overtime_employees,
            deptPayrollHeatmap: data.dept_payroll_heatmap,
        };
    }

    function renderTopOvertimeTable(rows) {
        const tbody = document.getElementById('top-overtime-tbody');
        if (!tbody) return;
        tbody.innerHTML = '';
        if (!rows || rows.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" class="text-center py-3 text-muted">No overtime data</td></tr>';
            return;
        }
        rows.slice(0, 10).forEach((r, idx) => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${idx + 1}</td>
                <td>${r.employee}</td>
                <td>${r.department}</td>
                <td class="text-end">${r.hours}</td>
            `;
            tbody.appendChild(tr);
        });
    }

    function colorBucket(val, min, max) {
        if (min === max) return '#93c5fd';
        const ratio = (val - min) / (max - min);
        if (ratio < 0.25) return '#dbeafe';
        if (ratio < 0.5) return '#93c5fd';
        if (ratio < 0.75) return '#3b82f6';
        return '#1d4ed8';
    }

    function renderHeatmap(containerId, items) {
        const container = document.getElementById(containerId);
        if (!container) return;
        container.innerHTML = '';
        if (!items || items.length === 0) {
            container.innerHTML = '<div class="text-muted">No data</div>';
            return;
        }
        const values = items.map(i => i.net_pay || 0);
        const min = Math.min(...values);
        const max = Math.max(...values);
        items.forEach(i => {
            const cell = document.createElement('div');
            cell.className = 'heatmap-cell';
            const bg = colorBucket(i.net_pay || 0, min, max);
            cell.style.background = bg;
            cell.style.color = '#0b1023';
            cell.innerHTML = `
                <span class="label">${i.department}</span>
                <span class="value">₱${(i.net_pay || 0).toLocaleString()}</span>
            `;
            container.appendChild(cell);
        });
    }

    function initAnalyticsDashboard(force = false) {
        if (analyticsInitialized && !force) return;
        const hasCanvases = (
            document.getElementById('payrollCostChart') &&
            document.getElementById('attendanceByDeptChart') &&
            document.getElementById('overtimeByDeptChart') &&
            document.getElementById('leaveTypeChart')
        );
        if (!hasCanvases) return;

        fetchAnalyticsData().then(data => {
            // Destroy previous charts (if any)
            destroyChart(analyticsCharts.payrollCost);
            destroyChart(analyticsCharts.attendanceByDept);
            destroyChart(analyticsCharts.overtimeByDept);
            destroyChart(analyticsCharts.leaveType);

            // Payroll Cost Trends (Line)
            const payrollCtx = getCtx('payrollCostChart');
            if (payrollCtx) {
                analyticsCharts.payrollCost = new Chart(payrollCtx, {
                    type: 'line',
                    data: {
                        labels: data.payrollCost.labels,
                        datasets: [{
                            label: 'Total Payroll Cost',
                            data: data.payrollCost.values,
                            borderColor: '#2563eb',
                            backgroundColor: 'rgba(37, 99, 235, 0.15)',
                            fill: true,
                            tension: 0.3,
                        }]
                    },
                    options: {
                        plugins: { legend: { display: false } },
                        maintainAspectRatio: false,
                        scales: {
                            y: { ticks: { callback: v => `₱${Number(v).toLocaleString()}` } },
                            x: { ticks: { maxRotation: 0, autoSkip: true } }
                        }
                    }
                });
            }

            // Attendance Rate by Department (Bar)
            const attCtx = getCtx('attendanceByDeptChart');
            if (attCtx) {
                analyticsCharts.attendanceByDept = new Chart(attCtx, {
                    type: 'bar',
                    data: {
                        labels: data.attendanceByDept.labels,
                        datasets: [{
                            label: 'Attendance %',
                            data: data.attendanceByDept.rates,
                            backgroundColor: '#10b981'
                        }]
                    },
                    options: {
                        maintainAspectRatio: false,
                        plugins: { legend: { display: false } },
                        scales: { y: { beginAtZero: true, max: 100, ticks: { callback: v => `${v}%` } } }
                    }
                });
            }

            // Overtime Hours by Department (Stacked Bar)
            const otCtx = getCtx('overtimeByDeptChart');
            if (otCtx) {
                analyticsCharts.overtimeByDept = new Chart(otCtx, {
                    type: 'bar',
                    data: {
                        labels: data.overtimeByDept.labels,
                        datasets: [
                            { label: 'Weekday', data: data.overtimeByDept.weekday, backgroundColor: '#f59e0b' },
                            { label: 'Weekend', data: data.overtimeByDept.weekend, backgroundColor: '#ef4444' },
                            { label: 'Holiday', data: data.overtimeByDept.holiday, backgroundColor: '#8b5cf6' },
                        ]
                    },
                    options: {
                        maintainAspectRatio: false,
                        plugins: { legend: { position: 'top' } },
                        responsive: true,
                        scales: { x: { stacked: true }, y: { stacked: true, beginAtZero: true } }
                    }
                });
            }

            // Leave Type Distribution (Pie)
            const leaveCtx = getCtx('leaveTypeChart');
            if (leaveCtx) {
                const labels = data.leaveTypeDistribution.labels || [];
                const values = (data.leaveTypeDistribution.values || []).map(v => Number(v) || 0);
                const total = values.reduce((a,b)=>a+b,0);
                const container = leaveCtx.canvas.parentElement;
                clearEmptyMessage(container);
                if (total <= 0) {
                    destroyChart(analyticsCharts.leaveType);
                    showEmptyMessage(container, 'No leave data in range');
                } else {
                    analyticsCharts.leaveType = new Chart(leaveCtx, {
                        type: 'pie',
                        data: {
                            labels,
                            datasets: [{
                                data: values,
                                backgroundColor: getPalette(labels.length),
                                reqs: (data.leaveTypeDistribution.requests || [])
                            }]
                        },
                        options: {
                            maintainAspectRatio: false,
                            plugins: {
                                legend: { position: 'bottom' },
                                tooltip: {
                                    callbacks: {
                                        label: function(ctx) {
                                            const d = ctx.dataset;
                                            const label = ctx.label || '';
                                            const val = ctx.parsed || 0;
                                            const reqs = Array.isArray(d.reqs) ? (d.reqs[ctx.dataIndex] || 0) : 0;
                                            return `${label}: ${val} day${val===1?'':'s'} (${reqs} request${reqs===1?'':'s'})`;
                                        }
                                    }
                                }
                            }
                        }
                    });
                }
            }

            // Top OT table
            renderTopOvertimeTable(data.topOvertimeEmployees);

            // Heatmap
            renderHeatmap('dept-payroll-heatmap', data.deptPayrollHeatmap);

            analyticsInitialized = true;
        }).catch(err => {
            console.error('Error rendering analytics:', err);
        });
    }

    // Refresh button for analytics
    document.getElementById('refresh-analytics')?.addEventListener('click', function() {
        initAnalyticsDashboard(true);
    });

    // Auto-apply when changing Analytics pickers
    const analyticsMonth = document.getElementById('analytics-month');
    const analyticsPeriod = document.getElementById('analytics-period');
    if (analyticsMonth) analyticsMonth.addEventListener('change', () => initAnalyticsDashboard(true));
    if (analyticsPeriod) analyticsPeriod.addEventListener('change', () => initAnalyticsDashboard(true));
    const analyticsPrevBtn = document.getElementById('analytics-prev');
    const analyticsNextBtn = document.getElementById('analytics-next');
    if (analyticsPrevBtn) analyticsPrevBtn.addEventListener('click', analyticsMovePrev);
    if (analyticsNextBtn) analyticsNextBtn.addEventListener('click', analyticsMoveNext);

    // ============================
    // End of Year Report Functions
    // ============================
    window.generateEndOfYearReport = function() {
        const employeeId = document.getElementById('eoy-employee-filter')?.value || 'all';
        const departmentId = document.getElementById('eoy-department-filter')?.value || 'all';
        const year = document.getElementById('eoy-year-filter')?.value || new Date().getFullYear();

        // Show loading state
        const generateBtn = document.getElementById('generate-eoy-report');
        if (generateBtn) {
            generateBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Generating...';
            generateBtn.disabled = true;
        }

        // Construct URL with cache-busting
        const url = new URL(`${window.location.origin}/api/reports/end-of-year/`);
        url.searchParams.append('employee_id', employeeId);
        url.searchParams.append('department_id', departmentId);
        url.searchParams.append('year', year);
        url.searchParams.append('_t', new Date().getTime()); // Cache-busting

        // Fetch End of Year report data
        fetch(url, {
            headers: {
                'Cache-Control': 'no-cache, no-store, must-revalidate'
            }
        })
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    alert('Error: ' + data.error);
                    return;
                }

                // Update statistics
                updateEndOfYearStatistics(data.summary);

                // Update table
                updateEndOfYearTable(data.report_data);

                // Show table and statistics
                document.getElementById('eoy-statistics').style.display = 'block';
                document.getElementById('eoy-report-content').style.display = 'none';
                document.getElementById('eoy-table-container').style.display = 'block';
            })
            .catch(error => {
                console.error('Error fetching End of Year report:', error);
                alert('An error occurred while generating the report');
            })
            .finally(() => {
                if (generateBtn) {
                    generateBtn.innerHTML = '<span class="material-symbols-outlined">refresh</span> Generate Report';
                    generateBtn.disabled = false;
                }
            });
    };

    function updateEndOfYearStatistics(summary) {
        document.getElementById('eoy-total-employees').textContent = summary.total_employees || 0;
        document.getElementById('eoy-total-gross').textContent = summary.total_gross_pay || '₱0.00';
        document.getElementById('eoy-total-deductions').textContent = summary.total_deductions || '₱0.00';
        document.getElementById('eoy-total-net').textContent = summary.total_net_pay || '₱0.00';
    }

    function updateEndOfYearTable(reportData) {
        const tbody = document.getElementById('eoy-table-body');
        if (!tbody) return;

        tbody.innerHTML = '';

        if (reportData && reportData.length > 0) {
            reportData.forEach(row => {
                const tr = document.createElement('tr');
                
                // Build AI flags HTML if present
                let aiContent = '';
                if (row.ai_score !== undefined) {
                    const scoreColor = row.ai_score >= 80 ? '#10b981' : row.ai_score >= 60 ? '#f59e0b' : '#ef4444';
                    aiContent = `
                        <div style="display: flex; align-items: center; gap: 8px;">
                            <span style="font-weight: bold; color: ${scoreColor};">${row.ai_score}/100</span>
                    `;
                    
                    if (row.ai_flags && row.ai_flags.length > 0) {
                        aiContent += `<span title="${row.ai_flags.map(f => f.message).join(', ')}" style="cursor: help; color: #6b7280;">⚠️ ${row.ai_flags.length}</span>`;
                    }
                    aiContent += '</div>';
                }
                
                tr.innerHTML = `
                    <td>${row.employee_id || 'N/A'}</td>
                    <td>${row.employee_name || 'N/A'}</td>
                    <td>${row.department || 'N/A'}</td>
                    <td class="text-right">₱${row.total_gross_pay || '0.00'}</td>
                    <td class="text-right">₱${row.total_deductions || '0.00'}</td>
                    <td class="text-right">₱${row.total_benefits || '0.00'}</td>
                    <td class="text-right">₱${row.total_net_pay || '0.00'}</td>
                    <td class="text-center">${row.payroll_periods || 0}</td>
                    <td>${aiContent}</td>
                `;
                tbody.appendChild(tr);
            });
        } else {
            tbody.innerHTML = `
                <tr>
                    <td colspan="9" class="text-center py-5">
                        <div class="empty-state">
                            <span class="material-symbols-outlined">info</span>
                            <p>No payroll data found for the selected filters</p>
                        </div>
                    </td>
                </tr>
            `;
        }
    }

    window.resetEndOfYearFilters = function() {
        document.getElementById('eoy-employee-filter').value = 'all';
        document.getElementById('eoy-department-filter').value = 'all';
        document.getElementById('eoy-year-filter').value = new Date().getFullYear();
        
        // Hide report and show placeholder
        document.getElementById('eoy-statistics').style.display = 'none';
        document.getElementById('eoy-report-content').style.display = 'block';
        document.getElementById('eoy-table-container').style.display = 'none';
    };

    window.exportEndOfYearReport = function(format) {
        const employeeId = document.getElementById('eoy-employee-filter')?.value || 'all';
        const departmentId = document.getElementById('eoy-department-filter')?.value || 'all';
        const year = document.getElementById('eoy-year-filter')?.value || new Date().getFullYear();

        if (!employeeId || !departmentId || !year) {
            alert('Please generate the report first');
            return;
        }

        // Create download URL
        const url = `/api/reports/end-of-year/export/?format=${format}&employee_id=${employeeId}&department_id=${departmentId}&year=${year}`;

        // Create temporary link and trigger download
        const link = document.createElement('a');
        link.href = url;
        link.download = `end_of_year_report_${year}.${format}`;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    };

    // End of Year Report Event Listeners
    document.getElementById('generate-eoy-report')?.addEventListener('click', generateEndOfYearReport);
    document.getElementById('reset-eoy-filters')?.addEventListener('click', resetEndOfYearFilters);
    document.getElementById('export-eoy-pdf')?.addEventListener('click', function() {
        exportEndOfYearReport('pdf');
    });
    document.getElementById('export-eoy-excel')?.addEventListener('click', function() {
        exportEndOfYearReport('csv');
    });

});
