from __future__ import annotations


class AdapterUnavailableError(RuntimeError):
    def __init__(self, adapter: str, reason: str) -> None:
        super().__init__(f"{adapter}:{reason}")
        self.adapter = adapter
        self.reason = reason
