"""
Django management command to poll MA300 device for attendance events using pyzk
Usage: python manage.py poll_ma300
"""
from django.core.management.base import BaseCommand
from django.utils import timezone
from ui.models import BiometricDevice, BiometricEvent, Personnel
from ui.ma300_pyzk import MA300SDK
import logging
import time

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Poll MA300 biometric device for attendance events using pyzk'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--device',
            type=str,
            help='Device name (if multiple devices configured)',
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=5,
            help='Polling interval in seconds (default: 5)',
        )
        parser.add_argument(
            '--once',
            action='store_true',
            help='Poll once and exit (default: continuous)',
        )
    
    def handle(self, *args, **options):
        device_name = options.get('device')
        interval = options.get('interval', 5)
        once = options.get('once', False)
        
        # Get active devices
        devices = BiometricDevice.objects.filter(is_active=True)
        if device_name:
            devices = devices.filter(name=device_name)
        
        if not devices.exists():
            self.stdout.write(self.style.ERROR('❌ No active biometric devices found'))
            self.stdout.write('')
            self.stdout.write('📝 To add a device:')
            self.stdout.write('   1. Go to http://localhost:8000/admin/ui/biometricdevice/add/')
            self.stdout.write('   2. Fill in: Name, IP address, Port (4370), Password (0)')
            self.stdout.write('   3. Check "Is active" and save')
            return
        
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write(self.style.SUCCESS(f'🚀 Starting MA300 Live Monitor'))
        self.stdout.write(self.style.SUCCESS('=' * 70))
        self.stdout.write(f'📡 Monitoring {devices.count()} device(s) every {interval} seconds')
        self.stdout.write('🔴 Press Ctrl+C to stop')
        self.stdout.write('')
        
        try:
            while True:
                for device in devices:
                    self._poll_device(device)
                
                if once:
                    break
                
                time.sleep(interval)
        
        except KeyboardInterrupt:
            self.stdout.write('')
            self.stdout.write(self.style.WARNING('🛑 Stopping poller...'))
            self.stdout.write('')
    
    def _poll_device(self, device):
        """Poll a single device for new events"""
        try:
            with MA300SDK(device.ip_address, device.port, device.comm_password) as sdk:
                # Get device info
                info = sdk.get_device_info()
                if info:
                    self.stdout.write(f"📱 {device.name}: {info}")
                
                # Get users for card number mapping
                users = sdk.get_users()
                user_map = {}
                for user in users:
                    user_map[str(user.uid)] = {
                        'name': user.name,
                        'card': user.card,
                    }
                
                # Get transactions
                transactions = sdk.get_transactions()
                
                if not transactions:
                    self.stdout.write(f"   ℹ️  No new events from {device.name}")
                    device.last_poll_at = timezone.now()
                    device.save(update_fields=['last_poll_at'])
                    self.stdout.write('')
                    return
                
                new_count = 0
                for txn in transactions:
                    user_id = txn.get('user_id', '')
                    event_time = txn.get('event_time')
                    
                    # Check if event already exists
                    if BiometricEvent.objects.filter(
                        device=device,
                        pin=user_id,
                        event_time=event_time
                    ).exists():
                        continue
                    
                    # Get user info
                    user_info = user_map.get(user_id, {})
                    card_no = user_info.get('card', '')
                    user_name = user_info.get('name', 'Unknown')
                    
                    # Find personnel by card number or user_id
                    personnel = None
                    if card_no:
                        try:
                            personnel = Personnel.objects.get(card_number=card_no)
                        except Personnel.DoesNotExist:
                            pass
                    
                    # If not found by card, try by employee_id matching user_id
                    if not personnel:
                        try:
                            personnel = Personnel.objects.get(employee_id=user_id)
                        except Personnel.DoesNotExist:
                            pass
                    
                    # Determine if verified (in pyzk, if it's logged, it was verified)
                    verified = txn.get('verified', True)
                    status = txn.get('status', 0)
                    
                    # Create event
                    event = BiometricEvent.objects.create(
                        device=device,
                        card_number=card_no or None,
                        pin=user_id or None,
                        verified=verified,
                        event_time=event_time,
                        event_type=str(status),
                        door_id='',
                        in_out_state=str(status),
                        personnel=personnel,
                        raw_data=txn.get('raw', ''),
                    )
                    
                    new_count += 1
                    
                    # Log the event with color and emojis
                    if personnel:
                        self.stdout.write(self.style.SUCCESS(
                            f"   ✅ ACCESS GRANTED: {personnel.name} (Card: {card_no}, User: {user_id}) - {event_time}"
                        ))
                    else:
                        self.stdout.write(self.style.WARNING(
                            f"   ⚠️  UNKNOWN USER: {user_name} (Card: {card_no}, User: {user_id}) - {event_time}"
                        ))
                
                # Update last poll time
                device.last_poll_at = timezone.now()
                device.save(update_fields=['last_poll_at'])
                
                if new_count > 0:
                    self.stdout.write(self.style.SUCCESS(f"   💾 Saved {new_count} new event(s) to database"))
                
                self.stdout.write('')
        
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Error polling {device.name}: {e}"))
            self.stdout.write('')
            logger.exception(f"Error polling device {device.name}")
