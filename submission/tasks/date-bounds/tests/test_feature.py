import pytest
from datetime import datetime, timezone
from click.types import DateTime
from click import BadParameter

def test_range_validation_success():
    dt_type = DateTime(min=datetime(2023, 1, 1), max=datetime(2023, 12, 31))
    assert dt_type.convert('2023-06-01', None, None) == datetime(2023, 6, 1)

def test_range_validation_out_of_bounds():
    dt_type = DateTime(min=datetime(2023, 1, 1), max=datetime(2023, 1, 2))
    with pytest.raises(BadParameter, match="'2023-01-03' is not in the range 2023-01-01 00:00:00 to 2023-01-02 00:00:00."):
        dt_type.convert('2023-01-03', None, None)

def test_timezone_mismatch():
    dt_type = DateTime(min=datetime(2023, 1, 1, tzinfo=timezone.utc))
    with pytest.raises(BadParameter, match="Timezone awareness mismatch between range bounds and parsed value."):
        dt_type.convert('2023-01-01', None, None)

def test_unbounded_range():
    dt_type = DateTime(min=datetime(2023, 1, 1))
    assert dt_type.convert('2024-01-01', None, None) == datetime(2024, 1, 1)
