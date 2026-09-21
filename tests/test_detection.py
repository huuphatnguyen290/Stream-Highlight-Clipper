from peakclip.detection import DetectorState
from peakclip.settings import DetectionConfig
from peakclip.windows import Window


def window(end: int, rate: float, baseline: float = 2) -> Window:
    return Window(end, round(rate * 10), rate, baseline, 15, end - 2)


def test_exact_threshold_and_sustained_spike():
    state = DetectorState()
    settings = DetectionConfig()
    assert state.evaluate("one", window(180, 5.99), settings) is None
    first = state.evaluate("one", window(181, 6), settings)
    assert first and first.ratio == 3 and first.duration == 30
    assert state.evaluate("one", window(182, 10), settings) is None
    assert state.evaluate("one", window(500, 50), settings) is None


def test_zero_baseline_and_cooldown():
    state = DetectorState()
    settings = DetectionConfig()
    assert state.evaluate("one", window(160, 50, 0), settings) is None
    assert state.evaluate("one", window(180, 6), settings)
    assert state.evaluate("one", window(186, 2), settings) is None
    assert state.evaluate("one", window(190, 7), settings) is None
    assert state.evaluate("one", window(230, 2), settings) is None
    assert state.evaluate("one", window(231, 7), settings)
