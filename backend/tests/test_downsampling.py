import numpy as np

from app.services.simulation.telemetry import downsample

GAP = np.nan


def test_buckets_report_mean_min_and_max() -> None:
    mean, low, high = downsample(np.array([1.0, 3.0, 10.0, 20.0, 7.0]), bucket=2)

    assert mean.tolist() == [2, 15, 7]
    assert low.tolist() == [1, 10, 7]
    assert high.tolist() == [3, 20, 7]


def test_gaps_are_ignored_unless_the_whole_bucket_is_missing() -> None:
    mean, low, high = downsample(np.array([GAP, 4.0, GAP, GAP]), bucket=2)

    for result in (mean, low, high):
        np.testing.assert_array_equal(result, [4, GAP])
