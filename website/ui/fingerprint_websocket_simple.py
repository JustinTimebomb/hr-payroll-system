"""
Simple Synchronous WebSocket Client for DigitalPersona U.are.U 4500
No asyncio - just simple synchronous communication
Works with existing SimpleFingerprintCapture.exe WebSocket server

Author: System Integration
Date: 2024
"""

import socket
import json
import base64
import time
import logging
from typing import Optional, Tuple, Dict

logger = logging.getLogger(__name__)


class SimpleFingerprintClient:
    """
    Simple synchronous WebSocket client for fingerprint reader
    """

    def __init__(self, host="127.0.0.1", port=8765):
        self.host = host
        self.port = port
        self.socket = None
        self.timeout = 35  # seconds

    def connect(self) -> bool:
        """Connect to WebSocket server"""
        try:
            # Create socket
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(5)  # 5 second connection timeout

            # Connect
            self.socket.connect((self.host, self.port))

            # Send WebSocket upgrade request
            upgrade_request = (
                f"GET /fingerprint HTTP/1.1\r\n"
                f"Host: {self.host}:{self.port}\r\n"
                f"Upgrade: websocket\r\n"
                f"Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                f"Sec-WebSocket-Version: 13\r\n"
                f"\r\n"
            )
            self.socket.sendall(upgrade_request.encode())

            # Read response
            response = self.socket.recv(4096).decode()

            if "101 Switching Protocols" in response:
                logger.info("WebSocket connection established")
                self.socket.settimeout(self.timeout)
                return True
            else:
                logger.error(f"WebSocket upgrade failed: {response}")
                return False

        except Exception as e:
            logger.error(f"Connection error: {e}")
            if self.socket:
                self.socket.close()
                self.socket = None
            return False

    def disconnect(self):
        """Disconnect from server"""
        if self.socket:
            try:
                self.socket.close()
            except:
                pass
            self.socket = None
            logger.info("Disconnected from WebSocket server")

    def send_message(self, message: str):
        """Send WebSocket message"""
        if not self.socket:
            raise Exception("Not connected")

        # Create WebSocket frame (simple text frame)
        payload = message.encode("utf-8")
        frame = bytearray()
        frame.append(0x81)  # FIN + text frame

        length = len(payload)
        if length <= 125:
            frame.append(length | 0x80)  # Masked
        elif length <= 65535:
            frame.append(126 | 0x80)
            frame.extend(length.to_bytes(2, "big"))
        else:
            frame.append(127 | 0x80)
            frame.extend(length.to_bytes(8, "big"))

        # Masking key (required for client-to-server)
        mask = bytes([0x12, 0x34, 0x56, 0x78])
        frame.extend(mask)

        # Masked payload
        masked_payload = bytearray()
        for i, byte in enumerate(payload):
            masked_payload.append(byte ^ mask[i % 4])
        frame.extend(masked_payload)

        self.socket.sendall(bytes(frame))
        logger.debug(f"Sent: {message[:50]}...")

    def receive_message(self) -> str:
        """Receive WebSocket message"""
        if not self.socket:
            raise Exception("Not connected")

        # Read frame header
        header = self.socket.recv(2)
        if len(header) < 2:
            raise Exception("Connection closed")

        # Parse header
        fin = (header[0] & 0x80) != 0
        opcode = header[0] & 0x0F
        masked = (header[1] & 0x80) != 0
        length = header[1] & 0x7F

        # Get extended length if needed
        if length == 126:
            length_bytes = self.socket.recv(2)
            length = int.from_bytes(length_bytes, "big")
        elif length == 127:
            length_bytes = self.socket.recv(8)
            length = int.from_bytes(length_bytes, "big")

        # Get mask if present (shouldn't be for server-to-client)
        if masked:
            mask = self.socket.recv(4)

        # Read payload
        payload = bytearray()
        while len(payload) < length:
            chunk = self.socket.recv(min(4096, length - len(payload)))
            if not chunk:
                raise Exception("Connection closed during read")
            payload.extend(chunk)

        # Unmask if needed
        if masked:
            unmasked = bytearray()
            for i, byte in enumerate(payload):
                unmasked.append(byte ^ mask[i % 4])
            payload = unmasked

        message = payload.decode("utf-8")
        logger.debug(f"Received: {message[:50]}...")
        return message

    def send_and_receive(self, message: str, timeout: int = None) -> Dict:
        """Send message and wait for response"""
        if timeout:
            old_timeout = self.socket.gettimeout()
            self.socket.settimeout(timeout)

        try:
            self.send_message(message)
            response = self.receive_message()

            # Try to parse as JSON
            try:
                data = json.loads(response)
                return data
            except json.JSONDecodeError:
                return {"status": "info", "message": response}

        except socket.timeout:
            return {"status": "error", "message": "Timeout waiting for response"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
        finally:
            if timeout:
                self.socket.settimeout(old_timeout)

    def capture_fingerprint(
        self,
    ) -> Tuple[bool, Optional[str], Optional[str], int, str]:
        """
        Capture fingerprint
        Returns: (success, image_base64, template_base64, quality, message)
        """
        try:
            if not self.socket:
                if not self.connect():
                    return (
                        False,
                        None,
                        None,
                        0,
                        "Failed to connect to fingerprint reader",
                    )

            # Send capture command
            response = self.send_and_receive("capture", timeout=35)

            # Check response
            if response.get("status") == "success":
                image = response.get("png", "")
                template = response.get("fmd", "")
                quality_str = response.get("quality", "0")

                # Parse quality
                try:
                    quality = int(quality_str)
                except ValueError:
                    quality_map = {"GOOD": 80, "MEDIUM": 60, "FAIR": 50, "POOR": 30}
                    quality = quality_map.get(str(quality_str).upper(), 50)

                return (
                    True,
                    image,
                    template,
                    quality,
                    "Fingerprint captured successfully",
                )
            else:
                error = response.get("message", "Capture failed")
                return False, None, None, 0, error

        except Exception as e:
            logger.error(f"Capture error: {e}", exc_info=True)
            return False, None, None, 0, str(e)
        finally:
            self.disconnect()


# Synchronous helper functions
def check_websocket_server_simple(host="127.0.0.1", port=8765) -> bool:
    """Check if WebSocket server is running"""
    try:
        client = SimpleFingerprintClient(host, port)
        connected = client.connect()
        client.disconnect()
        return connected
    except:
        return False


def capture_fingerprint_simple(
    host="127.0.0.1", port=8765
) -> Tuple[bool, Optional[str], Optional[str], int, str]:
    """
    Simple synchronous fingerprint capture
    Returns: (success, image_base64, template_base64, quality, message)
    """
    client = SimpleFingerprintClient(host, port)
    return client.capture_fingerprint()


# Test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    print("=" * 70)
    print("Simple WebSocket Fingerprint Client Test")
    print("=" * 70)
    print()
    print("Make sure SimpleFingerprintCapture.exe is running!")
    print()

    # Test connection
    print("Testing connection...")
    if check_websocket_server_simple():
        print("✓ Connected to WebSocket server")
        print()

        # Test capture
        print("Testing capture... Place your finger on the scanner...")
        success, image, template, quality, message = capture_fingerprint_simple()

        if success:
            print(f"✓ Capture successful!")
            print(f"  Quality: {quality}%")
            print(f"  Image size: {len(image)} bytes")
            print(f"  Template size: {len(template)} bytes")
        else:
            print(f"✗ Capture failed: {message}")
    else:
        print("✗ Cannot connect to WebSocket server")
        print("  Make sure SimpleFingerprintCapture.exe is running")
