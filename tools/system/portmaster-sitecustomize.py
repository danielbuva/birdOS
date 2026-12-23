"""Let PortMaster open while Wi-Fi still connects.

run-content.sh starts both together and writes how Wi-Fi ended to
/run/bird/network-result: 0 is online, anything else is offline. PortMaster asks
once, early, whether it has an address and stays offline when it has none. While
Wi-Fi is undecided that question gets a yes, and the first download waits for
the result. start_portmaster.sh puts this folder on Python's path, so an update
of PortMaster cannot lose it.
"""
import os
import socket
import time

RESULT = os.environ.get("BIRD_NETWORK_RESULT", "/run/bird/network-result")
LIMIT = float(os.environ.get("BIRD_NETWORK_LIMIT", 95))  # Wi-Fi's own limit is 91 s

_lookup = socket.getaddrinfo


def _result():
    try:
        with open(RESULT) as file:
            return file.read().strip()
    except OSError:
        return ""


def _getaddrinfo(*args, **kwargs):
    end = time.monotonic() + LIMIT
    while not _result() and time.monotonic() < end:
        time.sleep(.05)
    # Without a network the lookup fails by itself, at once.
    return _lookup(*args, **kwargs)


class _Socket(socket.socket):
    _undecided = False

    def connect(self, address):
        if self.type == socket.SOCK_DGRAM and self.family == socket.AF_INET and not _result():
            self._undecided = True
            return None
        return super().connect(address)

    def getsockname(self):
        return ("Wi-Fi", 0) if self._undecided else super().getsockname()


socket.getaddrinfo = _getaddrinfo
socket.socket = _Socket
