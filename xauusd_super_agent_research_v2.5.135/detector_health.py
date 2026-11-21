"""Opt-in strict handling of known nested pattern-detector exceptions."""
from contextlib import contextmanager
from contextvars import ContextVar
from operational_log import warn_rate_limited

class DetectorFailure(RuntimeError):
    def __init__(self, component):
        self.component = component
        super().__init__(f"{component} detector failed")

_strict = ContextVar("strict_detector_failures", default=False)

@contextmanager
def strict_detector_failures():
    token = _strict.set(True)
    try:
        yield
    finally:
        _strict.reset(token)

def nested_failure(component, error):
    if _strict.get():
        raise DetectorFailure(component) from error
    warn_rate_limited("nested_detector:" + component, f"{component} detector failed: {type(error).__name__}")
