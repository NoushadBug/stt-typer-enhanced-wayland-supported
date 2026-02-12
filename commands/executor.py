"""Command executor - routes voice commands to actions."""
import logging
from typing import Dict, Optional
from commands.config import CommandConfig, CommandPattern

# Import action modules
from commands.actions import bluetooth, audio, browser, terminal, app

logger = logging.getLogger(__name__)


class CommandExecutor:
    """Executes voice commands by routing to appropriate action handlers."""

    # Action registry - maps command actions to handler functions
    ACTION_HANDLERS = {
        # Bluetooth actions
        'bluetooth_connect': bluetooth.bluetooth_connect,
        'bluetooth_disconnect': bluetooth.bluetooth_disconnect,

        # Audio actions
        'audio_set_input': audio.audio_set_input,
        'audio_set_output': audio.audio_set_output,
        'audio_list': audio.audio_list,

        # Browser actions
        'browser_private': browser.browser_private,
        'browser_search_youtube': browser.browser_search_youtube,
        'browser_search_google': browser.browser_search_google,
        'browser_search_gemini': browser.browser_search_gemini,
        'browser_search_chatgpt': browser.browser_search_chatgpt,
        'browser_open': browser.browser_open,

        # Terminal actions
        'terminal_edit': terminal.terminal_edit,
        'terminal_run': terminal.terminal_run,
        'terminal_open': terminal.terminal_open,

        # App actions
        'app_launch': app.app_launch,
        'app_close': app.app_close,
    }

    def __init__(self):
        self.config = CommandConfig()

    def execute(self, command: CommandPattern, params: Dict) -> bool:
        """Execute a command with its parameters."""
        action_name = command.action

        if action_name not in self.ACTION_HANDLERS:
            logger.error(f"Unknown action: {action_name}")
            return False

        handler = self.ACTION_HANDLERS[action_name]

        try:
            logger.info(f"Executing: {command.name} with params: {params}")
            result = handler(params)

            if result:
                logger.info(f"Command succeeded: {command.name}")
            else:
                logger.warning(f"Command failed: {command.name}")

            return result

        except Exception as e:
            logger.error(f"Error executing command: {e}")
            return False

    def parse_and_execute(self, transcript: str) -> bool:
        """Parse transcript and execute matching command."""
        command, params = self.config.parse(transcript)

        if not command:
            # No command matched
            logger.info(f"No command matched in: {transcript}")
            return False

        logger.info(f"Matched command: {command.name}")
        return self.execute(command, params)

    def list_commands(self) -> str:
        """List all available commands."""
        output = "\n🎯 Voice Commands\n"
        output += "=" * 40 + "\n\n"

        # Group by category
        categories = {
            'bluetooth': '📶 Bluetooth',
            'audio': '🔊 Audio Devices',
            'browser': '🌐 Browser',
            'terminal': '💻 Terminal',
            'app': '📦 Applications'
        }

        for cat_id, cat_name in categories.items():
            commands = self.config.get_commands_by_category(cat_id)
            if commands:
                output += f"\n{cat_name}\n"
                for cmd in commands:
                    patterns = ', '.join([f'"{p.pattern}"' for p in cmd.patterns])
                    output += f"  • {cmd.description}\n"
                    output += f"    Patterns: {patterns}\n"

        return output


# Singleton instance
_executor_instance = None


def get_executor() -> CommandExecutor:
    """Get or create executor instance."""
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = CommandExecutor()
    return _executor_instance
