"""A port for each projector window (Settings › Projector). The first window is at Áron's own port, 5000; each
other one has a port to itself, 5001 and on, so another computer needs no more than this one's address and
that number. The same app answers at all of them (app/server.py), and tells the window by the port.

A listener is opened when its window is put in the table, and closed when it is taken out. A port that another
program has is tried again until it is free: that program may be closed, or be the Áron that ran before. want()
is any thread's, and returns at once: the opening and closing is a thread's own.
"""
import queue
import socket
import sys
import threading

AGAIN_S = 3.0                      # a port that is taken is tried again this often


def free(port):
    """No program listens on this port. As launcher.py port_free: on Linux a port its last owner has just left
    counts as free; on Windows that option would bind one another program is listening on."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if sys.platform.startswith("linux"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", port))
            return True
    except OSError:
        return False


class Ports:
    def __init__(self, base, listen, say, is_free=free):
        """listen(port) -> its listener, open, with close(). say(port, trouble): why a window's port could not be
        opened, or None once it could, or the window is gone."""
        self._base, self._listen, self._say, self._free = base, listen, say, is_free
        self.open, self._ill = {}, {}                    # port: its listener; port: why it has none
        self._in = queue.Queue()
        threading.Thread(target=self._run, daemon=True, name="projector ports").start()

    def want(self, windows):
        """The windows there are, by their number: 1 for the port after Áron's own."""
        self._in.put({self._base + n for n in windows if n > 0})

    def _run(self):
        want = set()
        while True:
            try:
                want = self._in.get(timeout=AGAIN_S if self._ill else None)
            except queue.Empty:
                pass                                     # the same table, for the ports that were taken
            while not self._in.empty():
                want = self._in.get()                    # only the newest table counts
            self.once(want)

    def once(self, want):
        for port in sorted(set(self.open) - want):
            self.open.pop(port).close()
        for port in sorted(set(self._ill) - want):
            self._well(port)
        for port in sorted(want - set(self.open)):
            try:
                if not self._free(port):
                    raise OSError("another program is using it")
                self.open[port] = self._listen(port)
                self._well(port)
            except (OSError, SystemExit) as exc:         # werkzeug leaves the program where it cannot bind
                why = isinstance(exc, OSError) and str(exc) or "it could not be opened"
                if self._ill.get(port) != why:           # said once, however often it is tried
                    self._ill[port] = why
                    self._say(port, why)

    def _well(self, port):
        if self._ill.pop(port, None):
            self._say(port, None)


class Listener:
    """The app at one more port."""

    def __init__(self, make_server, host, port, app):
        self._server = make_server(host, port, app, threaded=True)
        threading.Thread(target=self._server.serve_forever, daemon=True, name=f"port {port}").start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()
