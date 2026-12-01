# Backend Developer Console

The console is a separate Reflex app. It manages the Master Admin account and database
configuration profiles; Group Admin accounts remain managed by the main app.

## Configure and run

1. Copy `.env.example` to `.env` and set private `DEV_CONSOLE_USERNAME` and
   `DEV_CONSOLE_PASSWORD` values. `.env` is ignored by Git.
2. From the Developer Console project folder, start the console with:

   ```powershell
   & .\.venv\Scripts\python.exe -m reflex run --env prod
   ```

The console serves its UI on port 3001 and its Reflex backend on port 8001.
It imports backend services directly from the main application's checkout; no
backend files are duplicated in this project.

Backend discovery uses `APP_PROJECT_ROOT` from the process environment first,
then the console's `.env`, then the sibling `../ai_hybrid_evaluator_new` folder.
Relative paths are resolved against the console folder, independent of the current
working directory. For a different checkout, set for example:

```powershell
$env:APP_PROJECT_ROOT = (Resolve-Path ..\ai_hybrid_evaluator_new).Path
```

The selected folder must contain `backend/services` and `backend/data_paths.py`.
An invalid explicit path fails with setup guidance instead of silently selecting
another checkout. If a different `backend` package is already loaded, restart the
console after fixing the selection. Changing source folders requires a restart.

Preserve existing encryption keys and credentials. Local database/API profiles use
the backend's local database credential cipher (`APP_DB_CREDENTIAL_ENCRYPTION_KEY`,
legacy `APP_CREDENTIAL_ENCRYPTION_KEY`, or its existing local key file). Shared AI
credentials use the separate shared-key configuration owned by the main backend.
Selecting a backend folder does not copy or change any keys. Database connection
settings remain entered through the console.

Clicking **Save and Use MySQL** opens a confirmation dialog. **Cancel**, Escape,
navigation, logout, or editing connection details invalidates that confirmation.
**Confirm and Save** rechecks console authorization and saves the reviewed local
configuration after the backend verifies the connection. It passes
`confirm_replace_local_configuration=True` only on that confirmed path.
No existing application records are imported, migrated or deleted by this save.
The separate **Test Connection** action verifies connectivity without saving. The API
checker verifies HTTPS transport only: no API contract or authentication endpoint is
configured, so it does not claim API authentication.

With an existing frontend on port 3001, start just the production backend using
`python scripts/run_backend.py` from the console folder. This works around the
installed CLI's forwarding of the frontend port in backend-only mode.

Any data migration is a separate operator task requiring its own approval.
The confirmation dialog does not authorize a migration.

## Isolated regression checks

From the console folder, run:

```powershell
& .\.venv\Scripts\python.exe scripts/run_isolated_tests.py
```

The runner selects the configured backend and delegates to its isolated regression
harness. It uses temporary application paths, blocks MySQL engine creation, and
tests connection behavior with mocked probes. It runs confirmation, backend
discovery, database management and administrator management tests by default.
No live configuration or existing key is used or changed.

Legacy storage-provider tests import `backend.storage`, which is absent from this
backend checkout. They remain outside the default compatibility suite; this runner
does not substitute another checkout or fabricate that package.
