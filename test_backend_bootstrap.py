"""Backend location resolution never loads credentials or application records."""
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch
from developer_console.backend_bootstrap import configure_backend, resolve_main_project_root


class BackendBootstrapTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.console = self.root / 'developer_console'
        self.console.mkdir()
        self.main = self.make_main(self.root / 'ai_hybrid_evaluator_new')
        environment = patch.dict(os.environ, {'APP_PROJECT_ROOT': ''})
        environment.start(); self.addCleanup(environment.stop)

    def make_main(self, root):
        for name in ('data_paths.py', 'services/database_configuration_service.py',
                     'services/master_admin_service.py', 'services/group_admin_service.py'):
            file = root / 'backend' / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('', encoding='utf-8')
        return root.resolve()

    def test_default_is_sibling_checkout(self):
        self.assertEqual(resolve_main_project_root(self.console), self.main)

    def test_environment_overrides_console_env_file(self):
        alternate = self.make_main(self.root / 'alternate app')
        (self.console / '.env').write_text('APP_PROJECT_ROOT=../ai_hybrid_evaluator_new\n')
        with patch.dict(os.environ, {'APP_PROJECT_ROOT': str(alternate)}):
            self.assertEqual(resolve_main_project_root(self.console), alternate)

    def test_console_env_relative_path_is_anchored_to_console(self):
        (self.console / '.env').write_text('APP_PROJECT_ROOT=../ai_hybrid_evaluator_new\n')
        self.assertEqual(resolve_main_project_root(self.console), self.main)

    def test_explicit_invalid_location_does_not_fall_back(self):
        with patch.dict(os.environ, {'APP_PROJECT_ROOT': str(self.root / 'missing')}):
            with self.assertRaisesRegex(RuntimeError, 'APP_PROJECT_ROOT'):
                resolve_main_project_root(self.console)

    def test_incomplete_backend_is_rejected(self):
        (self.main / 'backend/services/master_admin_service.py').unlink()
        with self.assertRaisesRegex(RuntimeError, 'backend was not found'):
            resolve_main_project_root(self.console)

    def test_loaded_other_backend_is_rejected(self):
        fake = ModuleType('backend'); fake.__path__ = [str(self.root / 'wrong/backend')]
        with patch.dict(sys.modules, {'backend': fake}):
            with self.assertRaisesRegex(RuntimeError, 'different backend'):
                configure_backend(self.console)

    def test_selected_backend_is_put_first_and_verified(self):
        fake = ModuleType('backend'); fake.__path__ = [str(self.main / 'backend')]
        with patch.dict(sys.modules, {'backend': fake}), patch.object(sys, 'path', list(sys.path)):
            self.assertEqual(configure_backend(self.console), self.main)
            self.assertEqual(sys.path[0], str(self.main))

    def test_import_shadowing_is_rejected(self):
        fake = ModuleType('backend'); fake.__path__ = [str(self.root / 'wrong/backend')]
        with patch.dict(sys.modules, {'backend': None}), patch.object(sys, 'path', list(sys.path)), \
             patch('developer_console.backend_bootstrap.importlib.import_module', return_value=fake):
            with self.assertRaisesRegex(RuntimeError, 'shadowed'):
                configure_backend(self.console)
