#!/usr/bin/env python3
"""State persistence for the A2 live bot.

state.json holds everything needed to resume exactly where the bot stopped:
cash, position, the forming 4H bar, indicator state (EMA/ATR value + count),
ready flag, and the last processed minute. Fills, trades and events are
appended to JSONL files so state.json stays small.

Writes are atomic: write to a temp file in the same directory, then
os.replace(). A crash mid-write can never leave a half-written state file.
"""

import json
import os


class StateStore:
    def __init__(self, directory):
        self.directory = directory
        self.state_path = os.path.join(directory, 'state.json')
        self.fills_path = os.path.join(directory, 'fills.jsonl')
        self.trades_path = os.path.join(directory, 'trades.jsonl')
        self.events_path = os.path.join(directory, 'events.jsonl')
        os.makedirs(directory, exist_ok=True)

    def exists(self):
        return os.path.exists(self.state_path)

    def save(self, state):
        tmp = self.state_path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            f.write(json.dumps(state, ensure_ascii=False, indent=2))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.state_path)
        _fsync_dir(self.state_path)

    def load(self):
        with open(self.state_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    def append_fills(self, fills):
        if not fills:
            return
        with open(self.fills_path, 'a', encoding='utf-8') as f:
            for row in fills:
                f.write(json.dumps(_jsonable(row), ensure_ascii=False) + '\n')

    def append_trades(self, trades):
        if not trades:
            return
        with open(self.trades_path, 'a', encoding='utf-8') as f:
            for row in trades:
                f.write(json.dumps(_jsonable(row), ensure_ascii=False) + '\n')

    def append_events(self, events):
        if not events:
            return
        with open(self.events_path, 'a', encoding='utf-8') as f:
            for row in events:
                f.write(json.dumps(_jsonable(row), ensure_ascii=False) + '\n')


def _jsonable(row):
    out = {}
    for k, v in row.items():
        if hasattr(v, 'isoformat'):
            out[k] = v.isoformat()
        elif isinstance(v, set):
            out[k] = sorted(v)
        else:
            out[k] = v
    return out


def _fsync_dir(path):
    """Best-effort parent directory fsync for atomic os.replace durability."""
    dir_path = os.path.dirname(os.path.abspath(path)) or '.'
    if not hasattr(os, 'open'):
        return
    try:
        dir_fd = os.open(dir_path, getattr(os, 'O_RDONLY', 0))
    except OSError:
        if os.name != 'posix':
            return
        raise
    try:
        os.fsync(dir_fd)
    except OSError:
        if os.name != 'posix':
            return
        raise
    finally:
        os.close(dir_fd)
