"""Per-attempt state: one message at a time, in sequence order."""

import asyncio
from dataclasses import dataclass, field

from voltex_devora.core.models.message import TaskError, TaskProgress, TaskResult

SequencedMessage = TaskProgress | TaskResult | TaskError


@dataclass
class Attempt:
    """Runtime synchronization state; sequence cursor and held messages are stored durably."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    expected: int = 1
    held: dict[int, SequencedMessage] = field(default_factory=dict)
    gap_timer: asyncio.Task[None] | None = None
