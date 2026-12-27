"""Regression coverage for game-local original archives using temporary fixtures."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import test_backend as fixtures

backend = fixtures.backend


class InplaceBackupTests(unittest.TestCase):
    original = fixtures.BackendTests.original
    project = fixtures.BackendTests.project

    setUp = fixtures.BackendTests.setUp

    def backup(self, original=None):
        digest = backend.hashlib.sha256(original or self.original).hexdigest()
        return self.archive.parent / f'app.asar.{digest}.bak'

    def record(self):
        return self.archive.parent / 'AttorneyAdventureTranslator.install.json'

    def install_one(self):
        project = self.project()
        project.edit('a', '证据 {0}', True)
        self.assertEqual(project.install(), 1)
        return project

    def test_install_reinstall_and_restore_use_inplace_original(self):
        project = self.install_one()
        original_hash = backend.hashlib.sha256(self.original).hexdigest()
        self.assertEqual(self.backup().read_bytes(), self.original)
        state = json.loads(self.record().read_text(encoding='utf-8'))
        self.assertEqual(state['original'], original_hash)
        self.assertIn(backend._sha(self.archive), state['patched'])
        self.assertFalse((backend.memory_dir() / 'originals').exists())
        reopened = self.project()
        self.assertTrue(reopened.installed)
        reopened.edit('b', '异议', False)
        self.assertEqual(reopened.install(), 2)
        self.assertEqual(self.backup().read_bytes(), self.original)
        self.project().restore()
        self.assertEqual(self.archive.read_bytes(), self.original)
        self.assertFalse(self.project().installed)

    def test_existing_inplace_backup_survives_data_directory_change(self):
        self.install_one()
        original_data = backend.DATA
        backend.DATA = self.workspace / 'different-private'
        try:
            reopened = self.project()
            self.assertTrue(reopened.installed)
            reopened.restore()
            self.assertEqual(self.archive.read_bytes(), self.original)
        finally:
            backend.DATA = original_data

    def test_corrupt_backup_never_replaces_installed_game(self):
        self.install_one()
        installed = self.archive.read_bytes()
        self.backup().write_bytes(b'corrupt original backup')
        with self.assertRaises((ValueError, OSError)):
            self.project().restore()
        self.assertEqual(self.archive.read_bytes(), installed)
        self.assertEqual(self.backup().read_bytes(), b'corrupt original backup')

    def test_reinstall_refuses_corrupt_backup_without_overwriting_game(self):
        project = self.install_one()
        installed = self.archive.read_bytes()
        self.backup().write_bytes(b'corrupt backup')
        with self.assertRaises((ValueError, OSError)):
            project.install()
        self.assertEqual(self.archive.read_bytes(), installed)
        self.assertEqual(self.backup().read_bytes(), b'corrupt backup')

    def test_legacy_record_still_restores_existing_installation(self):
        original_hash = backend.hashlib.sha256(self.original).hexdigest()
        code = backend.hashlib.sha256(backend.os.fsencode(str(self.folder.resolve()).casefold())).hexdigest()[:20]
        store = backend.memory_dir() / 'originals' / code
        legacy = store / original_hash / 'resources' / 'app.asar'
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(self.original)
        self.archive.write_bytes(b'previously installed localized archive')
        patched_hash = backend._sha(self.archive)
        (store / 'install.json').write_text(json.dumps({'original': original_hash, 'patched': [patched_hash]}), encoding='utf-8')
        project = self.project()
        self.assertTrue(project.installed)
        project.restore()
        self.assertEqual(self.archive.read_bytes(), self.original)
        self.assertEqual(legacy.read_bytes(), self.original)

    def test_update_between_scan_and_install_never_overwrites_update(self):
        project = self.project()
        project.edit('a', '证据 {0}', True)
        update = b'new Steam game version'
        self.archive.write_bytes(update)
        with self.assertRaises((ValueError, OSError)):
            project.install()
        self.assertEqual(self.archive.read_bytes(), update)
        self.assertFalse(self.backup().exists())

    def test_new_game_version_gets_distinct_backup(self):
        self.install_one()
        first_backup = self.backup()
        update = b'new Steam game version'
        self.archive.write_bytes(update)

        def scan(folder):
            path = Path(folder)
            if path.is_dir():
                path = path / 'resources' / 'app.asar'
            content = path.read_bytes()
            self.assertIn(content, (self.original, update))
            return SimpleNamespace(path=path, fingerprint=backend._sha(path), version='test', entries=self.entries)

        backend.game.scan = scan
        def build(scan_result, translations, target, output, *, collect_runtime=False, locked_ids=()):
            self.assertEqual(scan_result.path.read_bytes(), update)
            Path(output).write_text(json.dumps({'target': target, **translations}, ensure_ascii=False), encoding='utf-8')
            return len(translations)

        backend.game.build = build
        project = self.project()
        self.assertFalse(project.installed)
        project.edit('a', '证据 {0}', True)
        project.install()
        self.assertEqual(first_backup.read_bytes(), self.original)
        self.assertEqual(self.backup(update).read_bytes(), update)
        self.project().restore()
        self.assertEqual(self.archive.read_bytes(), update)
