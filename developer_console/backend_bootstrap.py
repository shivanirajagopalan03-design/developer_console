"""Locate the shared application backend without copying it into the console."""
import importlib
import os
from pathlib import Path
import sys
from dotenv import dotenv_values

CONSOLE_ROOT = Path(__file__).resolve().parents[1]


def resolve_main_project_root(console_root=CONSOLE_ROOT):
    console_root = Path(console_root).resolve()
    configured = os.getenv('APP_PROJECT_ROOT', '').strip()
    if not configured:
        configured = str(dotenv_values(console_root / '.env', interpolate=False).get('APP_PROJECT_ROOT') or '').strip()
    root = Path(configured).expanduser() if configured else console_root.parent / 'ai_hybrid_evaluator_new'
    if not root.is_absolute():
        root = console_root / root
    root = root.resolve()
    required = ('backend/data_paths.py', 'backend/services/database_configuration_service.py',
                'backend/services/master_admin_service.py', 'backend/services/group_admin_service.py')
    if any(not (root / name).is_file() for name in required):
        raise RuntimeError('Shared application backend was not found. Set APP_PROJECT_ROOT '
                           'in the environment or console .env to the main application project folder.')
    return root


def configure_backend(console_root=CONSOLE_ROOT):
    root = resolve_main_project_root(console_root)
    expected = root / 'backend'
    loaded = sys.modules.get('backend')
    if loaded is not None:
        locations = {Path(path).resolve() for path in getattr(loaded, '__path__', [])}
        if locations != {expected}:
            raise RuntimeError('A different backend package is already loaded. Restart the console '
                               'with APP_PROJECT_ROOT pointing to the intended application.')
    sys.path[:] = [str(root)] + [entry for entry in sys.path if entry != str(root)]
    importlib.invalidate_caches()
    backend = importlib.import_module('backend')
    if {Path(path).resolve() for path in backend.__path__} != {expected}:
        raise RuntimeError('The selected backend is shadowed by another Python package. '
                           'Check APP_PROJECT_ROOT and restart the console.')
    return root
