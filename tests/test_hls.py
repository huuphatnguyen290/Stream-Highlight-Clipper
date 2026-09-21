import pytest

from peakclip.hls import parse_playlist

MEDIA = """#EXTM3U
#EXT-X-MEDIA-SEQUENCE:100
#EXT-X-DISCONTINUITY-SEQUENCE:3
#EXT-X-PROGRAM-DATE-TIME:2026-12-04T18:30:00Z
#EXTINF:2.0,
100.ts
#EXTINF:1.5,
101.ts
#EXT-X-DISCONTINUITY
#EXT-X-PROGRAM-DATE-TIME:2026-12-04T18:30:04Z
#EXTINF:2.0,
102.ts
"""


def test_media_clock_and_discontinuities():
    result = parse_playlist(MEDIA, "https://video.test/hls/live.m3u8")
    first, second, third = result.segments
    assert first.sequence == 100
    assert second.start == first.end
    assert third.start == first.start + 4
    assert third.discontinuity == 4
    assert first.uri == "https://video.test/hls/100.ts"


def test_master_variants_are_sorted():
    master = "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=220\nb.m3u8\n#EXT-X-STREAM-INF:BANDWIDTH=100\na.m3u8"
    result = parse_playlist(master, "https://video.test/master.m3u8")
    assert result.variants[0] == (100, "https://video.test/a.m3u8")


@pytest.mark.parametrize("text", ["junk", "#EXTM3U\n#EXTINF:2.0,\na.ts", "#EXTM3U\n#EXT-X-KEY:METHOD=AES-128"])
def test_reject_corrupt_or_encrypted_playlist(text):
    with pytest.raises(ValueError):
        parse_playlist(text, "https://video.test/master.m3u8")
