class RunFailed(Exception):
    """A run stopped before or while scoring; `error` is stored as the run's error code."""

    def __init__(self, error: str, metrics: dict | None = None) -> None:
        super().__init__(error)
        self.error = error
        self.metrics = metrics or {}
