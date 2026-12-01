"""Mock of D365 availability: Demo controls can make the next save fail once (QE 5)."""
from __future__ import annotations


class D365Unavailable(Exception):
    pass


class D365Faults:
    def __init__(self) -> None:
        self._armed = False

    def arm(self, on: bool) -> None:
        self._armed = bool(on)

    @property
    def armed(self) -> bool:
        return self._armed

    def check(self) -> None:
        """Call inside DealStore.atomic() after the writes, so the simulated failure rolls them back."""
        if self._armed:
            self._armed = False
            raise D365Unavailable("D365 did not accept the save (simulated from Demo controls).")
