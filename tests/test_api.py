import pytest

from peakclip.api import API, ApiError, authorized
from peakclip.local_store import LocalStore
from peakclip.models import JobStatus
from peakclip.server import byte_range


def test_api_pages_results_without_repeating_the_cursor_row(tmp_path):
    store = LocalStore(tmp_path / "db")
    for n in range(3):
        store.save_window("one", {"windowEnd": n}, {"clipId": f"clip{n}", "detectedAt":
                          f"2026-12-04T18:30:0{n}.000Z", "spikeRatio": n + 3,
                          "status": JobStatus.DETECTED})
    api = API(store, "/media")
    _, first = api.route("GET", "/highlights", {"limit": "1", "sort": "score"}, None)
    assert first["items"][0]["clipId"] == "clip2"
    _, rest = api.route("GET", "/highlights", {"sort": "score", "cursor": first["nextCursor"]}, None)
    assert [item["clipId"] for item in rest["items"]] == ["clip1", "clip0"]
    with pytest.raises(ValueError, match="match"):
        api.route("GET", "/highlights", {"cursor": first["nextCursor"]}, None)


def test_admin_routes_require_credentials(tmp_path):
    api = API(LocalStore(tmp_path / "db"), "/media")
    assert authorized("Bearer secret", "secret")
    assert not authorized("Bearer secret2", "secret")
    with pytest.raises(ApiError) as error:
        api.route("POST", "/streams", {}, {})
    assert error.value.status == 401


@pytest.mark.parametrize(("header", "expected"), [
    ("bytes=2-7", (2, 7)), ("bytes=2-", (2, 9)), ("bytes=-5", (5, 9)),
    ("bytes=9-50", (9, 9)),
])
def test_valid_ranges(header, expected):
    assert byte_range(header, 10) == expected


def test_unsatisfiable_range():
    with pytest.raises(ValueError):
        byte_range("bytes=10-", 10)
