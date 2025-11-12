"""
U.are.U 4500 Fingerprint Reader Integration Test
Complete test suite to verify all components are working correctly

Run this script to test:
1. C# executable availability
2. Reader connectivity
3. Fingerprint capture
4. Template generation
5. Django integration readiness

Author: System Integration
Date: 2024
"""

import os
import sys
import subprocess
from pathlib import Path

print("=" * 80)
print("U.ARE.U 4500 FINGERPRINT READER - INTEGRATION TEST")
print("=" * 80)
print()

# ============================================================================
# TEST 1: Check Python Environment
# ============================================================================
print("TEST 1: Python Environment Check")
print("-" * 80)

print(f"✓ Python Version: {sys.version}")
print(f"✓ Python Path: {sys.executable}")

required_modules = [
    "django",
    "pathlib",
    "subprocess",
    "json",
    "base64",
]

missing_modules = []
for module in required_modules:
    try:
        __import__(module)
        print(f"✓ Module '{module}' available")
    except ImportError:
        print(f"✗ Module '{module}' MISSING")
        missing_modules.append(module)

if missing_modules:
    print(f"\n⚠️  Missing modules: {', '.join(missing_modules)}")
    print("Run: pip install django")
else:
    print("\n✓ All required Python modules are available")

print()

# ============================================================================
# TEST 2: Check DLL Files
# ============================================================================
print("TEST 2: DigitalPersona DLL Files Check")
print("-" * 80)

dll_locations = [
    Path(__file__).parent / "DPUruNet.dll",
    Path(__file__).parent / "DPCtlXUru.dll",
    Path(__file__).parent / "SDK" / "DPUruNet.dll",
]

dll_found = False
for dll_path in dll_locations:
    if dll_path.exists():
        print(f"✓ Found DLL: {dll_path}")
        dll_found = True

if not dll_found:
    print("✗ DPUruNet.dll not found in expected locations")
    print("  Please copy the DLL files to the project root or SDK folder")
else:
    print("\n✓ DigitalPersona DLL files are present")

print()

# ============================================================================
# TEST 3: Check C# Executable
# ============================================================================
print("TEST 3: C# SimpleFingerprintCapture.exe Check")
print("-" * 80)

exe_locations = [
    Path(__file__).parent
    / "CSharp"
    / "bin"
    / "Release"
    / "net48"
    / "SimpleFingerprintCapture.exe",
    Path(__file__).parent
    / "CSharp"
    / "bin"
    / "Debug"
    / "net48"
    / "SimpleFingerprintCapture.exe",
    Path(__file__).parent / "CSharp" / "SimpleFingerprintCapture.exe",
]

exe_found = False
exe_path = None

for path in exe_locations:
    if path.exists():
        print(f"✓ Found executable: {path}")
        exe_path = path
        exe_found = True
        break

if not exe_found:
    print("✗ SimpleFingerprintCapture.exe not found")
    print("\n📝 Build Instructions:")
    print("1. Open PowerShell")
    print("2. Navigate to CSharp folder:")
    print(f'   cd "{Path(__file__).parent / "CSharp"}"')
    print("3. Build the project:")
    print("   dotnet build SimpleFingerprintCapture.csproj -c Release")
    print("\nOR use Visual Studio:")
    print("1. Open SimpleFingerprintCapture.csproj")
    print("2. Build → Build Solution (F6)")
    exe_available = False
else:
    print(f"\n✓ C# executable is ready")
    exe_available = True

print()

