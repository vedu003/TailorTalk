"""Starts the app on this computer. Run with: python -m app
Add --wifi to open it from a phone on the same wifi too."""

import socket
import sys

import uvicorn

PORT = 8001


def wifi_address() -> str:
    """This computer's address on the local network. Nothing is really sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


if __name__ == "__main__":
    wifi = "--wifi" in sys.argv[1:]
    print(f"\nTailorTalk on this computer: http://localhost:{PORT}")
    if wifi:
        print(f"On a phone on the same wifi: http://{wifi_address()}:{PORT}")
        print("Only on a wifi you trust, and with a made-up password: this link is not encrypted.")
    print()
    # reload=True restarts the app by itself whenever the code changes.
    # access_log=False: Uvicorn's own log would include searched customer names. The app writes
    # its own log line for each request instead, without them.
    uvicorn.run("app.main:create_app", factory=True, host="0.0.0.0" if wifi else "127.0.0.1",
                port=PORT, reload=True, access_log=False)
