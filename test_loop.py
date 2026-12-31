"""Checks for loop.py. Run: python test_loop.py"""

import numpy as np

import loop


def test_plate_matches_published_test():
    for Q, R_test in loop.PLATE_TEST:
        assert abs(loop.plate(Q, loop.WATER, loop.K)[0] / R_test - 1) < 0.10


def test_manifold_predicts_points_left_out_of_the_fit():
    for Q, psi in loop.MANIFOLD_TEST[1:-1]:
        assert abs(loop.manifold(Q) / loop.PSI_TO_KPA / psi - 1) < 0.05


def test_flows_are_equal_when_clean_and_always_add_up():
    assert np.allclose(loop.solve_rack(36, loop.CLEAN)[0], 6)
    for x in (10, 100, 1000, 1e6):      # up to a fully blocked server
        flows = loop.solve_rack(36, [x] + [1] * 5)[0]
        assert abs(flows.sum() - 36) < 1e-6 and flows[0] < flows[1]


def test_limit_that_is_never_reached():
    assert loop.lowest_safe_speed(loop.CLEAN, 30) == (0, "none")


def test_no_safe_speed():
    assert loop.lowest_safe_speed(loop.BLOCKED, 45, 1.1) == (None, "GPU")


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
            print("passed:", name)
