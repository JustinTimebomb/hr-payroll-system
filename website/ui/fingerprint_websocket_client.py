"""
WebSocket Client for DigitalPersona U.are.U 4500 Fingerprint Reader
Communicates with the existing SimpleFingerprintCapture.exe WebSocket server

This module provides a Python interface to the C# WebSocket server that's already working.
No need to rebuild the C# application!

Author: System Integration
Date: 2024
"""

import asyncio
import websockets
import json
import base64
import logging
from typing import Optional, Tuple, Dict
import threading
import time

logger = logging.getLogger(__name__)


class FingerprintWebSocketClient:
    """
    WebSocket client for communicating with SimpleFingerprintCapture.exe
    """

    def __init__(self, ws_url="ws://127.0.0.1:8765/fingerprint"):
        self.ws_url = ws_url
        self.websocket = None
        self.response_data = None
        self.waiting_for_response = False
        self.timeout = 35  # seconds

    async def connect(self):
        """Connect to the WebSocket server"""
        try:
            self.websocket = await websockets.connect(self.ws_url)
            logger.info(f"Connected to fingerprint WebSocket server: {self.ws_url}")
            return True
        except Exception as e:
            logger.error(f"Failed to connect to WebSocket server: {e}")
            return False

    async def disconnect(self):
        """Disconnect from the WebSocket server"""
        if self.websocket:
            await self.websocket.close()
            self.websocket = None
            logger.info("Disconnected from WebSocket server")

    async def send_and_receive(self, message: str, timeout: int = None) -> Dict:
        """
        Send a message and wait for response

        Args:
            message: Message to send (e.g., "capture" or JSON string)
            timeout: Timeout in seconds

        Returns:
            Dictionary with response data
        """
        if timeout is None:
            timeout = self.timeout

        try:
            # Send message
            await self.websocket.send(message)
            logger.debug(f"Sent message: {message[:50]}...")

            # Wait for response with timeout
            response = await asyncio.wait_for(self.websocket.recv(), timeout=timeout)

            # Parse JSON response
            try:
                data = json.loads(response)
                return data
            except json.JSONDecodeError:
                # If not JSON, return as text
                return {"status": "info", "message": response}

        except asyncio.TimeoutError:
            logger.warning("WebSocket response timeout")
            return {
                "status": "error",
                "message": "Timeout waiting for fingerprint scan",
            }
        except Exception as e:
            logger.error(f"WebSocket communication error: {e}")
            return {"status": "error", "message": str(e)}

    async def capture_fingerprint(
        self,
    ) -> Tuple[bool, Optional[str], Optional[str], int, str]:
        """
        Capture a fingerprint

        Returns:
            Tuple of (success, image_base64, template_base64, quality, message)
        """
        try:
            # Send capture command
            response = await self.send_and_receive("capture", timeout=35)

            # Check response status
            if response.get("status") == "success":
                # Extract data
                image_b64 = response.get("png", "")
                template_b64 = response.get("fmd", "")
                quality_str = response.get("quality", "0")

                # Parse quality (it might be a string like "GOOD" or a number)
                try:
                    quality = int(quality_str)
                except ValueError:
                    # Map quality strings to numbers
                    quality_map = {"GOOD": 80, "MEDIUM": 60, "FAIR": 50, "POOR": 30}
                    quality = quality_map.get(quality_str.upper(), 50)

                message = "Fingerprint captured successfully"
                return True, image_b64, template_b64, quality, message

            else:
                error = response.get("message", "Failed to capture fingerprint")
                return False, None, None, 0, error

        except Exception as e:
            logger.error(f"Error during fingerprint capture: {e}")
            return False, None, None, 0, str(e)

    async def identify_fingerprint(
        self, templates: list
    ) -> Tuple[bool, Optional[Dict], str]:
        """
        Identify employee by fingerprint (1:N matching)

        Args:
            templates: List of dicts with keys: employee_id, name, emp_id, template

        Returns:
            Tuple of (success, employee_data, message)
        """
        try:
            # Build identify request
            request = {"action": "identify", "templates": templates}

            # Send request
            response = await self.send_and_receive(
                json.dumps(request),
                timeout=45,  # Longer timeout for identification
            )

            # Check response type
            if response.get("type") == "identification_success":
                employee_data = {
                    "employee_id": response.get("employee_id"),
                    "name": response.get("employee_name"),
                    "emp_id": response.get("emp_id"),
                }
                return True, employee_data, "Employee identified successfully"

            elif response.get("type") == "identification_failed":
                return False, None, "Fingerprint not recognized"

            else:
                error = response.get("message", "Identification failed")
                return False, None, error

        except Exception as e:
            logger.error(f"Error during fingerprint identification: {e}")
            return False, None, str(e)


