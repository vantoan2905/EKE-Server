"""Record traces around service calls without letting tracing break a request."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import uuid4

from langchain_core.callbacks import get_usage_metadata_callback

from eke_ops.modules.identity.policy import AuthorizationDenied, Principal

from .span import Span
from .trace_record import TraceRecord

logger = logging.getLogger(__name__)
MAX_QUESTION_CHARS = 2000


class Tracer:
    def __init__(
        self,
        save: Callable[[TraceRecord], None],
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.save = save
        self.clock = clock

    @contextmanager
    def __call__(self, principal: Principal, kind: str, question: str) -> Iterator[Span]:
        """Measure latency and model tokens, then store the outcome, including failures."""
        span = Span()
        started = self.clock()
        status, error = "ok", None
        try:
            with get_usage_metadata_callback() as usage:
                yield span
        except AuthorizationDenied as exc:
            status, error = "denied", exc.reason
            raise
        except Exception as exc:
            status, error = "error", type(exc).__name__
            raise
        finally:
            counts = usage.usage_metadata.values() if "usage" in locals() else ()
            try:
                self.save(
                    TraceRecord(
                        id=f"trace-{uuid4().hex[:16]}",
                        organization_id=principal.organization_id,
                        user_id=principal.user_id,
                        kind=kind,
                        status=status,
                        latency_ms=max(round((self.clock() - started) * 1000), 0),
                        question=question[:MAX_QUESTION_CHARS],
                        retriever=span.retriever,
                        answer_mode=span.answer_mode,
                        terminated=span.terminated,
                        error=error,
                        input_tokens=sum(item.get("input_tokens", 0) for item in counts),
                        output_tokens=sum(item.get("output_tokens", 0) for item in counts),
                        chunk_ids=tuple(dict.fromkeys(span.chunk_ids)),
                        cited_chunk_ids=tuple(dict.fromkeys(span.cited_chunk_ids)),
                        steps=tuple(span.steps),
                    )
                )
            except Exception as exc:
                logger.warning("Trace was not recorded (%s)", type(exc).__name__)


@contextmanager
def no_trace(principal: Principal, kind: str, question: str) -> Iterator[Span]:
    yield Span()