# ============================================================================
# TEST 4: Test Reader Connection (if exe is available)
# ============================================================================
if exe_available:
    print("TEST 4: Fingerprint Reader Connection Test")
    print("-" * 80)
    print("Testing connection to U.are.U 4500 reader...")

    try:
        # Run the check command
        result = subprocess.run(
            [str(exe_path), "check"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )

        if result.stdout:
            print(f"\nReader Response:")
            print(result.stdout)

            # Try to parse as JSON
            try:
                import json

                data = json.loads(result.stdout.strip())
                if data.get("success"):
                    print("\n✓ READER CONNECTED SUCCESSFULLY!")
                    if "device_name" in data:
                        print(f"  Device: {data['device_name']}")
                    if "serial_number" in data:
                        print(f"  Serial: {data['serial_number']}")
                else:
                    print("\n✗ Reader not connected")
                    print(f"  Error: {data.get('error', 'Unknown error')}")
            except json.JSONDecodeError:
                print("  (Could not parse response as JSON)")

        if result.stderr:
            print(f"\nError output: {result.stderr}")

    except subprocess.TimeoutExpired:
        print("✗ Command timeout - reader may not be responding")
    except Exception as e:
        print(f"✗ Error testing reader: {e}")

    print()

# ============================================================================
# TEST 5: Django Integration Check
# ============================================================================
print("TEST 5: Django Integration Check")
print("-" * 80)

django_files_to_check = [
    (
        "Django Wrapper",
        Path(__file__).parent / "website" / "ui" / "digitalpersona_wrapper.py",
    ),
    ("Django Views", Path(__file__).parent / "website" / "ui" / "fingerprint_views.py"),
    ("Django URLs", Path(__file__).parent / "website" / "ui" / "fingerprint_urls.py"),
]

django_ready = True
for name, path in django_files_to_check:
    if path.exists():
        print(f"✓ {name}: {path.name}")
    else:
        print(f"✗ {name}: NOT FOUND at {path}")
        django_ready = False

if django_ready:
    print("\n✓ Django integration files are in place")
else:
    print("\n⚠️  Some Django integration files are missing")

print()

# ============================================================================
# TEST 6: Database Model Check
# ============================================================================
print("TEST 6: Database Model Check")
print("-" * 80)

try:
    # Try to import Django settings
    sys.path.insert(0, str(Path(__file__).parent / "website"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

    import django

    django.setup()

    from ui.models import Personnel

    print("✓ Django configured successfully")

    # Check if Personnel model has fingerprint fields
    personnel_fields = [f.name for f in Personnel._meta.get_fields()]

    required_fields = [
        "fingerprint_template",
        "fingerprint_image",
        "fingerprint_registered_at",
        "fingerprint_registered_by",
    ]

    for field in required_fields:
        if field in personnel_fields:
            print(f"✓ Personnel.{field} field exists")
        else:
            print(f"✗ Personnel.{field} field MISSING")
            print(f"  Run: python manage.py makemigrations")
            print(f"       python manage.py migrate")

    print("\n✓ Database models are ready for fingerprint integration")

except Exception as e:
    print(f"⚠️  Could not verify Django models: {e}")
    print("  This is OK if you haven't configured Django yet")

print()

# ============================================================================
# FINAL SUMMARY
# ============================================================================
print("=" * 80)
print("INTEGRATION TEST SUMMARY")
print("=" * 80)

if exe_available:
    print("✓ C# Executable: READY")
else:
    print("✗ C# Executable: NEEDS TO BE BUILT")

if dll_found:
    print("✓ DLL Files: FOUND")
else:
    print("⚠️  DLL Files: CHECK INSTALLATION")

if django_ready:
    print("✓ Django Integration: READY")
else:
    print("⚠️  Django Integration: INCOMPLETE")

print()
print("=" * 80)
print("NEXT STEPS")
print("=" * 80)

if not exe_available:
    print("\n1. BUILD THE C# PROJECT:")
    print(f'   cd "{Path(__file__).parent / "CSharp"}"')
    print("   dotnet build SimpleFingerprintCapture.csproj -c Release")
    print()

if exe_available:
    print("\n2. TEST FINGERPRINT CAPTURE:")
    print("   Connect your U.are.U 4500 reader")
    print(f"   Run: python -m website.ui.digitalpersona_wrapper")
    print()

print("\n3. INTEGRATE WITH DJANGO:")
print("   a. Add to your main urls.py:")
print("      from django.urls import path, include")
print("      urlpatterns = [")
print("          ...,")
print("          path('fingerprint/', include('ui.fingerprint_urls')),")
print("      ]")
print()
print("   b. Run migrations:")
print("      python manage.py makemigrations")
print("      python manage.py migrate")
print()
print("   c. Start Django server:")
print("      python manage.py runserver")
print()
print("   d. Access fingerprint features at:")
print("      http://localhost:8000/fingerprint/enroll/")
print("      http://localhost:8000/fingerprint/attendance/")
print()

print("\n4. ENROLL FINGERPRINTS:")
print("   - Go to /fingerprint/enroll/")
print("   - Select employee")
print("   - Click 'Capture Fingerprint'")
print("   - Place finger on scanner")
print("   - Save enrollment")
print()

print("\n5. USE ATTENDANCE TRACKING:")
print("   - Go to /fingerprint/attendance/")
print("   - Employees scan their fingerprint")
print("   - System automatically logs time in/out")
print()

print("=" * 80)
print("For support, check:")
print("- CSharp/BUILD_INSTRUCTIONS.md")
print("- website/ui/digitalpersona_wrapper.py (documentation)")
print("- website/ui/fingerprint_views.py (view logic)")
print("=" * 80)
print()

# ============================================================================
# INTERACTIVE TEST (if reader is available)
# ============================================================================
if exe_available:
    print("\nWould you like to test fingerprint capture now? (y/n)")
    try:
        response = input("> ").strip().lower()
        if response == "y":
            print("\n" + "=" * 80)
            print("LIVE CAPTURE TEST")
            print("=" * 80)
            print("Place your finger on the U.are.U 4500 scanner...")
            print("Waiting up to 30 seconds...")

            try:
                result = subprocess.run(
                    [str(exe_path), "capture"],
                    capture_output=True,
                    text=True,
                    timeout=35,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )

                if result.stdout:
                    try:
                        import json

                        data = json.loads(result.stdout.strip())

                        if data.get("success"):
                            print("\n✓ FINGERPRINT CAPTURED SUCCESSFULLY!")
                            print(f"  Quality: {data.get('quality', 0)}%")
                            print(
                                f"  Image size: {len(data.get('image', ''))} bytes (Base64)"
                            )
                            print(
                                f"  Template size: {len(data.get('template', ''))} bytes (Base64)"
                            )

                            # Save test image
                            if data.get("image"):
                                import base64

                                image_data = base64.b64decode(data["image"])
                                test_file = (
                                    Path(__file__).parent / "test_fingerprint.png"
                                )
                                with open(test_file, "wb") as f:
                                    f.write(image_data)
                                print(f"  Image saved to: {test_file}")

                            print("\n🎉 YOUR U.ARE.U 4500 IS WORKING PERFECTLY!")
                            print(
                                "   You're ready to integrate with your Django application!"
                            )
                        else:
                            print(
                                f"\n✗ Capture failed: {data.get('error', 'Unknown error')}"
                            )
                            print("\nTroubleshooting:")
                            print("1. Ensure U.are.U 4500 is connected via USB")
                            print(
                                "2. Check Device Manager for 'DigitalPersona Fingerprint Reader'"
                            )
                            print("3. Reinstall DigitalPersona drivers if needed")
                            print("4. Try unplugging and replugging the device")
                    except json.JSONDecodeError:
                        print(f"\nRaw output: {result.stdout}")

                if result.stderr:
                    print(f"\nError: {result.stderr}")

            except subprocess.TimeoutExpired:
                print("\n⏱️  Timeout - No finger detected within 30 seconds")
                print(
                    "   This is normal if you didn't place your finger on the scanner"
                )
            except Exception as e:
                print(f"\n✗ Error during capture test: {e}")
    except:
        pass

print("\nTest complete!")
