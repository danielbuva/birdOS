#!/usr/bin/env python3
"""Check exact socket facilities used by the host tests, not their assertions."""

import argparse
import errno
import os
import socket
import sys

NO_SOCKET = {errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT,
             errno.ESOCKTNOSUPPORT}


def probe(kind, path):
    phase = "create"
    bound = False
    try:
        if kind == "uevent":
            # Python does not expose NETLINK_KOBJECT_UEVENT on all versions.
            with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as sock:
                phase = "bind group 1"
                sock.bind((0, 1))
        elif kind in ("unix-stream", "unix-seqpacket"):
            socktype = socket.SOCK_STREAM if kind == "unix-stream" else socket.SOCK_SEQPACKET
            with socket.socket(socket.AF_UNIX, socktype) as sock:
                phase = "bind"
                sock.bind(path)
                bound = True
                phase = "listen"
                sock.listen(1)
                if kind == "unix-seqpacket":
                    phase = "create"
                    with socket.socket(socket.AF_UNIX, socktype) as client:
                        phase = "connect"
                        client.connect(path)
        else:
            address = f"\0bird-host-probe-{os.getpid()}"
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as receiver, \
                    socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
                phase = "bind abstract address"
                receiver.bind(address)
                phase = "send"
                sender.sendto(b"probe", address)
    except OSError as exc:
        # In particular, stale addresses, overlong paths, and ordinary
        # filesystem access errors must fail rather than excuse a fixture.
        if exc.errno == errno.EPERM or (phase == "create" and exc.errno in NO_SOCKET):
            print(f"SKIP: host cannot {phase} {kind} socket: {exc.strerror}")
            return 77
        raise
    finally:
        if bound:
            os.unlink(path)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("unix-stream", "unix-seqpacket", "unix-datagram", "uevent"))
    parser.add_argument("path", nargs="?")
    args = parser.parse_args()
    if (args.kind in ("unix-stream", "unix-seqpacket")) != (args.path is not None):
        parser.error("unix-stream and unix-seqpacket require a fresh pathname")
    sys.exit(probe(args.kind, args.path))
