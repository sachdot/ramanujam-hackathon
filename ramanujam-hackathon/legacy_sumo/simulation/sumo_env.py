"""Central helper for locating Eclipse SUMO tools and binaries on Windows.

Import this module in every script that runs SUMO or netconvert so scripts
still work even if the current terminal has a stale PATH or SUMO_HOME.
"""

from pathlib import Path
import os
import sys

DEFAULT_SUMO_HOME = Path(r"C:\Program Files\SUMO")


def get_sumo_home() -> Path:
    """Return the SUMO installation folder, falling back to C:\\Program Files\\SUMO."""
    env_value = os.environ.get("SUMO_HOME", "").strip()
    sumo_home = Path(env_value) if env_value else DEFAULT_SUMO_HOME

    if not sumo_home.exists():
        raise FileNotFoundError(
            f"SUMO installation not found at '{sumo_home}'. "
            "Set the SUMO_HOME environment variable to your SUMO folder."
        )
    return sumo_home


def configure_sumo_env() -> Path:
    """Ensure SUMO_HOME is set and SUMO_HOME/tools is on sys.path."""
    sumo_home = get_sumo_home()
    os.environ["SUMO_HOME"] = str(sumo_home)

    tools_dir = str(sumo_home / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)

    return sumo_home


SUMO_HOME = configure_sumo_env()
BIN_DIR = SUMO_HOME / "bin"

SUMO_BINARY = str(BIN_DIR / "sumo.exe")
SUMO_GUI_BINARY = str(BIN_DIR / "sumo-gui.exe")
NETCONVERT_BINARY = str(BIN_DIR / "netconvert.exe")


def verify_binaries() -> None:
    """Verify that the required SUMO executables exist."""
    for label, path in [
        ("sumo", SUMO_BINARY),
        ("sumo-gui", SUMO_GUI_BINARY),
        ("netconvert", NETCONVERT_BINARY),
    ]:
        if not Path(path).is_file():
            raise FileNotFoundError(f"Expected {label} executable at '{path}', but it was not found.")
