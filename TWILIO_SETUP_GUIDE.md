# Twilio SMS OTP Setup Guide

This guide will walk you through setting up Twilio for the Forgot Password feature with SMS OTP verification.

## Step 1: Get Your Twilio Credentials

Since you're already on the Twilio dashboard, follow these steps:

### 1.1 Get Account SID and Auth Token

1. On your Twilio dashboard, look for the **"Account Info"** section
2. You'll see:
   - **Account SID** (starts with "AC...")
   - **Auth Token** (click the eye icon to reveal it)
3. **Copy both values** - you'll need them later

### 1.2 Create a Verify Service

1. In the left sidebar, click on **"Explore Products"** or search for **"Verify"**
2. Click on **"Verify"** → **"Services"**
3. Click the **"Create new Service"** button (+ icon)
4. Fill in the form:
   - **Friendly Name**: Enter something like "Password Reset OTP" or "Employee Portal Verification"
   - **Code Length**: Keep default (6 digits)
   - **Code Expiration**: Keep default (10 minutes) or adjust as needed
5. Click **"Create"**
6. After creation, you'll see your **Service SID** (starts with "VA...")
7. **Copy this Service SID** - you'll need it

### 1.3 Add Credits (if needed)

- Twilio gives you a **$15.50 trial credit** (as shown in your screenshot)
- For testing, this is sufficient
- Each SMS OTP costs approximately **$0.05-$0.08** depending on your country
- For production, you may need to add more credits or upgrade your account

## Step 2: Configure Your Django Project

### 2.1 Install Twilio Python SDK

Open your terminal in the project directory and run:

```bash
pip install twilio
```

### 2.2 Add Twilio Credentials to Settings

**IMPORTANT: Never commit API keys to version control!**

#### Option A: Using Environment Variables (Recommended)

