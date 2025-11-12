document.addEventListener('DOMContentLoaded', function () {
    // --- DOM Elements ---
    const calendarWrapper = document.querySelector('.calendar-wrapper');
    const customEventDateInput = document.getElementById('custom_event_date');
    const customEventTitleInput = document.getElementById('custom_event_title');
    const monthSelect = document.getElementById('month-select');
    const yearSelect = document.getElementById('year-select');
    const filterCheckboxes = document.querySelectorAll('input[name="event-filter"]');

    // --- State ---
    let currentYear, currentMonth;
    if (calendarWrapper.dataset.year && calendarWrapper.dataset.month) {
        currentYear = parseInt(calendarWrapper.dataset.year, 10);
        currentMonth = parseInt(calendarWrapper.dataset.month, 10);
    }
    let isUpdating = false;
    let csrftoken = getCookie('csrftoken');

    // --- Helper Functions ---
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

    function refreshCalendar() {
        if (isUpdating || isNaN(currentYear) || isNaN(currentMonth)) return;
        const monthStr = currentMonth.toString().padStart(2, '0');
        const url = `/ajax/calendar/?month=${currentYear}-${monthStr}`;
        updateCalendar(url);
        loadCurrentPayrollDates();
    }

    function updateNavigationUrls() {
        // Calculate previous month
        let prevYear = currentYear;
        let prevMonth = currentMonth - 1;
        if (prevMonth < 1) {
            prevMonth = 12;
            prevYear = currentYear - 1;
        }

        // Calculate next month
        let nextYear = currentYear;
        let nextMonth = currentMonth + 1;
        if (nextMonth > 12) {
            nextMonth = 1;
            nextYear = currentYear + 1;
        }

        // Format months with zero padding
        const prevMonthStr = prevMonth.toString().padStart(2, '0');
        const nextMonthStr = nextMonth.toString().padStart(2, '0');

        // Update navigation button URLs
        const prevBtn = document.querySelector('.nav-btn.prev-btn');
        const nextBtn = document.querySelector('.nav-btn.next-btn');

        if (prevBtn) {
            prevBtn.setAttribute('data-nav-url', `/ajax/calendar/?month=${prevYear}-${prevMonthStr}`);
        }
        if (nextBtn) {
            nextBtn.setAttribute('data-nav-url', `/ajax/calendar/?month=${nextYear}-${nextMonthStr}`);
        }
    }

    function loadCurrentPayrollDates() {
        const container = document.getElementById('currentPayrollDatesBar');
        if (!container) return;

        container.innerHTML = '<div class="payroll-dates-loading"><i class="fas fa-spinner fa-spin me-1"></i>Loading...</div>';

        fetch(`/api/payroll_dates/?year=${currentYear}&month=${currentMonth}`)
            .then(response => response.json())
            .then(data => {
                if (data.status === 'success') {
                    let html = '';

                    // Display paydays horizontally
                    if (data.paydays.length > 0) {
                        html += '<div class="payroll-horizontal-group">';
                        html += '<div class="payroll-horizontal-title"><i class="fas fa-money-bill-wave me-1"></i>Paydays:</div>';
                        html += '<div class="payroll-horizontal-items">';
                        data.paydays.forEach(payday => {
                            html += `<span class="payroll-horizontal-item payday-horizontal">Day ${payday.day}</span>`;
                        });
                        html += '</div></div>';
                    }

                    // Display cutoffs horizontally
                    if (data.cutoffs.length > 0) {
                        html += '<div class="payroll-horizontal-group">';
                        html += '<div class="payroll-horizontal-title"><i class="fas fa-calendar-times me-1"></i>Cutoffs:</div>';
                        html += '<div class="payroll-horizontal-items">';
                        data.cutoffs.forEach(cutoff => {
                            html += `<span class="payroll-horizontal-item cutoff-horizontal">Day ${cutoff.day}</span>`;
                        });
                        html += '</div></div>';
                    }

                    if (html === '') {
                        html = '<div class="no-payroll-dates-horizontal"><i class="fas fa-info-circle me-1"></i>No payroll dates set for this month.</div>';
                    }

                    container.innerHTML = html;
                } else {
                    container.innerHTML = '<div class="payroll-dates-error"><i class="fas fa-exclamation-triangle me-1"></i>Error loading payroll dates.</div>';
                }
            })
            .catch(error => {
                console.error('Error loading payroll dates:', error);
                container.innerHTML = '<div class="payroll-dates-error"><i class="fas fa-exclamation-triangle me-1"></i>Failed to load payroll dates.</div>';
            });
    }

    function updateCalendar(url) {
        if (isUpdating) return;
        isUpdating = true;
        calendarWrapper.style.opacity = '0.6';

        fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest', 'Cache-Control': 'no-cache' } })
            .then(response => response.ok ? response.json() : Promise.reject(`HTTP error! status: ${response.status}`))
            .then(data => {
                if (data.calendar && data.current_year && data.current_month_number) {
                    calendarWrapper.innerHTML = data.calendar;
                    // Update state from the reliable backend response
                    currentYear = parseInt(data.current_year, 10);
                    currentMonth = parseInt(data.current_month_number, 10);
                    // Update dropdowns to match the new state
                    if(monthSelect) monthSelect.value = currentMonth;
                    if(yearSelect) yearSelect.value = currentYear;
                    // Update dataset attributes for state persistence
                    calendarWrapper.dataset.year = currentYear;
                    calendarWrapper.dataset.month = currentMonth;
                    // Update navigation button URLs
                    updateNavigationUrls();
                } else {
                    throw new Error('Invalid response format from server');
                }
            })
            .catch(error => {
                console.error('Error fetching calendar:', error);
                calendarWrapper.innerHTML = '<p class="text-danger text-center">Could not load calendar. Please try refreshing the page.</p>';
            })
            .finally(() => {
                calendarWrapper.style.opacity = '1';
                isUpdating = false;
                applyCalendarFilters();
            });
    }

    function handleCalendarAction(url, formData, successCallback) {
        fetch(url, { method: 'POST', headers: { 'X-CSRFToken': csrftoken, 'X-Requested-With': 'XMLHttpRequest' }, body: formData })
            .then(response => {
                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }
                return response.json();
            })
            .then(data => {
                if (data.status === 'success') {
                    refreshCalendar();
                    if (successCallback) successCallback();
                } else {
                    alert('Error: ' + (data.message || 'An unknown error occurred.'));
                }
            })
            .catch(error => {
                console.error('Error performing calendar action:', error);
                alert('An error occurred. Please try again.');
            });
    }

    function manageSpecialDay(type) {
        const selectedDate = customEventDateInput.value;
        if (!selectedDate) {
            alert('Please select a date from the calendar first.');
            return;
        }

        if (type === 'clear') {
            // Handle clear designation directly
            const formData = new FormData();
            formData.append('date', selectedDate);
            formData.append('type', type);
            handleCalendarAction('/events/update_special_day/', formData);
        } else {
            // Show the payroll date management modal for payday/cutoff
            showPayrollDateModal(selectedDate, type);
        }
    }

    function showPayrollDateModal(targetDate, eventType) {
        const modal = new bootstrap.Modal(document.getElementById('payrollDateModal'));
        const targetDateDisplay = document.getElementById('targetDateDisplay');
        const existingDatesContainer = document.getElementById('existingDatesContainer');
        const confirmMoveBtn = document.getElementById('confirmMoveBtn');

        // Parse target date to get year and month
        const targetDateObj = new Date(targetDate);
        const year = targetDateObj.getFullYear();
        const month = targetDateObj.getMonth() + 1;

        // Update modal title and target date display
        document.getElementById('payrollDateModalLabel').textContent = `Move ${eventType === 'payday' ? 'Payday' : 'Cutoff Date'}`;
        targetDateDisplay.textContent = targetDateObj.toLocaleDateString('en-US', {
            weekday: 'long',
            year: 'numeric',
            month: 'long',
            day: 'numeric'
        });

        // Fetch existing payroll dates for the month
        fetch(`/api/payroll_dates/?year=${year}&month=${month}`)
            .then(response => response.json())
            .then(data => {
                if (data.status === 'success') {
                    const dates = eventType === 'payday' ? data.paydays : data.cutoffs;

                    if (dates.length === 0) {
                        existingDatesContainer.innerHTML = `
                            <div class="alert alert-warning">
                                <i class="fas fa-exclamation-triangle me-1"></i>
                                No existing ${eventType === 'payday' ? 'paydays' : 'cutoff dates'} found for this month.
                            </div>
                        `;
                        confirmMoveBtn.disabled = true;
                        return;
                    }

                    // Create radio buttons for existing dates
                    let html = '<div class="existing-dates-list">';
                    dates.forEach((dateInfo, index) => {
                        html += `
                            <div class="form-check mb-2">
                                <input class="form-check-input" type="radio" name="sourceDate" id="date_${index}" value="${dateInfo.date}">
                                <label class="form-check-label" for="date_${index}">
                                    <strong>${dateInfo.display}</strong>
                                </label>
                            </div>
                        `;
                    });
                    html += '</div>';

                    existingDatesContainer.innerHTML = html;

                    // Enable confirm button when a date is selected
                    const radioButtons = existingDatesContainer.querySelectorAll('input[name="sourceDate"]');
                    radioButtons.forEach(radio => {
                        radio.addEventListener('change', () => {
                            confirmMoveBtn.disabled = false;
                        });
                    });

                    // Store event type and target date for later use
                    confirmMoveBtn.dataset.eventType = eventType;
                    confirmMoveBtn.dataset.targetDate = targetDate;

                } else {
                    existingDatesContainer.innerHTML = `
                        <div class="alert alert-danger">
                            <i class="fas fa-exclamation-circle me-1"></i>
                            Error loading existing dates: ${data.message}
                        </div>
                    `;
                    confirmMoveBtn.disabled = true;
                }
            })
            .catch(error => {
                console.error('Error fetching payroll dates:', error);
                existingDatesContainer.innerHTML = `
                    <div class="alert alert-danger">
                        <i class="fas fa-exclamation-circle me-1"></i>
                        Failed to load existing dates. Please try again.
                    </div>
                `;
                confirmMoveBtn.disabled = true;
            });

        // Reset confirm button state
        confirmMoveBtn.disabled = true;

        // Show the modal
        modal.show();
    }

    function restorePayrollDefaults() {
        // Show confirmation dialog
        const monthName = new Date(currentYear, currentMonth - 1).toLocaleDateString('en-US', {
            month: 'long',
            year: 'numeric'
        });

        const confirmMessage = `Are you sure you want to restore payroll dates to defaults for ${monthName}?\n\n` +
                              `This will reset:\n` +
                              `• Paydays to 15th and 31st\n` +
                              `• Cutoff dates to 13th and 28th\n\n` +
                              `All custom payroll date changes for this month will be lost.`;

        if (!confirm(confirmMessage)) {
            return;
        }

        // Send restore request
        const formData = new FormData();
        formData.append('year', currentYear);
        formData.append('month', currentMonth);

        fetch('/events/restore_payroll_defaults/', {
            method: 'POST',
            body: formData,
            headers: {
                'X-CSRFToken': csrftoken
            }
        })
        .then(response => response.json())
        .then(data => {
            if (data.status === 'success') {
                // Refresh calendar and payroll dates display
                refreshCalendar();
                alert(data.message);
            } else {
                alert('Error: ' + data.message);
            }
        })
        .catch(error => {
            console.error('Error restoring payroll defaults:', error);
            alert('Failed to restore payroll defaults. Please try again.');
        });
    }

    function applyCalendarFilters() {
        const hiddenTypes = Array.from(filterCheckboxes)
            .filter(cb => !cb.checked)
            .map(cb => cb.value);
        
        // Hide/show event labels based on their class
        calendarWrapper.querySelectorAll('.event-label').forEach(label => {
            const eventType = Array.from(label.classList).find(cls => 
                ['payday', 'cutoff', 'custom', 'holiday'].includes(cls)
            );
            if (eventType && hiddenTypes.includes(eventType)) {
                label.style.display = 'none';
            } else {
                label.style.display = '';
            }
        });
        
        // Also handle cell background colors
        calendarWrapper.querySelectorAll('td[data-date]').forEach(cell => {
            hiddenTypes.forEach(type => {
                if (cell.classList.contains(`cell-${type}`)) {
                    cell.classList.add(`hidden-${type}`);
                } else {
                    cell.classList.remove(`hidden-${type}`);
                }
            });
        });
    }

    // --- Event Listeners ---
    function handleDateChange() {
        const selectedYear = parseInt(yearSelect.value, 10);
        const selectedMonth = parseInt(monthSelect.value, 10);
        if (selectedYear !== currentYear || selectedMonth !== currentMonth) {
            currentYear = selectedYear;
            currentMonth = selectedMonth;
            refreshCalendar();
        }
    }

    if(monthSelect) monthSelect.addEventListener('change', handleDateChange);
    if(yearSelect) yearSelect.addEventListener('change', handleDateChange);
    if(filterCheckboxes) filterCheckboxes.forEach(checkbox => checkbox.addEventListener('change', applyCalendarFilters));

    document.body.addEventListener('click', function(e) {
        if (isUpdating) {
            e.preventDefault();
            e.stopPropagation();
            return;
        }

        const navBtn = e.target.closest('.nav-btn[data-nav-url]');
        if (navBtn) {
            e.preventDefault();
            updateCalendar(navBtn.getAttribute('data-nav-url'));
            return;
        }

        const dateCell = e.target.closest('td[data-date]');
        if (dateCell && !e.target.closest('.delete-event')) {
            if(customEventDateInput) customEventDateInput.value = dateCell.dataset.date;
            document.querySelectorAll('.calendar-wrapper td.selected').forEach(td => td.classList.remove('selected'));
            dateCell.classList.add('selected');
            return;
        }

        if (e.target.classList.contains('delete-event')) {
            e.preventDefault();
            if (confirm('Are you sure you want to delete this event?')) {
                const eventId = e.target.dataset.eventId;
                handleCalendarAction(`/events/delete/${eventId}/`, new FormData());
            }
            return;
        }

        const addEventBtn = document.getElementById('add_custom_event_btn');
        if (addEventBtn && addEventBtn.contains(e.target)) {
            e.preventDefault();
            const date = customEventDateInput.value;
            const title = customEventTitleInput.value.trim();
            if (!date || !title) {
                alert('Please select a date and enter an event name.');
                return;
            }
            const formData = new FormData();
            formData.append('date', date);
            formData.append('title', title);
            formData.append('event_type', 'custom');
            handleCalendarAction('/events/add/', formData, () => {
                customEventTitleInput.value = '';
                customEventDateInput.value = '';
                document.querySelectorAll('.calendar-wrapper td.selected').forEach(td => td.classList.remove('selected'));
            });
            return;
        }

        const setPaydayBtn = document.getElementById('set_payday_btn');
        if (setPaydayBtn && setPaydayBtn.contains(e.target)) {
            e.preventDefault();
            manageSpecialDay('payday');
            return;
        }

        const setCutoffBtn = document.getElementById('set_cutoff_btn');
        if (setCutoffBtn && setCutoffBtn.contains(e.target)) {
            e.preventDefault();
            manageSpecialDay('cutoff');
            return;
        }

        const clearDesignationBtn = document.getElementById('clear_designation_btn');
        if (clearDesignationBtn && clearDesignationBtn.contains(e.target)) {
            e.preventDefault();
            manageSpecialDay('clear');
            return;
        }

        const restoreDefaultsBtn = document.getElementById('restore_defaults_btn');
        if (restoreDefaultsBtn && restoreDefaultsBtn.contains(e.target)) {
            e.preventDefault();
            restorePayrollDefaults();
            return;
        }
    });

    calendarWrapper.addEventListener('keydown', function(e) {
        if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
            return;
        }
        e.preventDefault();

        const currentSelected = calendarWrapper.querySelector('td.selected');
        let targetCell;

        if (currentSelected) {
            const allCells = Array.from(calendarWrapper.querySelectorAll('td[data-date]'));
            const currentIndex = allCells.indexOf(currentSelected);
            let newIndex = -1;

            switch (e.key) {
                case 'ArrowRight':
                    if (currentIndex < allCells.length - 1) newIndex = currentIndex + 1;
                    break;
                case 'ArrowLeft':
                    if (currentIndex > 0) newIndex = currentIndex - 1;
                    break;
                case 'ArrowDown':
                    if (currentIndex + 7 < allCells.length) newIndex = currentIndex + 7;
                    break;
                case 'ArrowUp':
                    if (currentIndex - 7 >= 0) newIndex = currentIndex - 7;
                    break;
            }

            if (newIndex !== -1) {
                targetCell = allCells[newIndex];
            }
        } else {
            // If no cell is selected, select the first valid day
            targetCell = calendarWrapper.querySelector('td[data-date]:not(.noday)');
        }

        if (targetCell) {
            if(currentSelected) currentSelected.classList.remove('selected');
            targetCell.classList.add('selected');
            if(customEventDateInput) customEventDateInput.value = targetCell.dataset.date;
        }
    });

    // --- Initial Load ---
    if (!calendarWrapper.innerHTML.trim() || isNaN(currentYear) || isNaN(currentMonth)) {
        // Set to a default if data attributes are missing
        const today = new Date();
        currentYear = today.getFullYear();
        currentMonth = today.getMonth() + 1;
        refreshCalendar();
    } else {
        applyCalendarFilters();
        loadCurrentPayrollDates();
        updateNavigationUrls(); // Ensure navigation URLs are correct on initial load
    }

    // Handle confirm move button click
    const confirmMoveBtn = document.getElementById('confirmMoveBtn');
    if (confirmMoveBtn) {
        confirmMoveBtn.addEventListener('click', function() {
            const selectedRadio = document.querySelector('input[name="sourceDate"]:checked');
            if (!selectedRadio) {
                alert('Please select a date to move.');
                return;
            }

            const sourceDate = selectedRadio.value;
            const targetDate = this.dataset.targetDate;
            const eventType = this.dataset.eventType;

            // Disable button to prevent double-clicks
            this.disabled = true;
            this.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i>Moving...';

            // Send move request
            const formData = new FormData();
            formData.append('source_date', sourceDate);
            formData.append('target_date', targetDate);
            formData.append('event_type', eventType);

            fetch('/events/move_payroll_date/', {
                method: 'POST',
                body: formData,
                headers: {
                    'X-CSRFToken': csrftoken
                }
            })
            .then(response => response.json())
            .then(data => {
                if (data.status === 'success') {
                    // Close modal
                    const modal = bootstrap.Modal.getInstance(document.getElementById('payrollDateModal'));
                    modal.hide();

                    // Refresh calendar
                    refreshCalendar();

                    // Show success message
                    alert(data.message);
                } else {
                    alert('Error: ' + data.message);
                }
            })
            .catch(error => {
                console.error('Error moving payroll date:', error);
                alert('Failed to move payroll date. Please try again.');
            })
            .finally(() => {
                // Re-enable button
                this.disabled = false;
                this.innerHTML = 'Move Date';
            });
        });
    }
});