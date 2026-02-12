"""Command configuration for voice control system."""
import os
import re
from typing import Dict, List, Optional, Callable
import yaml


class CommandPattern:
    """Defines a voice command pattern and its action."""

    def __init__(
        self,
        name: str,
        patterns: List[str],
        action: str,
        category: str,
        description: str = ""
    ):
        self.name = name
        self.patterns = [re.compile(p, re.IGNORECASE) for p in patterns]
        self.action = action
        self.category = category
        self.description = description

    def match(self, transcript: str) -> Optional[Dict]:
        """Try to match transcript against this command's patterns."""
        for pattern in self.patterns:
            match = pattern.search(transcript)
            if match:
                return match.groupdict()
        return None


class CommandConfig:
    """Loads and manages voice command definitions."""

    # Built-in command definitions
    BUILTIN_COMMANDS = [
        # Bluetooth Commands
        CommandPattern(
            name="bluetooth_connect",
            patterns=[r"connect (?:to )?(?P<device>[^,]+?)(?: and disconnect (?P<disconnect_device>[^,]+))?"],
            action="bluetooth_connect",
            category="bluetooth",
            description="Connect to Bluetooth device (optionally disconnect another first)"
        ),
        CommandPattern(
            name="bluetooth_disconnect",
            patterns=[r"disconnect (?:from )?(?P<device>.+)"],
            action="bluetooth_disconnect",
            category="bluetooth",
            description="Disconnect from Bluetooth device"
        ),

        # Audio Device Commands
        CommandPattern(
            name="audio_set_input",
            patterns=[r"set (?:audio )?(?:input )?(?:device )?(?P<device>.+?)(?: as input)?"],
            action="audio_set_input",
            category="audio",
            description="Set audio input device by name"
        ),
        CommandPattern(
            name="audio_set_output",
            patterns=[r"set audio output (?:device )?(?P<device>.+)"],
            action="audio_set_output",
            category="audio",
            description="Set audio output device by name"
        ),
        CommandPattern(
            name="audio_list_devices",
            patterns=[r"list (?:audio )?(?:devices|inputs|outputs)"],
            action="audio_list",
            category="audio",
            description="List available audio input/output devices"
        ),

        # Application Commands
        CommandPattern(
            name="app_launch",
            patterns=[r"open (?:app )?(?P<app>.+)"],
            action="app_launch",
            category="app",
            description="Launch application by name"
        ),
        CommandPattern(
            name="app_close",
            patterns=[r"close (?:app )?(?P<app>.+)"],
            action="app_close",
            category="app",
            description="Close application by name"
        ),

        # Browser Commands
        CommandPattern(
            name="browser_private",
            patterns=[r"open (?:a )?(?:private )?(?:tab|window|browser)"],
            action="browser_private",
            category="browser",
            description="Open browser in private/incognito mode"
        ),
        CommandPattern(
            name="browser_search_youtube",
            patterns=[r"search (?:on )?(?:yt|youtube)(?: for (?P<query>.+))?", r"(?:youtube|yt) (?:search )?(?:for (?P<query>.+))?"],
            action="browser_search_youtube",
            category="browser",
            description="Search YouTube for query"
        ),
        CommandPattern(
            name="browser_search_google",
            patterns=[r"search (?:google )?(?:for )?(?P<query>.+)", r"google (?:for (?P<query>.+))"],
            action="browser_search_google",
            category="browser",
            description="Search Google for query"
        ),
        CommandPattern(
            name="browser_search_gemini",
            patterns=[r"search (?:on )?gemini (?:for )?(?P<query>.+)", r"gemini (?:search )?(?:for (?P<query>.+))?"],
            action="browser_search_gemini",
            category="browser",
            description="Search Gemini for query"
        ),
        CommandPattern(
            name="browser_search_chatgpt",
            patterns=[r"search (?:on )?chatgpt (?:for )?(?P<query>.+)", r"chatgpt (?:search )?(?:for (?P<query>.+))?"],
            action="browser_search_chatgpt",
            category="browser",
            description="Search ChatGPT for query"
        ),
        CommandPattern(
            name="browser_open_url",
            patterns=[r"open (?:website|url) (?P<url>.+)", r"go to (?P<url>.+)"],
            action="browser_open",
            category="browser",
            description="Open specific URL"
        ),

        # Terminal Commands
        CommandPattern(
            name="terminal_edit",
            patterns=[r"edit (?:file )?(?P<file>.+)", r"nano (?:file )?(?P<file>.+)?", r"open (?:file )?(?P<file>.+) (?:to edit|in nano)"],
            action="terminal_edit",
            category="terminal",
            description="Open terminal with nano to edit file"
        ),
        CommandPattern(
            name="terminal_command",
            patterns=[r"sudo (?P<command>.+)", r"run (?:command )?(?P<command>.+)", r"execute (?:command )?(?P<command>.+)"],
            action="terminal_run",
            category="terminal",
            description="Open terminal and run command"
        ),
        CommandPattern(
            name="terminal_open",
            patterns=[r"open terminal", r"launch terminal", r"new terminal"],
            action="terminal_open",
            category="terminal",
            description="Open a new terminal window"
        ),
    ]

    def __init__(self, config_path: Optional[str] = None):
        self.commands: List[CommandPattern] = []
        self.custom_commands: List[CommandPattern] = []
        self._load_commands()

    def _load_commands(self):
        """Load built-in and custom commands."""
        self.commands = self.BUILTIN_COMMANDS.copy()

        # Try to load custom commands from config file
        config_path = os.path.expanduser("~/.config/stt-typer/commands.yaml")
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    custom_config = yaml.safe_load(f)
                    if custom_config and 'commands' in custom_config:
                        for cmd_def in custom_config['commands']:
                            self._add_custom_command(cmd_def)
            except Exception as e:
                print(f"Warning: Could not load custom commands: {e}")

    def _add_custom_command(self, cmd_def: Dict):
        """Add a custom command from config."""
        patterns = cmd_def.get('patterns', [])
        if isinstance(patterns, str):
            patterns = [patterns]
        self.custom_commands.append(CommandPattern(
            name=cmd_def.get('name', 'custom'),
            patterns=patterns,
            action=cmd_def.get('action', 'custom'),
            category=cmd_def.get('category', 'custom'),
            description=cmd_def.get('description', '')
        ))

    def parse(self, transcript: str) -> Optional[CommandPattern]:
        """Parse transcript and return matching command."""
        for cmd in self.commands + self.custom_commands:
            match = cmd.match(transcript)
            if match:
                return cmd, match
        return None, None

    def get_commands_by_category(self, category: str) -> List[CommandPattern]:
        """Get all commands in a category."""
        return [c for c in self.commands if c.category == category]

    def list_all_commands(self) -> List[CommandPattern]:
        """Get all available commands."""
        return self.commands + self.custom_commands
