from peakclip.comparison import comparison, match_detections


def test_label_matching_counts_duplicates_and_unmatched_detections():
    result = match_detections([11, 13, 30], ((10, 20), (31, 35)))
    assert result == {"truePositives": 1, "falsePositives": 2, "missed": 1, "duplicates": 1, "delays": [1]}


def test_primary_baseline_detects_exact_threshold_without_two_x_false_positive():
    primary = comparison()["results"]["3× sliding window"]
    by_case = {case["case"]: case for case in primary["cases"]}
    assert by_case["subthreshold 2x"]["falsePositives"] == 0
    assert by_case["exact threshold"]["truePositives"] == 1
