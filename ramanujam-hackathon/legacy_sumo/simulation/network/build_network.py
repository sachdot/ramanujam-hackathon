"""Rebuild simulation/network/intersection.net.xml using netconvert.

Run from the TRAFFIQ root directory:
    python -m simulation.network.build_network
"""

from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from simulation.sumo_env import NETCONVERT_BINARY, verify_binaries

NETWORK_DIR = Path(__file__).resolve().parent
NODES_FILE = NETWORK_DIR / "nodes.nod.xml"
EDGES_FILE = NETWORK_DIR / "edges.edg.xml"
TLL_FILE = NETWORK_DIR / "tll.tll.xml"
OUTPUT_NET_FILE = NETWORK_DIR / "intersection.net.xml"

STATE_CHAR_MEANING = {
    "G": "Protected green (priority right-of-way)",
    "g": "Permissive green (yields to conflicting priority traffic)",
    "y": "Yellow clearance",
    "r": "Red (stop)",
}


def build_network() -> Path:
    """Compile XML road definitions and signal plan into intersection.net.xml."""
    verify_binaries()

    cmd = [
        NETCONVERT_BINARY,
        f"--node-files={NODES_FILE}",
        f"--edge-files={EDGES_FILE}",
        f"--tllogic-files={TLL_FILE}",
        f"--output-file={OUTPUT_NET_FILE}",
        "--no-turnarounds=true",
    ]
    subprocess.run(cmd, check=True)
    return OUTPUT_NET_FILE


def print_signal_summary(net_file: Path) -> None:
    """Print link index mappings and final traffic light phase strings."""
    root = ET.parse(net_file).getroot()

    connections = [c.attrib for c in root.findall("connection") if c.attrib.get("tl") == "C"]
    connections.sort(key=lambda c: int(c["linkIndex"]))

    print("\n=== Traffic Light 'C' Link Index Mapping ===")
    for conn in connections:
        idx = int(conn["linkIndex"])
        print(f"  [{idx:2d}] {conn['from']} -> {conn['to']} (turn='{conn['dir']}')")

    print("\n=== Final Traffic Light Phases ===")
    tl = root.find("tlLogic[@id='C']")
    if tl is None:
        raise RuntimeError("tlLogic 'C' not found in generated network.")

    for i, phase in enumerate(tl.findall("phase"), start=1):
        print(f"  Phase {i}: duration={phase.attrib['duration']:>2}s  state={phase.attrib['state']}")

    print("\n=== Character Legend ===")
    for ch, meaning in STATE_CHAR_MEANING.items():
        print(f"  '{ch}': {meaning}")


if __name__ == "__main__":
    net_path = build_network()
    print(f"Built network: {net_path}")
    print_signal_summary(net_path)
