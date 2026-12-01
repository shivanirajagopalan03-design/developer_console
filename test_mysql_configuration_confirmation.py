"""Real temporary configuration writes; all database probes are mocked."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from cryptography.fernet import Fernet
import reflex as rx
from backend.services.database_configuration_service import DatabaseConfigurationService
import developer_console.developer_console as console

NOTICE = ('This operation replaces the local database configuration. '
          'No existing application records will be imported, migrated or deleted.')
SUCCESS = ('MySQL connection verified and local configuration saved successfully. '
           'No application records were imported or migrated.')


class MySQLConfirmationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        key = patch.dict('os.environ', {'APP_CREDENTIAL_ENCRYPTION_KEY': Fernet.generate_key().decode()})
        key.start(); self.addCleanup(key.stop)
        self.service = DatabaseConfigurationService(Path(temporary.name))
        self.form = dict(host='db.example.test', port='3306', database='evaluation',
                         username='test-admin', password='test-secret', ssl_mode='PREFERRED')
        probe = patch.object(self.service, '_probe_mysql')
        self.probe = probe.start(); self.addCleanup(probe.stop)
        self.service.save_profile('mysql', dict(self.form, confirm_replace_local_configuration=True))
        self.before = self.service.config_path.read_bytes()
        self.probe.reset_mock()
        root = rx.State(_reflex_internal_init=True)
        self.state = root.get_substate(tuple(console.State.get_full_name().split('.')))
        self.state.is_authenticated = True
        self.state._developer_authenticated = True
        for field, value in self.form.items():
            setattr(self.state, 'mysql_' + field, value)
        factory = patch.object(console, 'DatabaseConfigurationService', return_value=self.service)
        factory.start(); self.addCleanup(factory.stop)
        save = patch.object(self.service, 'save_profile', wraps=self.service.save_profile)
        self.save = save.start(); self.addCleanup(save.stop)
        migration = patch.object(self.service, '_migration_documents', side_effect=AssertionError('No migration allowed'))
        migration.start(); self.addCleanup(migration.stop)

    def assert_unchanged(self):
        self.save.assert_not_called()
        self.assertEqual(self.service.config_path.read_bytes(), self.before)

    async def test_request_only_opens_dialog(self):
        await self.state.save_mysql_configuration()
        self.assertTrue(self.state.show_mysql_confirmation)
        self.assertNotIn('confirm_replace_local_configuration', self.state._mysql_form())
        self.probe.assert_not_called()
        self.assert_unchanged()

    async def test_cancel_does_not_save_and_confirmation_cannot_be_replayed(self):
        await self.state.save_mysql_configuration()
        self.state.cancel_mysql_confirmation()
        await self.state.confirm_mysql_configuration()
        self.assertFalse(self.state.show_mysql_confirmation)
        self.assertEqual(self.state._pending_mysql_form, {})
        self.assert_unchanged()

    async def test_dismissal_and_open_event_cannot_bypass_confirmation(self):
        await self.state.save_mysql_configuration()
        self.state.set_show_mysql_confirmation(False)
        self.state.set_show_mysql_confirmation(True)
        await self.state.confirm_mysql_configuration()
        self.assert_unchanged()

    async def test_unauthorized_request_and_direct_confirm(self):
        for public, private in ((False, True), (True, False), (False, False)):
            self.state.is_authenticated, self.state._developer_authenticated = public, private
            await self.state.save_mysql_configuration()
            await self.state.confirm_mysql_configuration()
            self.assertFalse(self.state.show_mysql_confirmation)
            self.assert_unchanged()

    async def test_authorization_is_rechecked_after_request(self):
        await self.state.save_mysql_configuration()
        self.state._developer_authenticated = False
        await self.state.confirm_mysql_configuration()
        self.assertFalse(self.state.show_mysql_confirmation)
        self.assert_unchanged()

    async def test_each_connection_field_change_invalidates_confirmation(self):
        for field, value in dict(host='other.test', port='3307', database='other',
                                 username='other', password='other', ssl_mode='REQUIRED').items():
            with self.subTest(field=field):
                await self.state.save_mysql_configuration()
                getattr(self.state, 'set_mysql_' + field)(value)
                await self.state.confirm_mysql_configuration()
                self.assertFalse(self.state.show_mysql_confirmation)
                self.assert_unchanged()

    async def test_direct_field_mutation_also_rejects_stale_confirmation(self):
        await self.state.save_mysql_configuration()
        self.state.mysql_host = 'changed.test'
        await self.state.confirm_mysql_configuration()
        self.assertIn('changed', self.state.database_error)
        self.assert_unchanged()

    async def test_change_and_revert_still_requires_new_confirmation(self):
        await self.state.save_mysql_configuration()
        self.state.set_mysql_host('changed.test')
        self.state.set_mysql_host(self.form['host'])
        await self.state.confirm_mysql_configuration()
        self.assert_unchanged()

    async def test_success_sends_confirmation_and_clears_form_secrets(self):
        self.state.set_mysql_host('replacement.test')
        await self.state.save_mysql_configuration()
        await self.state.confirm_mysql_configuration()
        self.save.assert_called_once_with('mysql', dict(self.form, host='replacement.test',
                                                      confirm_replace_local_configuration=True))
        self.probe.assert_called_once()
        self.assertEqual(self.service.get_profile('mysql')['host'], 'replacement.test')
        self.assertEqual(self.state.database_message, SUCCESS)
        self.assertEqual(self.state.mysql_password, '')
        self.assertEqual(self.state.mysql_username, '')
        self.assertEqual(self.state._pending_mysql_form, {})
        self.assertNotIn(b'test-secret', self.service.config_path.read_bytes())

    async def test_blank_credentials_reuse_saved_secrets(self):
        self.state.set_mysql_username('')
        self.state.set_mysql_password('')
        await self.state.save_mysql_configuration()
        await self.state.confirm_mysql_configuration()
        self.assertEqual(self.probe.call_args.args[1],
                         {'username': self.form['username'], 'password': self.form['password']})

    async def test_failed_connection_preserves_configuration_and_consumes_confirmation(self):
        self.probe.side_effect = ValueError('Simulated failed connection')
        await self.state.save_mysql_configuration()
        await self.state.confirm_mysql_configuration()
        self.assertEqual(self.service.config_path.read_bytes(), self.before)
        self.assertEqual(self.state.database_message, '')
        self.assertEqual(self.state.database_test_status, 'MySQL connection failed')
        self.assertEqual(self.state.mysql_password, self.form['password'])
        await self.state.confirm_mysql_configuration()
        self.assertEqual(self.save.call_count, 1)

    async def test_test_connection_is_still_read_only_and_needs_no_confirmation(self):
        await self.state.test_mysql_connection()
        self.probe.assert_called_once()
        self.assertEqual(self.state.database_test_status, 'MySQL connection verified')
        self.assert_unchanged()

    async def test_duplicate_confirm_events_save_once(self):
        await self.state.save_mysql_configuration()
        await asyncio.gather(self.state.confirm_mysql_configuration(), self.state.confirm_mysql_configuration())
        self.assertEqual(self.save.call_count, 1)
        self.assertEqual(self.state.database_error, '')
        self.assertEqual(self.state.database_message, SUCCESS)

    async def test_logout_invalidates_pending_confirmation(self):
        await self.state.save_mysql_configuration()
        self.state.logout()
        await self.state.confirm_mysql_configuration()
        self.assertEqual(self.state._pending_mysql_form, {})
        self.assert_unchanged()

    def test_dialog_and_page_construct_with_exact_copy(self):
        dialog = str(console.mysql_configuration_confirmation_dialog())
        self.assertIn(NOTICE, dialog)
        self.assertIn('Cancel', dialog)
        self.assertIn('Confirm and Save', dialog)
        self.assertIsNotNone(console.mysql_configuration_page())
