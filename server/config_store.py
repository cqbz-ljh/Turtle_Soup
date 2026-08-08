"""Thread-safe JSON configuration persistence."""

import json
import threading
from typing import Any, Dict


class ConfigStore:
    def __init__(self, path: str = 'config.json') -> None:
        self.path = path
        self._lock = threading.RLock()

    def load(self) -> Dict[str, Any]:
        with self._lock:
            return self._read_unlocked()

    def save_story_counter(self, counter: int) -> None:
        self._update('story_counter', int(counter))

    def save_options(self, options: Dict[str, Any]) -> None:
        self._update('options', options)

    def save_announcements(self, content: str) -> None:
        self._update('announcements', str(content))

    def save_plaza_password(self, password_hash: str) -> None:
        self._update('plaza_password_hash', str(password_hash))

    def _update(self, key: str, value: Any) -> None:
        with self._lock:
            config = self._read_unlocked()
            config[key] = value
            with open(self.path, 'w', encoding='utf-8', newline='\n') as file:
                json.dump(config, file, ensure_ascii=False, indent=2)
                file.write('\n')

    def _read_unlocked(self) -> Dict[str, Any]:
        try:
            with open(self.path, 'r', encoding='utf-8-sig') as file:
                return json.load(file)
        except FileNotFoundError:
            return {}
