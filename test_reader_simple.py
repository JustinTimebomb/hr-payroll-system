"""
Simple test to check if reader is accessible
Uses different approaches
"""

import ctypes
from ctypes import *
import os

print("=" * 70)
print("DigitalPersona Reader - Simple Test")
print("=" * 70)

# Add SDK paths
sdk_paths = [
    r"C:\Program Files\DigitalPersona\Bin",
    r"C:\Program Files (x86)\DigitalPersona\Bin",
    r"C:\Program Files\DigitalPersona\U.are.U SDK\Windows\Bin",
    r"C:\Program Files (x86)\DigitalPersona\U.are.U SDK\Windows\Bin",
]

for path in sdk_paths:
    if os.path.exists(path):
        os.environ['PATH'] = path + os.pathsep + os.environ['PATH']
        print(f"✓ Found SDK path: {path}")

# Load DLL
try:
    dll = CDLL("dpfpdd.dll")
    print("✓ Loaded dpfpdd.dll")
except Exception as e:
    print(f"✗ Failed to load DLL: {e}")
    exit(1)

print("\n" + "=" * 70)
print("Test 1: Direct open (index 0)")
print("=" * 70)

try:
    # Define function
    dpfpdd_open = dll.dpfpdd_open
    dpfpdd_open.argtypes = [c_uint]
    dpfpdd_open.restype = c_void_p
    
    # Try to open
    handle = dpfpdd_open(0)
    
    if handle:
        print(f"✓ SUCCESS! Reader handle: {handle}")
        
        # Try to close
        dpfpdd_close = dll.dpfpdd_close
        dpfpdd_close.argtypes = [c_void_p]
        dpfpdd_close.restype = c_int
        
        result = dpfpdd_close(handle)
        print(f"✓ Closed reader: {result}")
        
        print("\n🎉 READER IS WORKING!")
        print("The SDK can access your fingerprint reader.")
        print("\nNext step: Run 'python digitalpersona_sdk_v2.py'")
        
    else:
        print("✗ Failed to open reader (returned NULL)")
        print("\nTrying alternative method...")
        
        print("\n" + "=" * 70)
        print("Test 2: Initialize then open")
        print("=" * 70)
        
        # Try init first
        dpfpdd_init = dll.dpfpdd_init
        dpfpdd_init.restype = c_int
        result = dpfpdd_init()
        print(f"  dpfpdd_init result: {result}")
        
        # Try open with NULL
        dpfpdd_open2 = dll.dpfpdd_open
        dpfpdd_open2.argtypes = [c_void_p]
        dpfpdd_open2.restype = c_void_p
        
        handle = dpfpdd_open2(None)
        
        if handle:
            print(f"✓ SUCCESS! Reader handle: {handle}")
            
            dpfpdd_close = dll.dpfpdd_close
            dpfpdd_close.argtypes = [c_void_p]
            dpfpdd_close.restype = c_int
            dpfpdd_close(handle)
            
            print("\n🎉 READER IS WORKING!")
            print("The SDK can access your fingerprint reader.")
            print("\nNext step: Run 'python digitalpersona_sdk_v2.py'")
        else:
            print("✗ Still failed")
            print("\n⚠️  TROUBLESHOOTING:")
            print("1. Try running this script as Administrator")
            print("2. Close any other fingerprint applications")
            print("3. Unplug and replug the reader")
            print("4. Restart your computer")
        
        # Cleanup
        dpfpdd_exit = dll.dpfpdd_exit
        dpfpdd_exit.restype = c_int
        dpfpdd_exit()
        
except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
    
    print("\n⚠️  TROUBLESHOOTING:")
    print("1. Make sure DigitalPersona SDK is installed")
    print("2. Try running as Administrator")
    print("3. Check if reader is being used by another program")

print("\n" + "=" * 70)
