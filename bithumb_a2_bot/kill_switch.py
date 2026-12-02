#!/usr/bin/env python3
"""Kill switch for the A2 Keltner live bot.

A flag file (config live.kill_switch_file, default state/KILL_SWITCH)
stops NEW ENTRY orders immediately and alerts. Exit orders (signal
or stop) are NOT blocked: closing a position reduces risk, so the
switch only ever stops risk from growing. This choice is deliberate;
see VERIFY.md section 10.

The switch is a plain file so an operator can trip it with `touch`
even if the bot process is wedged; the bot checks it before every
entry order.
"""

import os


class KillSwitch:
    """Flag-file kill switch. Entries blocked while the file exists."""

    def __init__(self, path):
        self.path = path

    def active(self):
        return os.path.exists(self.path)

    def blocks_entry(self):
        return self.active()

    def blocks_exit(self):
        # Deliberately False: exits reduce risk and are never blocked.
        return False

    def activate(self):
        try:
            with open(self.path, 'a', encoding='utf-8'):
                pass
        except OSError:
            pass
        return self.active()

    def deactivate(self):
        try:
            os.remove(self.path)
        except OSError:
            pass
        return not self.active()
