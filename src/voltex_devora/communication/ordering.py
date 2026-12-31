"""Per-attempt state: one message at a time, in sequence order."""

import asyncio
from dataclasses import dataclass, field

from voltex_devora.core.models.message import TaskError, TaskProgress, TaskResult

SequencedMessage = TaskProgress | TaskResult | TaskError


@dataclass
class Attempt:
    """Held in memory only (CL-DEC-001)."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    expected: int = 1
    held: dict[int, SequencedMessage] = field(default_factory=dict)
    gap_timer: asyncio.Task[None] | None = None
