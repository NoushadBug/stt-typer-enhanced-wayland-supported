"""Terminal control actions."""
import subprocess
import logging
import os
import time

logger = logging.getLogger(__name__)

# Terminal emulator configuration
TERMINALS = [
    'gnome-terminal',
    'kgx',
    'konsole',
    'alacritty',
    'kitty',
    'xfce4-terminal',
    'mate-terminal',
    'lxterminal',
    'urxvt',
    'rxvt',
    'xterm'
]

DEFAULT_EDITOR = 'nano'


def _detect_terminal() -> str:
    """Detect available terminal emulator."""
    for term in TERMINALS:
        if subprocess.run(['which', term], capture_output=True).returncode == 0:
            logger.info(f"Using terminal: {term}")
            return term
    logger.warning("No terminal found")
    return None


def _open_terminal_with_command(command: str = None) -> bool:
    """Open terminal with optional pre-typed command."""
    terminal = _detect_terminal()
    if not terminal:
        logger.error("No terminal emulator found")
        return False

    try:
        if command:
            # For commands that need typing, we'll use a different approach
            # Create a temporary script or use terminal's -e flag
            subprocess.Popen([
                terminal,
                '--',
                f'bash -c "{command}; exec bash"'
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
            )
            logger.info(f"Opened terminal with command: {command}")
        else:
            subprocess.Popen([terminal],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL
                          )
            logger.info("Opened new terminal")
        return True
    except Exception as e:
        logger.error(f"Error opening terminal: {e}")
        return False


def terminal_open(params: dict) -> bool:
    """Open a new terminal window."""
    return _open_terminal_with_command(None)


def terminal_edit(params: dict) -> bool:
    """Open terminal with nano editor."""
    file_path = params.get('file', '').strip()

    if not file_path:
        # Just open nano without file
        command = 'nano'
    else:
        # Expand home directory if needed
        if file_path.startswith('~/'):
            file_path = os.path.expanduser(file_path)
        command = f'nano {file_path}'

    return _open_terminal_with_command(command)


def terminal_run(params: dict) -> bool:
    """Open terminal and run command."""
    command = params.get('command', '').strip()

    if not command:
        logger.error("No command specified")
        return False

    return _open_terminal_with_command(command)
