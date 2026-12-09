"""One panel slide on a double-density screen stays within a frame budget."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

MEDIAN_BUDGET_MS = 12.0
MAX_BUDGET_MS = 20.0
PROBE = Path(__file__).with_name("slide_cost_probe.py")


@pytest.mark.slow
def test_a_retina_slide_frame_fits_the_budget() -> None:
    result = subprocess.run(
        [sys.executable, str(PROBE)], capture_output=True, text=True, check=True
    )
    numbers = json.loads(result.stdout.strip().splitlines()[-1])
    print(numbers)
    assert numbers["median"] <= MEDIAN_BUDGET_MS, numbers
    assert numbers["max"] <= MAX_BUDGET_MS, numbers
