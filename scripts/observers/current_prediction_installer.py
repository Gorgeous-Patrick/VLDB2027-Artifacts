"""Passive prediction capture only in the fresh measured server generation."""
import os
from pathlib import Path


def install():
    if os.environ.get('TTG_PERF_SERVER_GENERATION') != '2':
        return
    import continuation_probe
    import prediction_observer
    prediction_observer.install(Path(os.environ['TTG_PERF_DIR']), continuation_probe)
