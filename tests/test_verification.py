from agents.tools import calculate_mpe_g, evaluate_test_point


def test_class_iii_mpe_initial():
    # Class III, e = 5g, load = 1 kg -> 200e (<= 500e) -> MPE = 0.5 * 5g = 2.5g
    assert calculate_mpe_g("III", 1.0, 5.0, in_service=False) == 2.5
    # load = 5 kg -> 1000e (500e < n <= 2000e) -> MPE = 1.0 * 5g = 5.0g
    assert calculate_mpe_g("III", 5.0, 5.0, in_service=False) == 5.0
    # load = 15 kg -> 3000e (> 2000e) -> MPE = 1.5 * 5g = 7.5g
    assert calculate_mpe_g("III", 15.0, 5.0, in_service=False) == 7.5


def test_in_service_mpe_doubles():
    assert calculate_mpe_g("III", 1.0, 5.0, in_service=True) == 5.0


def test_evaluate_test_point_pass_and_fail():
    res_pass = evaluate_test_point("III", 1.0, 1.002, 5.0)
    assert res_pass["passed"] is True
    assert res_pass["error_g"] == 2.0

    res_fail = evaluate_test_point("III", 1.0, 1.010, 5.0)
    assert res_fail["passed"] is False
    assert res_fail["error_g"] == 10.0
