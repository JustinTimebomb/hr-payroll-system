# Employee Profile Leave Balance Fix ✅

## Changes Made

Fixed the employee profile page (`/employee/profile/`) to properly handle leave balances:

### 1. Leave Balance Now Only Visible to Regular Employees
- **Contractual employees**: Leave balance section hidden
- **Probationary employees**: Leave balance section hidden  
- **Regular employees**: Leave balance section visible

### 2. Dynamic Leave Balance Display
Removed static "15" default values and now showing actual calculated data:
- **Remaining**: Dynamically calculated based on used leaves
- **Used**: Actual approved leave days from current year
- **Total**: Standard allocation (15 days each for sick/vacation)

## Technical Details

### File Modified
**`website/ui/templates/ui/employee_profile.html`** (lines 432-474)

### Changes
```django
<!-- Before: Always showed for all employees -->
<div class="profile-card" style="grid-column: 1 / -1;">
    <h3>Leave Balance</h3>
    <span class="number">{{ leave_balances.sick_leave.remaining|default:"15" }}</span>
    ...
</div>

<!-- After: Only shows for Regular employees, no defaults -->
{% if employment_details.status == "Regular" %}
<div class="profile-card" style="grid-column: 1 / -1;">
    <h3>Leave Balance</h3>
    <span class="number">{{ leave_balances.sick_leave.remaining }}</span>
    ...
</div>
{% endif %}
```

### Backend Logic (Already Working)
The view (`views.py` lines 4119-4159) already calculates leave balances dynamically:

```python
# Calculate used leave days by type
sick_days_used = sum([
    (req.end_date - req.start_date).days + 1
    for req in leave_requests.filter(leave_type="Sick")
])

vacation_days_used = sum([
    (req.end_date - req.start_date).days + 1
    for req in leave_requests.filter(leave_type="Vacation")
])

# Calculate remaining
"sick_leave": {
    "total": 15,
    "used": sick_days_used,
    "remaining": 15 - sick_days_used,
}
```

## How It Works Now

### For Regular Employees
1. Navigate to `/employee/profile/`
2. See **Leave Balance** section with:
   - **Sick Leave**: Remaining / Used / Total (dynamic values)
   - **Vacation Leave**: Remaining / Used / Total (dynamic values)
3. Values update based on approved leave requests

### For Contractual/Probationary Employees
1. Navigate to `/employee/profile/`
2. **Leave Balance section is hidden**
3. Only see:
   - Personal Information
   - Employment Details
   - Government IDs
   - Benefits Overview
   - Account Security

## Example Scenarios

### Scenario 1: Regular Employee with No Leaves Used
```
Sick Leave:     15 Remaining | 0 Used | 15 Total
Vacation Leave: 15 Remaining | 0 Used | 15 Total
```

### Scenario 2: Regular Employee with 3 Sick Days Used
```
Sick Leave:     12 Remaining | 3 Used | 15 Total
Vacation Leave: 15 Remaining | 0 Used | 15 Total
```

### Scenario 3: Contractual Employee
```
(Leave Balance section not displayed)
```

## Testing Checklist

- [ ] Login as **Regular employee**
- [ ] Navigate to `/employee/profile/`
- [ ] Verify **Leave Balance** section is visible
- [ ] Check that numbers are **dynamic** (not static "15")
- [ ] Submit a leave request and get it approved
- [ ] Refresh profile page
- [ ] Verify **Used** count increased
- [ ] Verify **Remaining** count decreased
- [ ] Login as **Contractual employee**
- [ ] Navigate to `/employee/profile/`
- [ ] Verify **Leave Balance** section is **hidden**
- [ ] Login as **Probationary employee**
- [ ] Navigate to `/employee/profile/`
- [ ] Verify **Leave Balance** section is **hidden**

## Status
✅ **FIXED** - Leave balance now only visible to Regular employees and displays actual dynamic data!
