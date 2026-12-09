import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]


def binding_scope(before, after, bind_error=False):
    scope = {"requests": None, "secrets": __import__('secrets'), "json": __import__('json')}
    source = ROOT / 'bind_virtual_once.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'bind_once')
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), 'exec'), scope)
    state = {"queries": 0, "posts": 0, "saves": 0}
    def query(*args, **kwargs):
        state['queries'] += 1
        return before if state['queries'] == 1 else after
    def bind(*args, **kwargs):
        state['posts'] += 1
        if bind_error:
            raise ValueError('Request result unknown')
    scope.update(get_device_list=query, bind_virtual_device=bind)
    def save():
        state['saves'] += 1
    return scope['bind_once'], state, save


class BindingTrialTests(unittest.TestCase):
    def test_preservation_query_requests_all_devices(self):
        tree = ast.parse((ROOT / 'bind_virtual_once.py').read_text(encoding='utf-8'))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'get_device_list')
        def get(url, **kwargs):
            self.assertEqual(kwargs['params']['enableMultiDevice'], 'true')
            return SimpleNamespace(status_code=200, json=lambda: {'code': 1, 'data': []})
        scope = {'requests': SimpleNamespace(get=get, RequestException=RuntimeError),
                 'time': __import__('time')}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'bind_virtual_once.py', 'exec'), scope)
        self.assertEqual(scope['get_device_list']('token', 'uid'), [])

    def test_preserves_old_device_and_selects_verified_new_record(self):
        cache = {'bound_device_id': 'OLD', 'virtual_binding_trial': {'device_id': 'NEW', 'mac': 'AA'}}
        before = [{'deviceid': 'OLD'}]
        after = before + [{'deviceid': 'NEW'}]
        bind, state, save = binding_scope(before, after)
        bind('token', 'uid', cache, save)
        self.assertEqual(cache['bound_device_id'], 'NEW')
        self.assertTrue(cache['virtual_binding_trial']['verified'])
        self.assertEqual(state['posts'], 1)
        self.assertEqual(state['queries'], 2)

    def test_missing_old_record_fails_without_switching_upload_device(self):
        cache = {'bound_device_id': 'OLD', 'virtual_binding_trial': {'device_id': 'NEW', 'mac': 'AA'}}
        bind, state, save = binding_scope([{'deviceid': 'OLD'}], [{'deviceid': 'NEW'}])
        with self.assertRaises(ValueError):
            bind('token', 'uid', cache, save)
        self.assertEqual(cache['bound_device_id'], 'OLD')
        self.assertFalse(cache['virtual_binding_trial'].get('verified', False))

    def test_uncertain_request_cannot_create_another_record_on_rerun(self):
        cache = {'bound_device_id': 'OLD', 'virtual_binding_trial': {'device_id': 'NEW', 'mac': 'AA'}}
        bind, state, save = binding_scope([{'deviceid': 'OLD'}], [{'deviceid': 'OLD'}], True)
        with self.assertRaises(ValueError):
            bind('token', 'uid', cache, save)
        with self.assertRaises(ValueError):
            bind('token', 'uid', cache, save)
        self.assertEqual(state['posts'], 1)
        self.assertTrue(cache['virtual_binding_trial']['attempted'])
        self.assertGreaterEqual(state['saves'], 1)

    def test_confirmed_record_rerun_does_not_post_again(self):
        cache = {'virtual_binding_trial': {'device_id': 'NEW', 'mac': 'AA', 'attempted': True,
                                           'before_ids': ['OLD'], 'verified': True}}
        bind, state, save = binding_scope([{'deviceid': 'OLD'}, {'deviceid': 'NEW'}], [])
        bind('token', 'uid', cache, save)
        self.assertEqual(state['posts'], 0)
        self.assertEqual(cache['bound_device_id'], 'NEW')

    def test_verify_only_never_sends_binding_request(self):
        cache = {'virtual_binding_trial': {'device_id': 'NEW', 'mac': 'AA'}}
        bind, state, save = binding_scope([{'deviceid': 'OLD'}], [])
        with self.assertRaises(ValueError):
            bind('token', 'uid', cache, save, allow_create=False)
        self.assertEqual(state['posts'], 0)

    def test_full_login_refresh_preserves_chosen_device_and_trial(self):
        tree = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'MiMotionRunner')
        helper = SimpleNamespace(check_app_token=lambda *a: (False, None),
                                 grant_app_token=lambda *a: (None, None),
                                 grant_login_tokens=lambda access, *a: (None, None, None, None)
                                 if access == 'old' else ('login', 'app', 'uid', None),
                                 login_access_token=lambda *a: ('new', None))
        scope = {'uuid': uuid, 'zeppHelper': helper, 'get_time': lambda: 'now',
                 'user_tokens': {'test@example.invalid': {'access_token': 'old', 'user_id': 'uid',
                                  'bound_device_id': 'NEW', 'virtual_binding_trial': {'verified': True}}}}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), 'main.py', 'exec'), scope)
        self.assertEqual(scope['MiMotionRunner']('test@example.invalid', 'test').login(), 'app')
        self.assertEqual(scope['user_tokens']['test@example.invalid']['bound_device_id'], 'NEW')
        self.assertTrue(scope['user_tokens']['test@example.invalid']['virtual_binding_trial']['verified'])


if __name__ == '__main__':
    unittest.main()
