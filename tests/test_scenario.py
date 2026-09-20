from peakclip.scenario import Burst, events_for_second, volume


def test_scenario_is_repeatable_and_stream_scoped():
    first = events_for_second("one", 10, 12)
    assert first == events_for_second("one", 10, 12)
    assert set(first).isdisjoint(events_for_second("two", 10, 12))
    assert len({event.event_id for event in first}) == 12
    assert all(10 <= event.at < 11 for event in first)


def test_ramp_and_overlapping_bursts():
    bursts = (Burst(10, 4, 5, True), Burst(11, 1, 7))
    assert [volume(n, 10, bursts) for n in range(9, 15)] == [10, 20, 70, 40, 50, 10]
