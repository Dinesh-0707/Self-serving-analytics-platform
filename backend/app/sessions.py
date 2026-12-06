"""Temporary per-session workspaces.

Every upload gets its own random ID and its own temp folder, so one owner's data
can never mix with another's. Nothing is kept: a workspace is deleted when it
expires or when the owner deletes it.
"""
import shutil
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

SESSION_TTL_SECONDS = 30 * 60  # 30 minutes
MAX_SESSIONS = 50              # protects the free-tier server's memory and disk


@dataclass
class Session:
    id: str
    folder: Path
    payload: dict
    expires_at: float
    questions: int = 0  # how many assistant questions this workspace has used


class SessionStore:
    def __init__(self, ttl: int = SESSION_TTL_SECONDS, max_sessions: int = MAX_SESSIONS):
        self.ttl = ttl
        self.max_sessions = max_sessions
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create_folder(self) -> tuple[str, Path]:
        """Make a new empty workspace. The ID is random, so it cannot be guessed."""
        session_id = uuid.uuid4().hex
        folder = Path(tempfile.mkdtemp(prefix=f"ws_{session_id[:8]}_"))
        return session_id, folder

    def save(self, session_id: str, folder: Path, payload: dict) -> Session:
        with self._lock:
            session = Session(session_id, folder, payload, time.time() + self.ttl)
            self._sessions[session_id] = session
            return session

    def has_room(self) -> bool:
        self.purge_expired()
        with self._lock:
            return len(self._sessions) < self.max_sessions

    def get(self, session_id: str) -> Session | None:
        self.purge_expired()
        with self._lock:
            return self._sessions.get(session_id)

    def delete(self, session_id: str) -> bool:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        shutil.rmtree(session.folder, ignore_errors=True)
        return True

    def purge_expired(self) -> int:
        now = time.time()
        with self._lock:
            expired = [s for s in self._sessions.values() if s.expires_at <= now]
            for s in expired:
                del self._sessions[s.id]
        for s in expired:
            shutil.rmtree(s.folder, ignore_errors=True)
        return len(expired)

    def clear(self) -> None:
        for session_id in list(self._sessions):
            self.delete(session_id)
