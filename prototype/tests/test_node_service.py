"""Background controls and startup contracts without changing OS services."""

import argparse
import json
from pathlib import Path
import plistlib
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import node_service as service
import setup_node as setup
from test_node_setup import request, invite


class NodeServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='node service % $ space ')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.patch = patch.object(setup, 'STATE', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        service.configure('auto', True, False)

    def test_controls_preserve_identity_and_credentials(self):
        (self.root / 'request.json').write_text(json.dumps(request()))
        (self.root / 'invite.json').write_text(json.dumps(invite()))
        (self.root / 'id_ed25519').write_text('private fixture')
        self.assertEqual(service.identity()[0]['node_id'], 'node-test')
        args = argparse.Namespace(service=False, status=False, mode='in_game', stop=False,
                                  autostart=None, uninstall_service=False, background=False)
        self.assertEqual(service.command(args), 0)
        self.assertEqual(service.settings()['mode'], 'in_game')
        self.assertEqual((self.root / 'id_ed25519').read_text(), 'private fixture')
        self.assertNotIn(invite()['worker_token'], (self.root / 'service.json').read_text())
        args.mode = None
        args.battery = 'share'
        self.assertEqual(service.command(args), 0)
        self.assertFalse(service.settings()['pause_on_battery'])
        self.assertEqual(service.settings()['mode'], 'in_game')

    def test_battery_policy_pauses_and_restores_the_saved_mode(self):
        value = service.settings()
        for battery, expected in [(None, 'auto'), (SimpleNamespace(power_plugged=False), 'in_game'),
                                  (SimpleNamespace(power_plugged=True), 'auto')]:
            self.assertEqual(service.effective_mode(value, battery)[0], expected)
        value['pause_on_battery'] = False
        self.assertEqual(service.effective_mode(value, SimpleNamespace(power_plugged=False))[0], 'auto')
        self.assertEqual(value['mode'], 'auto')

    def test_corrupted_policy_is_rejected(self):
        for key, bad in [('version', True), ('mode', {}), ('mode', 'unknown'), ('pause_on_battery', 'yes'), ('path', 'bad\npath')]:
            with self.subTest(key=key):
                value = {'version': 1, 'mode': 'auto', 'pause_on_battery': True,
                         'autostart': False, 'stop_requested': False, 'path': '/tools'}
                value[key] = bad
                service.save_settings(value)
                with self.assertRaises(ValueError):
                    service.settings()

    def test_lock_prevents_two_sessions_and_releases(self):
        self.assertFalse(service.running())
        with service.node_lock():
            self.assertTrue(service.running())
            with self.assertRaises(BlockingIOError):
                with service.node_lock():
                    self.fail('Duplicate session acquired the lock')
        self.assertFalse(service.running())

    def test_linux_unit_has_private_paths_and_no_credentials(self):
        python = self.root / '.venv/bin/python'
        with patch.object(setup, 'ROOT', self.root):
            unit = service.service_definition('Linux', 'node-test', python, True)
        self.assertIn('KillMode=mixed', unit)
        self.assertIn('Restart=on-failure', unit)
        self.assertIn('UMask=0077', unit)
        self.assertIn('%% $$ space ', unit)
        self.assertNotIn(invite()['worker_token'], unit)
        with self.assertRaises(ValueError):
            service.unit_quote('bad\npath')

    def test_launchagent_uses_arguments_without_shell_interpolation(self):
        python = self.root / '.venv/bin/python'
        with patch.object(setup, 'ROOT', self.root):
            data = plistlib.loads(service.service_definition('Darwin', 'node-test', python, True).encode())
        self.assertEqual(data['ProgramArguments'], [str(python), str(self.root / 'setup_node.py'), '--service'])
        self.assertEqual(data['KeepAlive'], {'SuccessfulExit': False})
        self.assertEqual(data['ProcessType'], 'Background')
        self.assertNotIn('EnvironmentVariables', data)

    def test_windows_task_runs_as_current_user_without_password_and_optional_logon(self):
        ns = {'t': 'http://schemas.microsoft.com/windows/2004/02/mit/task'}
        for autostart in (False, True):
            xml = service.service_definition('Windows', 'node-test', self.root / 'python.exe', autostart, sid='S-1-5-21-123')
            root = ET.fromstring(xml)
            self.assertEqual(root.find('.//t:LogonType', ns).text, 'InteractiveToken')
            self.assertEqual(root.find('.//t:RunLevel', ns).text, 'LeastPrivilege')
            self.assertEqual(root.find('.//t:ExecutionTimeLimit', ns).text, 'PT0S')
            self.assertEqual(root.find('.//t:LogonTrigger', ns) is not None, autostart)
            self.assertNotIn(invite()['worker_token'], xml)

    def test_duplicate_background_start_does_not_change_service_or_settings(self):
        original = (self.root / 'service.json').read_text()
        with patch.object(service, 'running', return_value=True), patch.object(service, 'install') as install:
            with self.assertRaises(ValueError):
                service.start()
            install.assert_not_called()
        self.assertEqual((self.root / 'service.json').read_text(), original)

    def test_native_start_success_without_a_live_process_is_not_reported_as_ready(self):
        with patch.object(service, 'running', return_value=False), \
             patch.object(service, 'install', return_value=('Linux', 'node-test', self.root / 'node-test.service')), \
             patch.object(service, 'run_command'), patch.object(service.time, 'sleep'):
            with self.assertRaisesRegex(ValueError, 'did not become ready'):
                service.start()
