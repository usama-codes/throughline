"""The demo's API: the real one, reading saved answers instead of running the engine."""

import os
from pathlib import Path

from throughline.api import create_app
from throughline.snapshot import Snapshot

snapshot = Snapshot(Path(__file__).with_name("snapshot.db"))
# No default: without a secret, anyone could use up the AI allowance by calling the API directly.
app = create_app(snapshot, snapshot, snapshot.examples(), secret=os.environ["THROUGHLINE_SECRET"])
