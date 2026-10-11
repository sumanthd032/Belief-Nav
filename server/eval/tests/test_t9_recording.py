from beliefnav_eval.t9_recording import json_objects


def test_back_to_back_json_samples_are_split():
    blob = b'{"t_ns": 1, "a": [1, 2]}{"t_ns": 2, "b": "x{y}"}\x00junk{"t_ns": 3}'
    assert [o["t_ns"] for o in json_objects(blob)] == [1, 2, 3]
