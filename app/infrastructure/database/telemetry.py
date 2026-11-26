from time import perf_counter

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.observability import Metrics


def instrument_database(engine: AsyncEngine, metrics: Metrics) -> None:
    target = engine.sync_engine
    timer_attribute = "url_shortner_started"

    @event.listens_for(target, "before_cursor_execute")
    def start(*args: object) -> None:
        setattr(args[4], timer_attribute, perf_counter())

    def observe(context: object, outcome: str) -> None:
        started = getattr(context, timer_attribute, None)
        if isinstance(started, float):
            metrics.database_duration.labels(outcome).observe(perf_counter() - started)
            delattr(context, timer_attribute)

    @event.listens_for(target, "after_cursor_execute")
    def finish(*args: object) -> None:
        observe(args[4], "success")

    @event.listens_for(target, "handle_error")
    def fail(context: object) -> None:
        observe(getattr(context, "execution_context", None), "error")
