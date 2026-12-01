"""Run console regressions using temporary storage and blocked MySQL engines."""
from pathlib import Path
import runpy
import sys

CONSOLE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONSOLE_ROOT))
from developer_console.backend_bootstrap import configure_backend

if __name__ == '__main__':
    main_root = configure_backend()
    runner = main_root / 'scripts' / 'run_isolated_credential_tests.py'
    if not runner.is_file():
        raise SystemExit('The selected backend lacks the isolated regression runner. Update that checkout first.')
    selected = sys.argv[1:] or ['-q', *(str(CONSOLE_ROOT / name) for name in (
        'test_mysql_configuration_confirmation.py', 'test_backend_bootstrap.py',
        'test_database_management.py', 'test_admin_management.py'))]
    sys.argv = [str(runner), *selected]
    runpy.run_path(str(runner), run_name='__main__')
