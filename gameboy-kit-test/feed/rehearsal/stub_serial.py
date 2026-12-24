"""In place of scripts/de25_serial_recovery.py: the pretend kit's serial console."""
import os, pathlib, tty


def open_j8g(writable=False):
    fd = os.open(pathlib.Path("/tmp/fk/tty").read_text(), os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK); tty.setraw(fd)
    return fd, {}


def sysrq_reboot(fd):
    os.write(fd, b"b")
