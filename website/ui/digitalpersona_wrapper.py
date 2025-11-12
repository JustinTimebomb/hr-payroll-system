"""
DigitalPersona U.are.U 4500 Fingerprint Reader Integration
Python wrapper for the C# SimpleFingerprintCapture application

This module provides a clean Python interface to interact with the
U.are.U 4500 fingerprint reader through the compiled C# executable.

Author: System Integration
Date: 2024
"""

import os
import subprocess
import json
import base64
import tempfile
from pathlib import Path
from typing import Optional, Tuple, Dict
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class DigitalPersonaReader:
    """
    Python wrapper for U.are.U 4500 fingerprint reader
    Communicates with SimpleFingerprintCapture.exe C# application
    """

    def __init__(self):
        """Initialize the reader wrapper"""
        self.exe_path = self._find_executable()
        self.timeout = 30  # seconds to wait for fingerprint

    def _find_executable(self) -> Optional[Path]:
        """
        Find the SimpleFingerprintCapture.exe in expected locations

        Returns:
            Path to executable or None if not found
        """
        # Get the base project directory
        current_dir = Path(__file__).parent.parent.parent

        # Possible locations for the executable
        search_paths = [
            current_dir
            / "CSharp"
            / "bin"
            / "Release"
            / "net48"
            / "SimpleFingerprintCapture.exe",
            current_dir
            / "CSharp"
            / "bin"
            / "Debug"
            / "net48"
            / "SimpleFingerprintCapture.exe",
            current_dir / "CSharp" / "SimpleFingerprintCapture.exe",
            current_dir / "SimpleFingerprintCapture.exe",
        ]

        for path in search_paths:
            if path.exists():
                logger.info(f"Found fingerprint executable at: {path}")
                return path

        logger.error("SimpleFingerprintCapture.exe not found in any expected location")
        logger.error(f"Searched paths: {[str(p) for p in search_paths]}")
        return None

    def is_available(self) -> bool:
        """
        Check if the fingerprint reader is available

        Returns:
            True if reader can be accessed, False otherwise
        """
        if not self.exe_path:
            logger.warning("Executable not found")
            return False

        try:
            result = self._run_command("check")
            return result.get("success", False)
        except Exception as e:
            logger.error(f"Error checking reader availability: {e}")
            return False

    def _run_command(self, command: str, extra_args: list = None) -> Dict:
        """
        Run a command on the C# executable and parse JSON response

        Args:
            command: Command to execute (capture, verify, check, etc.)
            extra_args: Additional command-line arguments

        Returns:
            Dictionary containing the JSON response from the executable
        """
        if not self.exe_path:
            return {
                "success": False,
                "error": "SimpleFingerprintCapture.exe not found. Please build the C# project first.",
            }

        # Build command line arguments
        cmd_args = [str(self.exe_path), command]
        if extra_args:
            cmd_args.extend(extra_args)

        try:
            # Run the C# executable
            logger.debug(f"Running command: {' '.join(cmd_args)}")

            result = subprocess.run(
                cmd_args,
                capture_output=True,
                text=True,
                timeout=self.timeout + 5,  # Extra buffer time
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )

            # Parse JSON output
            if result.stdout.strip():
                try:
                    data = json.loads(result.stdout.strip())
                    logger.debug(f"Command result: {data.get('success', False)}")
                    return data
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse JSON output: {e}")
                    logger.error(f"Raw output: {result.stdout}")
                    return {
                        "success": False,
                        "error": f"Invalid JSON response: {result.stdout[:200]}",
                    }
            else:
                error_msg = (
                    result.stderr.strip()
                    if result.stderr
                    else "No output from executable"
                )
                logger.error(f"No output from executable. Error: {error_msg}")
                return {"success": False, "error": error_msg}

        except subprocess.TimeoutExpired:
            logger.warning("Fingerprint capture timeout - no finger detected")
            return {
                "success": False,
                "error": "Timeout: No fingerprint detected within time limit",
                "timeout": True,
            }
        except FileNotFoundError:
            logger.error(f"Executable not found at: {self.exe_path}")
            return {"success": False, "error": "Executable file not found"}
        except Exception as e:
            logger.error(f"Error running command: {e}", exc_info=True)
            return {"success": False, "error": str(e)}

    def capture_fingerprint(
        self, user_id: str = None
    ) -> Tuple[bool, Optional[str], Optional[str], int, str]:
        """
        Capture a fingerprint from the reader
        WAITS for user to place finger on sensor (up to 30 seconds)

        Args:
            user_id: Optional user identifier for logging

        Returns:
            Tuple of (success, image_base64, template_base64, quality_score, message)
            - success: Boolean indicating if capture was successful
            - image_base64: Base64 encoded fingerprint image (PNG)
            - template_base64: Base64 encoded fingerprint template for matching
            - quality_score: Quality score (0-100)
            - message: Status or error message
        """
        logger.info(f"Starting fingerprint capture for user: {user_id or 'Unknown'}")

        result = self._run_command("capture")

        if result.get("success"):
            image_b64 = result.get("image")
            template_b64 = result.get("template")
            quality = result.get("quality", 0)
            message = result.get("message", "Fingerprint captured successfully")

            logger.info(f"Capture successful - Quality: {quality}%")
            return True, image_b64, template_b64, quality, message
        else:
            error = result.get("error", "Unknown error")
            logger.warning(f"Capture failed: {error}")
            return False, None, None, 0, error

    def verify_fingerprint(self, template_base64: str) -> Tuple[bool, float, str]:
        """
        Verify a captured fingerprint against a stored template

        Args:
            template_base64: Base64 encoded template to verify against

        Returns:
            Tuple of (matched, confidence_score, message)
            - matched: Boolean indicating if fingerprint matches
            - confidence_score: Match confidence (0.0-1.0)
            - message: Status or error message
        """
        logger.info("Starting fingerprint verification")

        # Save template to temporary file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(template_base64)
            temp_path = f.name

        try:
            result = self._run_command("verify", [temp_path])

            if result.get("success"):
                matched = result.get("matched", False)
                confidence = result.get("confidence", 0.0)
                message = result.get("message", "Verification completed")

                logger.info(
                    f"Verification result: {matched} (confidence: {confidence:.2%})"
                )
                return matched, confidence, message
            else:
                error = result.get("error", "Verification failed")
                logger.warning(f"Verification error: {error}")
                return False, 0.0, error

        finally:
            # Clean up temp file
            try:
                os.unlink(temp_path)
            except:
                pass

    def match_templates(
        self, template1_base64: str, template2_base64: str
    ) -> Tuple[bool, float]:
        """
        Compare two fingerprint templates directly
        Useful for 1:N matching against database

        Args:
            template1_base64: First template (Base64)
            template2_base64: Second template (Base64)

        Returns:
            Tuple of (matched, confidence_score)
        """
        # This would require additional C# implementation
        # For now, use verify_fingerprint with one template
        logger.info("Comparing two fingerprint templates")

        # Save first template to temp file
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(template1_base64)
            temp_path = f.name

        try:
            # Use second template as the "captured" one (would need C# modification)
            result = self._run_command("match", [temp_path, template2_base64])

            if result.get("success"):
                matched = result.get("matched", False)
                confidence = result.get("confidence", 0.0)
                return matched, confidence
            else:
                return False, 0.0

        finally:
            try:
                os.unlink(temp_path)
            except:
                pass

    def save_fingerprint_image(self, image_base64: str, save_path: str) -> bool:
        """
        Save a fingerprint image to disk

        Args:
            image_base64: Base64 encoded image data
            save_path: Path where to save the image

        Returns:
            True if saved successfully
        """
        try:
            # Decode base64 to binary
            image_data = base64.b64decode(image_base64)

            # Ensure directory exists
            os.makedirs(os.path.dirname(save_path), exist_ok=True)

            # Write to file
            with open(save_path, "wb") as f:
                f.write(image_data)

            logger.info(f"Fingerprint image saved to: {save_path}")
            return True

        except Exception as e:
            logger.error(f"Error saving fingerprint image: {e}")
            return False

    def get_reader_info(self) -> Dict:
        """
        Get information about the connected fingerprint reader

        Returns:
            Dictionary with reader information
        """
        result = self._run_command("info")

        if result.get("success"):
            return {
                "device_name": result.get("device_name", "U.are.U 4500"),
                "serial_number": result.get("serial_number", "N/A"),
                "sdk_version": result.get("sdk_version", "N/A"),
                "status": "Connected",
            }
        else:
            return {
                "device_name": "U.are.U 4500",
                "status": "Not Connected",
                "error": result.get("error"),
            }


