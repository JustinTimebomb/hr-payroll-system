#!/usr/bin/env python
"""
Test script to verify connection to ZKTeco MA300 biometric device
Run this first to confirm you can connect and pull data
"""
from zk import ZK
import sys

# CHANGE THIS TO YOUR BIOMETRIC DEVICE IP
DEVICE_IP = '192.168.1.201'  # ← CHANGE THIS to match your MA300's IP
DEVICE_PORT = 4370

print("=" * 70)
print("🔧 ZKTeco MA300 Connection Test")
print("=" * 70)
print(f"Attempting to connect to: {DEVICE_IP}:{DEVICE_PORT}")
print()

# Create ZK instance
conn = None
zk = ZK(DEVICE_IP, port=DEVICE_PORT, timeout=5, password=0, force_udp=False, ommit_ping=False)

try:
    print("🔌 Connecting to device...")
    conn = zk.connect()
    print("✅ Connected successfully!")
    print()
    
    # Get device info
    print("📱 Device Information:")
    print(f"   Firmware Version: {conn.get_firmware_version()}")
    print(f"   Serial Number: {conn.get_serialnumber()}")
    print(f"   Platform: {conn.get_platform()}")
    print(f"   Device Name: {conn.get_device_name()}")
    print()
    
    # Get users
    print("👥 Enrolled Users:")
    users = conn.get_users()
    if users:
        print(f"   Total users: {len(users)}")
        for i, user in enumerate(users[:10], 1):  # Show first 10 users
            print(f"   {i}. UID: {user.uid}, Name: {user.name}, Card: {user.card}")
    else:
        print("   ⚠️  No users enrolled in device")
    print()
    
    # Get attendance logs
    print("📋 Recent Attendance Logs:")
    attendances = conn.get_attendance()
    if attendances:
        print(f"   Total logs: {len(attendances)}")
        print("   Last 10 entries:")
        for att in attendances[-10:]:  # Show last 10
            print(f"   - User ID: {att.user_id}, Time: {att.timestamp}, Status: {att.status}")
    else:
        print("   ℹ️  No attendance logs found (device memory is empty)")
    print()
    
    print("=" * 70)
    print("✅ CONNECTION TEST SUCCESSFUL!")
    print("=" * 70)
    print()
    print("📝 Next steps:")
    print("   1. If you see users and logs above, the connection works perfectly!")
    print("   2. Now swipe your MASTER CARD and FAIL CARD on the device")
    print("   3. Run this script again to see the new logs appear")
    print("   4. Then we'll integrate it with Django for live monitoring")
    print()

except Exception as e:
    print("=" * 70)
    print("❌ CONNECTION FAILED!")
    print("=" * 70)
    print(f"Error: {e}")
    print()
    print("🔧 Troubleshooting:")
    print(f"   1. Check that DEVICE_IP is correct: {DEVICE_IP}")
    print("   2. Ping the device: ping", DEVICE_IP)
    print("   3. Ensure your laptop and device are on the same network")
    print("   4. Check device IP in device menu (usually under Network/TCP-IP)")
    print("   5. Temporarily disable Windows Firewall")
    print("   6. Make sure device is powered on and connected via Ethernet")
    print()
    sys.exit(1)

finally:
    if conn:
        conn.disconnect()
        print("🔌 Disconnected from device")
        print()
