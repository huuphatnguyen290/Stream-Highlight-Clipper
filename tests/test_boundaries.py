import pytest

from peakclip.boundaries import SegmentsUnavailable, select_clip
from peakclip.hls import Segment

SEGMENTS = [Segment(i, i * 2, 2, str(i), 0) for i in range(4)]


def test_boundaries_select_overlap_and_calculate_seek():
    selection = select_clip(SEGMENTS, 1.2, 7.5)
    assert selection.segments == tuple(SEGMENTS)
    assert selection.offset == 1.2
    assert selection.duration == 6.3
    assert not selection.aligned
    assert select_clip(SEGMENTS, 2, 6).aligned


@pytest.mark.parametrize("segments", [SEGMENTS[:-1], [SEGMENTS[0], *SEGMENTS[2:]],
                                     [*SEGMENTS[:3], Segment(3, 6, 2, "3", 1)]])
def test_incomplete_or_discontinuous_interval_is_rejected(segments):
    with pytest.raises(SegmentsUnavailable):
        select_clip(segments, 1, 8)
