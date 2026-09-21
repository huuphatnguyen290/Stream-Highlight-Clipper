import io

import pytest

from peakclip.source import approved_url, bounded, local_fetch


@pytest.mark.parametrize("url", ["http://video.test/one", "https://video.test:444/one",
                                 "https://video.test@private.test/one", "https://video.test/one#fragment"])
def test_url_authority_is_restricted(url):
    with pytest.raises(ValueError):
        approved_url(url, frozenset({"video.test"}))


def test_local_source_cannot_escape_root(tmp_path):
    root = tmp_path / "allowed"
    root.mkdir()
    outside = tmp_path / "outside.ts"
    outside.write_bytes(b"x")
    with pytest.raises(ValueError, match="escapes"):
        local_fetch(root)(outside.as_uri(), 10)
    with pytest.raises(ValueError, match="limit"):
        bounded(io.BytesIO(b"123").read, 2)