# Synchronous wrapper functions for use in Django views
def _run_async(coro):
    """Helper to run async functions in sync context"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def capture_fingerprint_sync(
    ws_url="ws://127.0.0.1:8765/fingerprint",
) -> Tuple[bool, Optional[str], Optional[str], int, str]:
    """
    Synchronous version of capture_fingerprint for use in Django views

    Returns:
        Tuple of (success, image_base64, template_base64, quality, message)
    """

    async def _capture():
        client = FingerprintWebSocketClient(ws_url)
        if not await client.connect():
            return False, None, None, 0, "Failed to connect to fingerprint reader"

        try:
            result = await client.capture_fingerprint()
            return result
        finally:
            await client.disconnect()

    return _run_async(_capture())


def identify_fingerprint_sync(
    templates: list, ws_url="ws://127.0.0.1:8765/fingerprint"
) -> Tuple[bool, Optional[Dict], str]:
    """
    Synchronous version of identify_fingerprint for use in Django views

    Args:
        templates: List of dicts with employee fingerprint data

    Returns:
        Tuple of (success, employee_data, message)
    """

    async def _identify():
        client = FingerprintWebSocketClient(ws_url)
        if not await client.connect():
            return False, None, "Failed to connect to fingerprint reader"

        try:
            result = await client.identify_fingerprint(templates)
            return result
        finally:
            await client.disconnect()

    return _run_async(_identify())


def check_websocket_server(ws_url="ws://127.0.0.1:8765/fingerprint") -> bool:
    """
    Check if WebSocket server is running

    Returns:
        True if server is reachable, False otherwise
    """

    async def _check():
        try:
            client = FingerprintWebSocketClient(ws_url)
            connected = await client.connect()
            if connected:
                await client.disconnect()
            return connected
        except:
            return False

    return _run_async(_check())


# Usage example
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    print("=" * 70)
    print("Fingerprint WebSocket Client Test")
    print("=" * 70)
    print()
    print("Make sure SimpleFingerprintCapture.exe is running!")
    print(
        "It should show: 'WebSocket server started on ws://127.0.0.1:8765/fingerprint'"
    )
    print()

    # Test connection
    print("Testing WebSocket connection...")
    if check_websocket_server():
        print("✓ WebSocket server is running")
        print()

        # Test capture
        print("Testing fingerprint capture...")
        print("Please place your finger on the scanner...")
        success, image, template, quality, message = capture_fingerprint_sync()

        if success:
            print(f"✓ Capture successful!")
            print(f"  Quality: {quality}%")
            print(f"  Image size: {len(image)} bytes")
            print(f"  Template size: {len(template)} bytes")
            print(f"  Message: {message}")
        else:
            print(f"✗ Capture failed: {message}")
    else:
        print("✗ WebSocket server is not running")
        print()
        print("Please start SimpleFingerprintCapture.exe first:")
        print("1. Open Command Prompt or PowerShell")
        print("2. Navigate to: CSharp\\bin\\Release\\net48\\")
        print("3. Run: SimpleFingerprintCapture.exe")
        print("4. Leave it running in the background")
        print("5. Then run this script again")
