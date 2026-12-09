import ast
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_functions(path, names, scope):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if len(functions) != len(names):
        raise AssertionError("Missing production function")
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), scope)
    return scope


class PersonalScheduleTests(unittest.TestCase):
    def test_full_target_at_15_and_manual_test_times(self):
        scope = load_functions(ROOT / "main.py", {"get_int_value_default", "get_min_max_by_time"},
                               {"config": {"MIN_STEP": "8001", "MAX_STEP": "8997"}})
        for hour, minute in [(0, 0), (10, 30), (15, 0), (15, 47), (22, 0), (23, 59)]:
            with self.subTest(hour=hour, minute=minute):
                scope["time_bj"] = SimpleNamespace(hour=hour, minute=minute)
                self.assertEqual(scope["get_min_max_by_time"](), (8001, 8997))

    def test_small_manual_probe_is_not_scaled(self):
        scope = load_functions(ROOT / "main.py", {"get_int_value_default", "get_min_max_by_time"},
                               {"config": {"MIN_STEP": "100", "MAX_STEP": "100"},
                                "time_bj": SimpleNamespace(hour=9, minute=0)})
        self.assertEqual(scope["get_min_max_by_time"](), (100, 100))

    def test_failed_submission_marks_execution_failed(self):
        scope = {"users": "example@example.invalid", "passwords": "test-only",
                 "use_concurrent": False, "encrypt_support": False,
                 "run_single_account": lambda *args: {"success": False},
                 "push_util": SimpleNamespace(push_results=lambda *args: None), "push_config": None}
        load_functions(ROOT / "main.py", {"execute"}, scope)
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as result:
                scope["execute"]()
        self.assertEqual(result.exception.code, 1)

    def test_token_refresh_does_not_log_token(self):
        import json
        response = SimpleNamespace(status_code=200,
                                   json=lambda: {"result": "ok", "token_info": {"app_token": "TEST_SECRET_SENTINEL"}})
        scope = {"requests": SimpleNamespace(get=lambda *args, **kwargs: response), "json": json}
        load_functions(ROOT / "util" / "zepp_helper.py", {"grant_app_token"}, scope)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            token, error = scope["grant_app_token"]("test-login-token")
        self.assertEqual(token, "TEST_SECRET_SENTINEL")
        self.assertIsNone(error)
        self.assertNotIn("TEST_SECRET_SENTINEL", output.getvalue())

    def test_device_lookup_uses_list_endpoint_and_bound_deviceid(self):
        import time
        def get(url, **kwargs):
            if not url.endswith('/v1/device/lists.json'):
                return SimpleNamespace(status_code=500, json=lambda: {})
            return SimpleNamespace(status_code=200, json=lambda: {
                "code": 1, "data": [
                    {"device_type": 2, "deviceid": "PHONE"},
                    {"device_type": 0, "productId": "91", "deviceid": "ab:cd:12:34", "mac": "DIFFERENT"}
                ]})
        scope = {"requests": SimpleNamespace(get=get), "time": time}
        load_functions(ROOT / "util" / "zepp_helper.py", {"get_user_device_id"}, scope)
        self.assertEqual(scope["get_user_device_id"]("test-token", "test-user"), "ABCD1234")

    def test_device_lookup_rejects_failed_empty_or_non_band_responses(self):
        import time
        for status, payload in [(500, {}), (200, {"code": 0, "data": [{"device_type": 0, "deviceid": "BAD"}]}),
                                (200, {"code": 1, "data": []}),
                                (200, {"code": 1, "data": [{"device_type": 2, "deviceid": "PHONE"}]}),
                                (200, {"code": 1, "data": [{"device_type": 0, "mac": "NOT_A_DEVICE_ID"}]})]:
            with self.subTest(status=status, payload=payload):
                response = SimpleNamespace(status_code=status, json=lambda: payload)
                scope = {"requests": SimpleNamespace(get=lambda *a, **kw: response), "time": time}
                load_functions(ROOT / "util" / "zepp_helper.py", {"get_user_device_id"}, scope)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertIsNone(scope["get_user_device_id"]("test-token", "test-user"))


if __name__ == "__main__":
    unittest.main()
