import pytest

from peakclip.windows import Bucket, summarize


def test_windows_do_not_overlap_and_count_distinct_chatters():
    buckets = {1: Bucket(2, {"a"}), 2: Bucket(2, {"a"}), 3: Bucket(8, {"a", "b"}),
               4: Bucket(4, {"c"}), 5: Bucket(500, {"ignored"})}
    result = summarize(buckets, 5, 2, 2)
    assert result.baseline_rate == 2
    assert result.current_rate == 6
    assert result.ratio == 3
    assert result.unique_users == 3
    assert result.peak_second == 3
    assert result.rise_second == 3


@pytest.mark.parametrize("missing", [{}, {4: Bucket(30, {"a"})}])
def test_zero_baseline_has_no_ratio(missing):
    assert summarize(missing, 5, 2, 2).ratio == 0
