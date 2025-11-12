"""
ZKTeco MA300 SDK Helper using pyzk library
Pure Python integration - no DLL issues!
"""
import logging
from datetime import datetime
from zk import ZK
from zk.exception import ZKError

logger = logging.getLogger(__name__)


class MA300SDK:
    """Wrapper for ZKTeco device using pyzk library"""
    
    def __init__(self, ip_address, port=4370, comm_password=0):
        self.ip_address = ip_address
        self.port = int(port)
        self.comm_password = int(comm_password) if comm_password else 0
        self.zk = ZK(self.ip_address, port=self.port, timeout=5, password=self.comm_password)
        self.conn = None
    
    def connect(self):
        """Connect to the device"""
        try:
            self.conn = self.zk.connect()
            logger.info(f"Connected to MA300 at {self.ip_address}:{self.port}")
            return True
        except ZKError as e:
            logger.error(f"Failed to connect to {self.ip_address}:{self.port}: {e}")
            raise ConnectionError(f"Failed to connect to {self.ip_address}:{self.port}: {e}")
    
    def disconnect(self):
        """Disconnect from the device"""
        if self.conn:
            try:
                self.conn.disconnect()
                logger.info("Disconnected from MA300")
            except:
                pass
            self.conn = None
    
    def get_device_info(self):
        """Get device information"""
        if not self.conn:
            raise ConnectionError("Not connected to device")
        
        try:
            info = {
                'firmware': self.conn.get_firmware_version(),
                'serial': self.conn.get_serialnumber(),
                'platform': self.conn.get_platform(),
                'device_name': self.conn.get_device_name(),
            }
            return f"Device: {info['device_name']}, Serial: {info['serial']}, FW: {info['firmware']}"
        except Exception as e:
            logger.error(f"Error getting device info: {e}")
            return None
    
    def get_users(self):
        """Get enrolled users from device"""
        if not self.conn:
            raise ConnectionError("Not connected to device")
        
        try:
            users = self.conn.get_users()
            return users
        except Exception as e:
            logger.error(f"Error getting users: {e}")
            return []
    
    def get_transactions(self, filter_str=''):
        """
        Get attendance logs from device
        Returns list of dicts with parsed event data
        """
        if not self.conn:
            raise ConnectionError("Not connected to device")
        
        try:
            attendances = self.conn.get_attendance()
            
            if not attendances:
                logger.info("No attendance logs found")
                return []
            
            transactions = []
            for att in attendances:
                # Parse the attendance record
                event = {
                    'user_id': str(att.user_id),
                    'timestamp': att.timestamp,
                    'status': att.status,  # 0=Check-in, 1=Check-out, etc.
                    'punch': att.punch,
                    'event_time': att.timestamp,
                    'verified': True,  # If it's in the log, it was verified
                    'raw': f"User:{att.user_id} Time:{att.timestamp} Status:{att.status}"
                }
                
                # Add fields for compatibility
                event['CardNo'] = ''
                event['Pin'] = str(att.user_id)
                
                transactions.append(event)
            
            logger.info(f"Retrieved {len(transactions)} attendance records")
            return transactions
        
        except Exception as e:
            logger.error(f"Error getting transactions: {e}")
            return []
    
    def clear_attendance(self):
        """Clear attendance logs from device (use with caution!)"""
        if not self.conn:
            raise ConnectionError("Not connected to device")
        
        try:
            self.conn.clear_attendance()
            logger.info("Cleared attendance logs from device")
            return True
        except Exception as e:
            logger.error(f"Error clearing attendance: {e}")
            return False
    
    def get_user_by_uid(self, uid):
        """Get user details by UID"""
        if not self.conn:
            raise ConnectionError("Not connected to device")
        
        try:
            users = self.conn.get_users()
            for user in users:
                if str(user.uid) == str(uid):
                    return {
                        'uid': user.uid,
                        'name': user.name,
                        'card': user.card,
                        'privilege': user.privilege,
                    }
            return None
        except Exception as e:
            logger.error(f"Error getting user {uid}: {e}")
            return None
    
    def __enter__(self):
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.disconnect()
