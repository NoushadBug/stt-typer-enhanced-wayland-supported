"""Application launcher actions."""
import subprocess
import logging
import os
import glob

logger = logging.getLogger(__name__)


class AppLauncher:
    """Launches desktop applications."""

    def __init__(self):
        self.desktop_apps = {}
        self._scan_applications()

    def _scan_applications(self):
        """Scan for available desktop applications."""
        # Common desktop file locations
        desktop_paths = [
            '/usr/share/applications',
            '/usr/local/share/applications',
            os.path.expanduser('~/.local/share/applications'),
            '/var/lib/flatpak/exports/share/applications',
            os.path.expanduser('~/.local/share/flatpak/exports/share/applications')
        ]

        for path in desktop_paths:
            if os.path.exists(path):
                for desktop_file in glob.glob(os.path.join(path, '*.desktop')):
                    self._parse_desktop_file(desktop_file)

        logger.info(f"Found {len(self.desktop_apps)} applications")

    def _parse_desktop_file(self, desktop_file: str):
        """Parse a .desktop file for app info."""
        try:
            with open(desktop_file, 'r', errors='ignore') as f:
                app_name = None
                app_exec = None
                app_id = os.path.basename(desktop_file).replace('.desktop', '')

                for line in f:
                    line = line.strip()
                    if line.startswith('Name='):
                        app_name = line[5:].strip()
                    elif line.startswith('Exec='):
                        app_exec = line[5:].strip()
                        # Remove %f, %u, %U etc. arguments
                        app_exec = app_exec.split()[0]

                if app_name and app_exec:
                    # Store by both name and desktop ID
                    self.desktop_apps[app_name.lower()] = {
                        'exec': app_exec,
                        'id': app_id
                    }
                    self.desktop_apps[app_id.lower()] = {
                        'exec': app_exec,
                        'id': app_id
                    }

        except Exception as e:
            pass  # Skip files that can't be read

    def find_app(self, name: str) -> dict:
        """Find application by name."""
        name_lower = name.lower().strip()

        # Direct match
        if name_lower in self.desktop_apps:
            return self.desktop_apps[name_lower]

        # Partial match
        for app_name, app_info in self.desktop_apps.items():
            if name_lower in app_name or app_name in name_lower:
                return app_info

        return None

    def launch(self, name: str) -> bool:
        """Launch an application by name."""
        app_info = self.find_app(name)

        if not app_info:
            # Try gtk-launch as fallback (uses desktop files)
            result = subprocess.run(
                ['gtk-launch', name],
                capture_output=True,
                timeout=5
            )
            if result.returncode == 0:
                logger.info(f"Launched (gtk-launch): {name}")
                return True
            logger.error(f"Application not found: {name}")
            return False

        try:
            subprocess.Popen(
                [app_info['exec']],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            logger.info(f"Launched: {name}")
            return True
        except Exception as e:
            logger.error(f"Error launching app: {e}")
            return False

    def list_apps(self) -> str:
        """Return formatted list of available apps."""
        output = "Available applications:\n"
        for name in sorted(set(self.desktop_apps.keys())):
            if not name.endswith('.desktop'):
                output += f"  • {name.capitalize()}\n"
        return output


# Singleton instance
_launcher_instance = None


def get_launcher() -> AppLauncher:
    """Get or create app launcher instance."""
    global _launcher_instance
    if _launcher_instance is None:
        _launcher_instance = AppLauncher()
    return _launcher_instance


def app_launch(params: dict) -> bool:
    """Launch application by name."""
    launcher = get_launcher()
    app_name = params.get('app', '').strip()

    if not app_name:
        logger.error("No application specified")
        return False

    return launcher.launch(app_name)


def app_close(params: dict) -> bool:
    """Close application by name."""
    app_name = params.get('app', '').strip()

    if not app_name:
        logger.error("No application specified")
        return False

    try:
        # Use wmctrl or similar to close windows
        result = subprocess.run(
            ['wmctrl', '-c', f"-{app_name}"],
            capture_output=True,
            timeout=5
        )

        if result.returncode == 0:
            logger.info(f"Closed: {app_name}")
            return True
        else:
            # Try pkill as fallback
            subprocess.run(['pkill', '-f', app_name], check=False)
            logger.info(f"Closed (pkill): {app_name}")
            return True

    except FileNotFoundError:
        logger.error("Window manager controls not available")
        return False
    except Exception as e:
        logger.error(f"Error closing app: {e}")
        return False
