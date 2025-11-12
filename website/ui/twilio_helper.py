"""
Twilio SMS OTP Helper Module
Handles sending and verifying OTP codes via Twilio Verify API
"""
from django.conf import settings
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
import logging

logger = logging.getLogger(__name__)


class TwilioOTPService:
    """Service class for Twilio OTP operations"""
    
    def __init__(self):
        """Initialize Twilio client with credentials from settings"""
        try:
            self.account_sid = settings.TWILIO_ACCOUNT_SID
            self.auth_token = settings.TWILIO_AUTH_TOKEN
            self.verify_service_sid = settings.TWILIO_VERIFY_SERVICE_SID
            self.client = Client(self.account_sid, self.auth_token)
        except AttributeError as e:
            logger.error(f"Twilio credentials not configured: {e}")
            raise ValueError("Twilio credentials are not properly configured in settings")
    
    def send_otp(self, phone_number, channel='sms'):
        """
        Send OTP to the specified phone number
        
        Args:
            phone_number (str): Phone number in E.164 format (e.g., +639171234567)
            channel (str): Delivery channel ('sms', 'call', or 'whatsapp')
        
        Returns:
            dict: Result with success status and message
        """
        try:
            # Ensure phone number is in E.164 format
            if not phone_number.startswith('+'):
                # Assume Philippine number if no country code
                if phone_number.startswith('0'):
                    phone_number = '+63' + phone_number[1:]
                else:
                    phone_number = '+63' + phone_number
            
            verification = self.client.verify.v2.services(
                self.verify_service_sid
            ).verifications.create(
                to=phone_number,
                channel=channel
            )
            
            logger.info(f"OTP sent successfully to {phone_number}, SID: {verification.sid}")
            
            return {
                'success': True,
                'message': 'OTP sent successfully',
                'sid': verification.sid,
                'status': verification.status
            }
        
        except TwilioRestException as e:
            logger.error(f"Twilio error sending OTP: {e}")
            return {
                'success': False,
                'message': f'Failed to send OTP: {e.msg}',
                'error_code': e.code
            }
        except Exception as e:
            logger.error(f"Unexpected error sending OTP: {e}")
            return {
                'success': False,
                'message': 'An unexpected error occurred while sending OTP'
            }
    
    def verify_otp(self, phone_number, code):
        """
        Verify the OTP code entered by the user
        
        Args:
            phone_number (str): Phone number in E.164 format
            code (str): The OTP code to verify
        
        Returns:
            dict: Result with success status and message
        """
        try:
            # Ensure phone number is in E.164 format
            if not phone_number.startswith('+'):
                if phone_number.startswith('0'):
                    phone_number = '+63' + phone_number[1:]
                else:
                    phone_number = '+63' + phone_number
            
            verification_check = self.client.verify.v2.services(
                self.verify_service_sid
            ).verification_checks.create(
                to=phone_number,
                code=code
            )
            
            if verification_check.status == 'approved':
                logger.info(f"OTP verified successfully for {phone_number}")
                return {
                    'success': True,
                    'message': 'OTP verified successfully',
                    'status': verification_check.status
                }
            else:
                logger.warning(f"OTP verification failed for {phone_number}: {verification_check.status}")
                return {
                    'success': False,
                    'message': 'Invalid or expired OTP code',
                    'status': verification_check.status
                }
        
        except TwilioRestException as e:
            logger.error(f"Twilio error verifying OTP: {e}")
            
            # Handle specific error codes
            if e.code == 20404:
                message = 'OTP code has expired or is invalid'
            elif e.code == 60200:
                message = 'Maximum verification attempts reached'
            else:
                message = f'Verification failed: {e.msg}'
            
            return {
                'success': False,
                'message': message,
                'error_code': e.code
            }
        except Exception as e:
            logger.error(f"Unexpected error verifying OTP: {e}")
            return {
                'success': False,
                'message': 'An unexpected error occurred during verification'
            }
    
    def format_phone_number(self, phone_number):
        """
        Format phone number to E.164 format for Twilio
        
        Args:
            phone_number (str): Raw phone number
        
        Returns:
            str: Formatted phone number in E.164 format
        """
        # Remove any spaces, dashes, or parentheses
        phone_number = ''.join(filter(str.isdigit, phone_number))
        
        # Add Philippines country code if not present
        if not phone_number.startswith('63'):
            if phone_number.startswith('0'):
                phone_number = '63' + phone_number[1:]
            else:
                phone_number = '63' + phone_number
        
        return '+' + phone_number
    
    def mask_phone_number(self, phone_number):
        """
        Mask phone number for display (show only last 2 digits)
        Example: 09171234567 -> 09#######67
        
        Args:
            phone_number (str): Phone number to mask
        
        Returns:
            str: Masked phone number
        """
        # Remove country code if present
        if phone_number.startswith('+63'):
            phone_number = '0' + phone_number[3:]
        elif phone_number.startswith('63'):
            phone_number = '0' + phone_number[2:]
        
        # Ensure we have at least 2 digits to show
        if len(phone_number) < 2:
            return phone_number
        
        # Mask all but first 2 and last 2 digits
        if len(phone_number) > 4:
            masked = phone_number[:2] + '#' * (len(phone_number) - 4) + phone_number[-2:]
        else:
            masked = phone_number
        
        return masked


# Create a singleton instance
twilio_service = TwilioOTPService()
