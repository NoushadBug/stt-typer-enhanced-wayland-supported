"""Audio device control actions (PulseAudio/PipeWire)."""
import subprocess
import logging
import re

logger = logging.getLogger(__name__)


class AudioController:
    """Controls audio input/output devices using pactl/wpctl."""

    def __init__(self):
        self.audio_system = self._detect_audio_system()
        self.inputs = {}
        self.outputs = {}
        self._scan_devices()

    def _detect_audio_system(self) -> str:
        """Detect if using PulseAudio or PipeWire."""
        # Check for wpctl (PipeWire)
        if subprocess.run(['which', 'wpctl'], capture_output=True).returncode == 0:
            return 'pipewire'
        # Check for pactl (PulseAudio)
        elif subprocess.run(['which', 'pactl'], capture_output=True).returncode == 0:
            return 'pulseaudio'
        else:
            logger.error("No audio system found (need pactl or wpctl)")
            return 'unknown'

    def _scan_devices(self):
        """Scan available audio input and output devices."""
        try:
            if self.audio_system == 'pipewire':
                self._scan_pipewire()
            elif self.audio_system == 'pulseaudio':
                self._scan_pulseaudio()
        except Exception as e:
            logger.error(f"Error scanning audio devices: {e}")

    def _scan_pipewire(self):
        """Scan devices using wpctl (PipeWire)."""
        # Get sinks (outputs)
        result = subprocess.run(
            ['wpctl', 'status'],
            capture_output=True,
            text=True,
            timeout=5
        )

        lines = result.stdout.split('\n')
        current_section = None

        for line in lines:
            line_lower = line.lower()
            if 'audio' in line_lower:
                if 'sink' in line_lower or 'output' in line_lower:
                    current_section = 'output'
                elif 'source' in line_lower or 'input' in line_lower:
                    current_section = 'input'
            elif current_section and ('description:' in line_lower or 'name:' in line_lower):
                # Extract device name
                match = re.search(r'[v|\.]+(?:description|name):\s*(.+)', line, re.IGNORECASE)
                if match:
                    name = match.group(1).strip().strip('"\'')
                    # Clean up common prefixes
                    name = re.sub(r'^(ALSA|PulseAudio JDBC|BlueZ)', '', name).strip()
                    if name:
                        if current_section == 'output':
                            self.outputs[name.lower()] = name
                        elif current_section == 'input':
                            self.inputs[name.lower()] = name

        logger.info(f"Found {len(self.inputs)} inputs, {len(self.outputs)} outputs (PipeWire)")

    def _scan_pulseaudio(self):
        """Scan devices using pactl (PulseAudio)."""
        # Get sources (inputs)
        result = subprocess.run(
            ['pactl', 'list', 'sources'],
            capture_output=True,
            text=True,
            timeout=5
        )

        lines = result.stdout.split('\n')
        for line in lines:
            # Look for Name: in output
            match = re.search(r'Name:\s*(.+)', line)
            if match:
                name = match.group(1).strip().strip('"\'')
                name = re.sub(r'^.*\.audio_', '', name)  # Clean up prefix
                self.inputs[name.lower()] = name

        # Get sinks (outputs)
        result = subprocess.run(
            ['pactl', 'list', 'sinks'],
            capture_output=True,
            text=True,
            timeout=5
        )

        lines = result.stdout.split('\n')
        for line in lines:
            match = re.search(r'Name:\s*(.+)', line)
            if match:
                name = match.group(1).strip().strip('"\'')
                name = re.sub(r'^.*\.audio_', '', name)
                self.outputs[name.lower()] = name

        logger.info(f"Found {len(self.inputs)} inputs, {len(self.outputs)} outputs (PulseAudio)")

    def set_input(self, device_name: str) -> bool:
        """Set audio input device by name."""
        device_name = device_name.lower().strip()
        self._scan_devices()

        # Find device by fuzzy match
        matched_device = None
        for name in self.inputs.keys():
            if device_name in name or name in device_name:
                matched_device = self.inputs[name]
                break

        if not matched_device:
            logger.error(f"Audio input not found: {device_name}")
            logger.info(f"Available inputs: {', '.join(list(self.inputs.keys())}")
            return False

        try:
            if self.audio_system == 'pipewire':
                subprocess.run(
                    ['wpctl', 'set-default', matched_device],
                    check=True,
                    timeout=5
                )
            elif self.audio_system == 'pulseaudio':
                subprocess.run(
                    ['pactl', 'set-default-source', matched_device],
                    check=True,
                    timeout=5
                )

            logger.info(f"Set audio input to: {matched_device}")
            return True

        except Exception as e:
            logger.error(f"Error setting audio input: {e}")
            return False

    def set_output(self, device_name: str) -> bool:
        """Set audio output device by name."""
        device_name = device_name.lower().strip()
        self._scan_devices()

        matched_device = None
        for name in self.outputs.keys():
            if device_name in name or name in device_name:
                matched_device = self.outputs[name]
                break

        if not matched_device:
            logger.error(f"Audio output not found: {device_name}")
            logger.info(f"Available outputs: {', '.join(list(self.outputs.keys())}")
            return False

        try:
            if self.audio_system == 'pipewire':
                subprocess.run(
                    ['wpctl', 'set-default', matched_device],
                    check=True,
                    timeout=5
                )
            elif self.audio_system == 'pulseaudio':
                subprocess.run(
                    ['pactl', 'set-default-sink', matched_device],
                    check=True,
                    timeout=5
                )

            logger.info(f"Set audio output to: {matched_device}")
            return True

        except Exception as e:
            logger.error(f"Error setting audio output: {e}")
            return False

    def list_devices(self) -> str:
        """Return formatted list of audio devices."""
        self._scan_devices()
        output = "\n🎤 Audio Input Devices:\n"
        for name in self.inputs.keys():
            output += f"  • {name.capitalize()}\n"
        output += "\n🔊 Audio Output Devices:\n"
        for name in self.outputs.keys():
            output += f"  • {name.capitalize()}\n"
        return output


def audio_set_input(params: dict) -> bool:
    """Set audio input device."""
    controller = AudioController()
    device = params.get('device', '').strip()

    if not device:
        logger.error("No device specified")
        return False

    return controller.set_input(device)


def audio_set_output(params: dict) -> bool:
    """Set audio output device."""
    controller = AudioController()
    device = params.get('device', '').strip()

    if not device:
        logger.error("No device specified")
        return False

    return controller.set_output(device)


def audio_list(params: dict) -> bool:
    """List all audio devices."""
    controller = AudioController()
    print(controller.list_devices())
    return True
