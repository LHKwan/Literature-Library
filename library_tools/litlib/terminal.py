"""The progress bar in the terminal, for the first scan, when there is no page yet to show one."""
from __future__ import annotations

import contextlib
import shutil
import sys
import threading

WIDTH = 24     # letters of the bar itself
BEAT = 0.5     # seconds between two moves of the sign that shows that the app is at work


class Bar:
    """One line below the messages: ``| [########----------------] 12 of 40, identifying new PDFs``.

    It is drawn only between :meth:`shown`'s start and end, and only in a real terminal (not when
    the output goes to a file). The sign in front turns while a slow service is waited for.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._on = False
        self._state = (0, 0, "")
        self._turn = 0
        self._length = 0   # of what stands on the line now

    def at(self, done, total, what):
        """Note how far a step is, and draw it.

        Parameters
        ----------
        done, total : int
            Items done (counting the current one) and in all; 0 of 0 when the step is over.
        what : str
            The step, e.g. "identifying new PDFs".
        """
        with self._lock:
            self._state = (done, total, what)
            self._draw()

    def _line(self):
        done, total, what = self._state
        sign = "|/-\\"[self._turn % 4]
        if not total:
            return f"{sign} working ..."
        full = WIDTH * (done - 1) // total   # the current one is not done yet
        return f"{sign} [{'#' * full}{'-' * (WIDTH - full)}] {done} of {total}, {what}"

    def _write(self, text):
        # Spaces over what stood there: not every terminal of Windows knows the code to clear a line.
        sys.stdout.write("\r" + text.ljust(self._length) + ("" if text else "\r"))
        sys.stdout.flush()
        self._length = len(text)

    def _draw(self):
        if self._on:
            self._write(self._line()[:max(10, shutil.get_terminal_size().columns - 1)])

    @contextlib.contextmanager
    def hidden(self):
        """Clear the line for a message or a question, and draw it again afterwards."""
        with self._lock:
            if self._on and self._length:
                self._write("")
            try:
                yield
            finally:
                self._draw()

    @contextlib.contextmanager
    def shown(self):
        """Show the bar while the block runs."""
        if not (sys.stdout and sys.stdout.isatty()):
            yield
            return
        stop = threading.Event()

        def turn():
            while not stop.wait(BEAT):
                with self._lock:
                    self._turn += 1
                    self._draw()
        with self._lock:
            self._on, self._state = True, (0, 0, "")
            self._draw()
        threading.Thread(target=turn, daemon=True).start()
        try:
            yield
        finally:
            stop.set()
            with self._lock:
                self._write("")
                self._on = False


bar = Bar()
