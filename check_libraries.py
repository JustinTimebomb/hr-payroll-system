"""
Check for existing Python libraries for DigitalPersona U.are.U 4500
"""

import subprocess
import sys

print("=" * 70)
print("🔍 Checking for DigitalPersona Python Libraries")
print("=" * 70)
print()

# Libraries to check
libraries = [
    'uareu4500',
    'digitalpersona',
    'dpapi',
    'pyfingerprint',
    'fingerprint',
]

print("Searching PyPI for fingerprint libraries...")
print()

for lib in libraries:
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'pip', 'search', lib],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0 and result.stdout:
            print(f"✓ Found results for '{lib}':")
            print(result.stdout[:500])
            print()
    except Exception as e:
        print(f"⚠️  Search for '{lib}' failed: {e}")

print()
print("=" * 70)
print("Checking installed packages...")
print("=" * 70)

try:
    result = subprocess.run(
        [sys.executable, '-m', 'pip', 'list'],
        capture_output=True,
        text=True
    )
    
    if 'fingerprint' in result.stdout.lower() or 'digital' in result.stdout.lower():
        print("Found fingerprint-related packages:")
        for line in result.stdout.split('\n'):
            if 'fingerprint' in line.lower() or 'digital' in line.lower():
                print(f"  {line}")
    else:
        print("No fingerprint packages currently installed")
except Exception as e:
    print(f"Error: {e}")

print()
print("=" * 70)
print("Recommendation:")
print("=" * 70)
print()
print("Since pip search is deprecated, let's try installing known libraries:")
print()
print("1. Try: pip install pyfingerprint")
print("2. Try: pip install SecuGen-FDx-Python (if you have SecuGen)")
print("3. Check GitHub for: uareu4500-python")
print()
print("Or we can use the DPUruNet DLLs directly with ctypes...")
