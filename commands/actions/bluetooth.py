"""Bluetooth device control actions."""
import subprocess
import logging
import re

logger = logging.getLogger(__name__)


class BluetoothController:
    """Controls Bluetooth devices using bluetoothctl."""

    def __init__(self):
        self.available_devices = {}
        self._scan_devices()

    def _scan_devices(self):
        """Scan for available Bluetooth devices."""
        try:
            # Get list of paired devices
            result = subprocess.run(
                ['bluetoothctl', 'paired-devices'],
                capture_output=True,
                text=True,
                timeout=10
            )

            # Parse output format: "Device Name (MAC address)"
            lines = result.stdout.strip().split('\n')
            for line in lines:
                # Format: "Device XX:XX:XX:XX:XX:XX:XX Name"
                match = re.search(r'Device ([0-9A-F:]+)\s+(.+)', line)
                if match:
                    mac_addr = match.group(1)
                    name = match.group(2).strip()
                    self.available_devices[name.lower()] = mac_addr
                    self.available_devices[mac_addr.lower()] = name

            logger.info(f"Found {len(self.available_devices)} Bluetooth devices")

        except FileNotFoundError:
            logger.error("bluetoothctl not found. Install bluez package.")
        except Exception as e:
            logger.error(f"Error scanning Bluetooth devices: {e}")

    def connect(self, device_name: str) -> bool:
        """Connect to a Bluetooth device by name."""
        device_name = device_name.lower().strip()

        # Refresh device list
        self._scan_devices()

        # Find device by name or MAC address
        mac_addr = self.available_devices.get(device_name)
        if not mac_addr:
            # Try partial name match
            for name, addr in self.available_devices.items():
                if device_name in name or name in device_name:
                    mac_addr = addr
                    break

        if not mac_addr:
            logger.error(f"Bluetooth device not found: {device_name}")
            return False

        try:
            # Power on Bluetooth controller if needed
            subprocess.run(['bluetoothctl', 'power', 'on'], check=False, timeout=5)

            # Connect to device
            result = subprocess.run(
                ['bluetoothctl', 'connect', mac_addr],
                capture_output=True,
                timeout=15
            )

            if result.returncode == 0:
                logger.info(f"Connected to Bluetooth device: {device_name}")
                return True
            else:
                logger.error(f"Failed to connect to {device_name}")
                return False

        except Exception as e:
            logger.error(f"Error connecting to Bluetooth: {e}")
            return False

    def disconnect(self, device_name: str) -> bool:
        """Disconnect from a Bluetooth device by name."""
        device_name = device_name.lower().strip()

        try:
            # Get connected devices
            result = subprocess.run(
                ['bluetoothctl', 'info'],
                capture_output=True,
                text=True,
                timeout=5
            )

            # Find the connected device's MAC
            connected_mac = None
            for addr, name in self.available_devices.items():
                if device_name in name or name in device_name:
                    connected_mac = addr
                    break

            if not connected_mac:
                # Try to disconnect any connected device
                result = subprocess.run(
                    ['bluetoothctl', 'disconnect'],
                    capture_output=True,
                    timeout=5
                )
                return result.returncode == 0

            # Disconnect specific device
            result = subprocess.run(
                ['bluetoothctl', 'disconnect', connected_mac],
                capture_output=True,
                timeout=5
            )

            if result.returncode == 0:
                logger.info(f"Disconnected from Bluetooth device: {device_name}")
                return True
            else:
                logger.error(f"Failed to disconnect from {device_name}")
                return False

        except Exception as e:
            logger.error(f"Error disconnecting Bluetooth: {e}")
            return False

    def list_devices(self) -> str:
        """Return formatted list of available devices."""
        self._scan_devices()
        output = "Available Bluetooth devices:\n"
        for name, addr in self.available_devices.items():
            if isinstance(name, str) and len(addr) > 10:
                output += f"  • {name.capitalize()} ({addr})\n"
        return output


def bluetooth_connect(params: dict) -> bool:
    """Connect to Bluetooth device."""
    controller = BluetoothController()
    device = params.get('device', '').strip()

    if not device:
        logger.error("No device specified for connection")
        return False

    # Handle multiple devices in one command: "connect X and disconnect Y"
    disconnect_device = params.get('disconnect_device', '').strip()
    if disconnect_device:
        controller.disconnect(disconnect_device)

    return controller.connect(device)


def bluetooth_disconnect(params: dict) -> bool:
    """Disconnect from Bluetooth device."""
    controller = BluetoothController()
    device = params.get('device', '').strip()

    if not device:
        logger.error("No device specified for disconnection")
        return False

    return controller.disconnect(device)
