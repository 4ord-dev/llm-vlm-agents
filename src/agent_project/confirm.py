"""Python-side grants for sensitive tools. The model cannot grant itself."""


class ConfirmationGate:
    """Remember which sensitive actions the owner actually allowed."""

    def __init__(self) -> None:
        self._grants: set[tuple[str, str]] = set()

    def is_granted(self, action: str, virtual_path: str) -> bool:
        return (action, virtual_path) in self._grants

    def grant(self, action: str, virtual_path: str) -> None:
        self._grants.add((action, virtual_path))

    def deny(self, action: str, virtual_path: str) -> None:
        self._grants.discard((action, virtual_path))