1. Create a `.env` file in your project root (if it doesn't exist):

```
e:\VS PROJECTS\anotherUI-main\anotherUI-main\anotherUI-main\website\.env
```

2. Add these lines to `.env`:

```env
TWILIO_ACCOUNT_SID=your_account_sid_here
TWILIO_AUTH_TOKEN=your_auth_token_here
TWILIO_VERIFY_SERVICE_SID=your_verify_service_sid_here
```

3. Install python-decouple (if not already installed):

```bash
pip install python-decouple
```

4. Open `website/website/settings.py` and add at the top:

```python
from decouple import config
```

5. Add these lines anywhere in `settings.py` (preferably near the bottom):

```python
# Twilio Configuration
TWILIO_ACCOUNT_SID = config('TWILIO_ACCOUNT_SID', default='')
TWILIO_AUTH_TOKEN = config('TWILIO_AUTH_TOKEN', default='')
TWILIO_VERIFY_SERVICE_SID = config('TWILIO_VERIFY_SERVICE_SID', default='')
```

6. Make sure `.env` is in your `.gitignore` file:

```
.env
*.env
```

#### Option B: Direct in Settings (For Testing Only - Not Recommended)

Open `website/website/settings.py` and add:

```python
# Twilio Configuration (TESTING ONLY - DO NOT COMMIT)
TWILIO_ACCOUNT_SID = 'ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'  # Your Account SID
TWILIO_AUTH_TOKEN = 'your_auth_token_here'              # Your Auth Token
TWILIO_VERIFY_SERVICE_SID = 'VAxxxxxxxxxxxxxxxxxxxxx'   # Your Verify Service SID
```

**⚠️ WARNING: Remove these before committing to Git!**

## Step 3: Configure Phone Number Format

The system is configured for **Philippine phone numbers** by default.

### Philippine Format Examples:
- Input: `09171234567` → Twilio sends to: `+639171234567`
- Input: `9171234567` → Twilio sends to: `+639171234567`
- Input: `+639171234567` → Twilio sends to: `+639171234567`

### For Other Countries:

Edit `website/ui/twilio_helper.py` and modify the `format_phone_number` method:

```python
def format_phone_number(self, phone_number):
    # Remove any spaces, dashes, or parentheses
    phone_number = ''.join(filter(str.isdigit, phone_number))
    
    # Change '63' to your country code (e.g., '1' for US, '44' for UK)
    if not phone_number.startswith('63'):  # Change this
        if phone_number.startswith('0'):
            phone_number = '63' + phone_number[1:]  # Change this
        else:
            phone_number = '63' + phone_number  # Change this
    
    return '+' + phone_number
```

## Step 4: Test the Feature

### 4.1 Verify Twilio Trial Number

During the trial period, Twilio only allows sending SMS to **verified phone numbers**.

1. Go to Twilio Console → **Phone Numbers** → **Verified Caller IDs**
2. Click **"Add a new number"**
3. Enter your phone number and verify it via SMS or call
4. Use this verified number for testing

### 4.2 Test the Flow

1. Make sure you have an employee user with a phone number in the database
2. Navigate to the login page
3. Click **"Forgot Password?"**
4. Enter the username
5. Confirm the masked phone number
6. Click "Yes, Send OTP Code"
7. Check your phone for the SMS
8. Enter the 6-digit code
9. Set a new password

### 4.3 Testing Checklist

- [ ] OTP SMS is received within 30 seconds
- [ ] OTP code works when entered correctly
- [ ] Invalid OTP shows error message
- [ ] Resend cooldown (60 seconds) works
- [ ] After 5 failed attempts, user is locked out
- [ ] Password reset completes successfully
- [ ] Can login with new password

## Step 5: Troubleshooting

### Issue: "Twilio credentials not configured"

**Solution**: Check that:
1. `.env` file exists and has correct values
2. `python-decouple` is installed
3. Settings.py imports `config` from `decouple`
4. No typos in environment variable names

### Issue: "Failed to send OTP"

**Possible causes**:
1. **Invalid phone number format** - Check the phone number in the database
2. **Trial account restrictions** - Verify the phone number in Twilio console
3. **Insufficient credits** - Check your Twilio balance
4. **Invalid Verify Service SID** - Double-check the Service SID

### Issue: "OTP not received"

**Solutions**:
1. Check if the phone number is verified (for trial accounts)
2. Check Twilio logs: Dashboard → Monitor → Logs → Verify
3. Ensure phone number is in correct E.164 format (+639171234567)
4. Check if SMS is blocked by carrier (some carriers block automated SMS)

### Issue: "Invalid or expired OTP code"

**Causes**:
1. OTP expired (default: 10 minutes)
2. Wrong code entered
3. Code already used
4. Maximum attempts reached (Twilio default: 5 attempts)

## Step 6: Production Deployment

### Before going live:

1. **Upgrade Twilio Account**:
   - Remove trial restrictions
   - Add payment method
   - Set up billing alerts

2. **Register Sender ID** (for Philippines):
   - Philippine carriers require sender ID registration
   - Contact Twilio support for assistance
   - This improves deliverability

3. **Monitor Usage**:
   - Set up usage alerts in Twilio
   - Monitor costs in Dashboard → Usage
   - Each verification costs ~$0.05-$0.08

4. **Security Best Practices**:
   - Use environment variables (never commit credentials)
   - Enable rate limiting on endpoints
   - Monitor for abuse patterns
   - Set up logging for security events

5. **Update Requirements**:

```bash
pip freeze > requirements.txt
```

## Cost Estimation

### Twilio Verify Pricing (as of 2024):

- **SMS Verification**: ~$0.05 per successful verification + SMS costs
- **SMS costs vary by country**:
  - Philippines: ~$0.0079 per SMS
  - USA: ~$0.0079 per SMS
  - Other countries: Check Twilio pricing page

### Example Monthly Cost:

- 100 password resets/month = ~$5-$8
- 500 password resets/month = ~$25-$40
- 1000 password resets/month = ~$50-$80

## Additional Resources

- **Twilio Verify Documentation**: https://www.twilio.com/docs/verify/api
- **Twilio Python SDK**: https://www.twilio.com/docs/libraries/python
- **Twilio Console**: https://console.twilio.com/
- **Twilio Support**: https://support.twilio.com/

## Support

If you encounter issues:

1. Check Twilio logs in the console
2. Review Django logs for errors
3. Verify all credentials are correct
4. Test with a verified phone number first
5. Contact Twilio support if needed

---

**Implementation completed by**: Cascade AI
**Date**: October 12, 2025
**Feature**: Forgot Password with SMS OTP Verification
