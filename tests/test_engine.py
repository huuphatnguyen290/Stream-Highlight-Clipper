from peakclip.engine import Engine
from peakclip.scenario import events_for_second
from peakclip.settings import DetectionConfig


def test_watermark_warmup_and_out_of_order_duplicates():
    engine = Engine("one", 100, DetectionConfig(window_seconds=2, baseline_seconds=4,
                                                 minimum_messages=4, allowed_lateness_seconds=2))
    for second in range(100, 104):
        engine.ingest(events_for_second("one", second, 2), second + 1)
    spike = events_for_second("one", 104, 6)
    assert engine.ingest(reversed(spike + spike), 105)["duplicate"] == 6
    engine.ingest(events_for_second("one", 105, 6), 106)
    assert engine.advance(107) == []
    result = engine.advance(108)
    assert len(result) == 1 and result[0][1] is not None and result[0][0].ratio == 3
    assert engine.ingest(spike, 109)["late"] == 6
