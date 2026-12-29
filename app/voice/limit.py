"""How many recordings a tailor may send in a day. Real voice costs money. Kept in memory only."""

import threading
import uuid
from datetime import date

from app.helpers.errors import AppError


class VoiceLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._used: dict[tuple[uuid.UUID, date], int] = {}

    def use(self, tailor_id: uuid.UUID, today: date, limit: int) -> None:
        with self._lock:
            # Forget old days. Two days are kept, because "today" differs between time zones.
            self._used = {key: n for key, n in self._used.items() if abs((today - key[1]).days) <= 1}
            used = self._used.get((tailor_id, today), 0)
            if used >= limit:
                raise AppError(429, "voice_limit", "No more recordings today. Please type.")
            self._used[tailor_id, today] = used + 1
