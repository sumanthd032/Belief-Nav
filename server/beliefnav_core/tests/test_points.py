import numpy as np

from beliefnav_core import points
from beliefnav_core.config import PublishConfig


def test_far_and_weak_points_are_dropped():
    cams = np.array([[0.0, 1.4, 0.0], [10.0, 1.4, 0.0]])
    xyz = np.array(
        [
            [5.0, 1.0, 2.0],  # in the corridor
            [5.0, 1.0, 50.0],  # far outside: dropped
            [1.0, 2.0, 1.0],  # weak: two views, 3 px
            [1.0, 2.0, 1.5],  # two views but fits well: kept
        ]
    )
    track = np.array([5, 9, 2, 2])
    error = np.array([0.5, 0.4, 3.0, 0.8])
    keep = points.keep_mask(xyz, cams, track, error, PublishConfig())
    assert keep.tolist() == [True, False, False, True]
    assert (
        points.keep_mask(xyz[:0], cams, track[:0], error[:0], PublishConfig()).size == 0
    )
