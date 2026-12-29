"""Local checks do not attach the formal timing observer. No active trace. """
from contextvars import ContextVar
ACTIVE = ContextVar("active_protocol_trace", default=None)
