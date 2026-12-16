#!/usr/bin/python3
"""Entry point kept for the systemd unit name; logic lives in qlog_intel.py."""
import sys

import qlog_intel

sys.exit(qlog_intel.main())
