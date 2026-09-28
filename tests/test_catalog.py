from peakclip.cloud.buckets import bucket_key
from peakclip.cloud.catalog import clip_row


def test_bucket_partition_and_clip_index_keys():
    assert bucket_key("arena", 120, 2) == {"pk": "B#arena#2#02", "sk": "000000000120"}
    at = "2026-12-04T18:30:00.000Z"
    row = clip_row({"clipId": "abc", "streamId": "arena", "detectedAt": at,
                    "clipEndAt": at, "spikeRatio": 3.5, "status": "DETECTED"})
    assert row["feedSk"] == f"{at}#abc"
    assert row["scoreSk"] == f"0000035000#{at}#abc"
    assert row["jobPk"] == "ACTIVE"