# Singleton instance for application-wide use
_reader_instance = None


def get_reader() -> DigitalPersonaReader:
    """
    Get the global fingerprint reader instance (Singleton pattern)

    Returns:
        DigitalPersonaReader instance
    """
    global _reader_instance
    if _reader_instance is None:
        _reader_instance = DigitalPersonaReader()
    return _reader_instance


# Convenience functions for quick access
def capture_fingerprint(user_id: str = None):
    """Quick capture function"""
    return get_reader().capture_fingerprint(user_id)


def verify_fingerprint(template_base64: str):
    """Quick verify function"""
    return get_reader().verify_fingerprint(template_base64)


def is_reader_available():
    """Quick availability check"""
    return get_reader().is_available()


if __name__ == "__main__":
    """Test the fingerprint reader"""
    print("=" * 70)
    print("U.are.U 4500 Fingerprint Reader Test")
    print("=" * 70)

    reader = DigitalPersonaReader()

    print(f"\nExecutable path: {reader.exe_path}")
    print(f"Reader available: {reader.is_available()}")

    if reader.is_available():
        print("\n" + "=" * 70)
        print("CAPTURE TEST")
        print("=" * 70)
        print("Place your finger on the scanner...")

        success, image, template, quality, message = reader.capture_fingerprint(
            "TEST_USER"
        )

        if success:
            print(f"✓ SUCCESS!")
            print(f"  Quality: {quality}%")
            print(f"  Image size: {len(image)} bytes (Base64)")
            print(f"  Template size: {len(template)} bytes (Base64)")
            print(f"  Message: {message}")

            # Test saving image
            test_image_path = "test_fingerprint.png"
            if reader.save_fingerprint_image(image, test_image_path):
                print(f"  Image saved to: {test_image_path}")
        else:
            print(f"✗ FAILED: {message}")
    else:
        print("\n✗ Reader not available")
        print("\nTroubleshooting:")
        print("1. Build the C# project: cd CSharp && dotnet build")
        print("2. Ensure U.are.U 4500 is connected via USB")
        print("3. Check that DigitalPersona drivers are installed")
        print("4. Run as Administrator if needed")

    print("\n" + "=" * 70)
