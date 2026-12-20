"""Glimt from the command line, and the address Claude Code's hooks call.

  python glimt.py send done|ack|error|wait|restore|stop     a signal, from any script
  python glimt.py preview <effect> [seconds]
"""
import os
import sys

ENGINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engine")
sys.path.insert(0, ENGINE)
import daemon  # noqa: E402

daemon.main()
