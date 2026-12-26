"""进程内工具白名单。非法 Worker 在进入函数体之前被拒绝。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar


F = TypeVar("F", bound=Callable[..., Any])


class ToolPermissionError(PermissionError):
    def __init__(self, *, worker: str, tool: str, allowed_workers: tuple[str, ...]) -> None:
        self.worker = worker
        self.tool = tool
        self.allowed_workers = allowed_workers
        allowed = ", ".join(allowed_workers) or "none"
        super().__init__(f"{worker} cannot call {tool}; allowed: {allowed}")


def tool_guard(*, allowed_workers: tuple[str, ...]) -> Callable[[F], F]:
    def decorate(fn: F) -> F:
        def wrapped(*args: Any, worker: str, **kwargs: Any) -> Any:
            if worker not in allowed_workers:
                raise ToolPermissionError(worker=worker, tool=fn.__name__, allowed_workers=allowed_workers)
            return fn(*args, **kwargs)

        wrapped.__name__ = fn.__name__
        wrapped.__doc__ = fn.__doc__
        wrapped.allowed_workers = allowed_workers  # type: ignore[attr-defined]
        return wrapped  # type: ignore[return-value]

    return decorate
