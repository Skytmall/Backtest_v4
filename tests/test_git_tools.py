"""Isolated Git integration tests; never modify the real project's work tree."""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'development/management/git_tools'
if not TOOLS.is_dir():  # standalone build-time test
    TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import update_manager as um
import source_reader as sr


class GitToolsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.top = Path(self.temp.name)
        self.root = self.top / 'work'
        self.root.mkdir()
        self.git('init', '--separate-git-dir=' + str(self.top / 'git'))
        self.git('config', 'user.name', 'Git Tools Test')
        self.git('config', 'user.email', 'test@local')
        self.git('config', 'core.autocrlf', 'false')
        self.write('code.py', 'def first():\n    return 1\n')
        self.write('中文.py', 'class A:\n    def hello(self):\n        return 3\n')
        self.write('.gitignore', '/workspace/exports/\n__pycache__/\n')
        for name in (*um.DOCS, *um.INDEXES, um.SYNC_SCRIPT):
            self.write(name, 'initial\n')
        self.git('add', '-A')
        self.git('commit', '-m', 'initial')
        self.base = um.head(self.root)

    def git(self, *args):
        return um.git(self.root, *args)

    def write(self, name, value):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value, encoding='utf-8', newline='\n')

    def package(self, test=None, new_file=False):
        self.write('code.py', 'def first():\n    return 2\n')
        if new_file:
            self.write('new.py', 'x = 9\n')
            self.git('add', '-A')
            blob = self.git('diff', '--cached', '--binary')
        else:
            blob = self.git('diff', '--binary')
        self.git('reset', '--hard', self.base)
        p = self.top / 'update.patch'
        p.write_bytes(blob)
        m = self.top / 'update.json'
        m.write_text(json.dumps({'schema': 1, 'base_commit': self.base,
                                 'patch': p.name, 'patch_sha256': hashlib.sha256(blob).hexdigest(),
                                 'message': 'test update', 'tests': [['{python}', '-c', test or 'import code; assert code.first() == 2']]}), encoding='utf-8')
        return m

    def test_check_no_changes_then_apply_commit(self):
        m = self.package(new_file=True)
        um.execute(self.root, m, sync=lambda root: None)
        self.assertEqual(um.clean(self.root), self.base)
        result = um.execute(self.root, m, apply=True, sync=lambda root: None)
        self.assertNotEqual(result, self.base)
        self.assertIn('return 2', (self.root/'code.py').read_text())
        self.assertTrue((self.root/'new.py').is_file())
        self.assertIn('Passed tests', (self.root/um.DOCS[1]).read_text())
        self.assertEqual(um.clean(self.root), result)
        with self.assertRaisesRegex(RuntimeError, 'Base commit mismatch'):
            um.execute(self.root, m, apply=True, sync=lambda root: None)

    def test_failed_test_rolls_back_new_and_modified_files(self):
        m = self.package('raise SystemExit(7)', new_file=True)
        with self.assertRaises(subprocess.CalledProcessError):
            um.execute(self.root, m, apply=True, sync=lambda root: None)
        self.assertEqual(um.clean(self.root), self.base)
        self.assertFalse((self.root/'new.py').exists())
        self.assertIn('return 1', (self.root/'code.py').read_text())

    def test_dirty_tree_refused(self):
        m = self.package()
        self.write('code.py', 'user changes\n')
        with self.assertRaisesRegex(RuntimeError, 'not clean'):
            um.execute(self.root, m, apply=True, sync=lambda root: None)
        self.assertEqual((self.root/'code.py').read_text(), 'user changes\n')

    def test_hash_mismatch_refused(self):
        m = self.package()
        (self.top/'update.patch').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            um.execute(self.root, m, apply=True, sync=lambda root: None)
        self.assertEqual(um.clean(self.root), self.base)

    def test_sync_failure_restores_docs(self):
        m = self.package()
        def fail(root):
            self.write(um.INDEXES[0], 'partial index\n')
            raise RuntimeError('sync failed')
        with self.assertRaisesRegex(RuntimeError, 'sync failed'):
            um.execute(self.root, m, apply=True, sync=fail)
        self.assertEqual(um.clean(self.root), self.base)
        self.assertEqual((self.root/um.DOCS[1]).read_text(), 'initial\n')
        self.assertEqual((self.root/um.INDEXES[0]).read_text(), 'initial\n')

    def test_untracked_test_output_retained(self):
        m = self.package('from pathlib import Path; Path("diagnostic.txt").write_text("keep")')
        with self.assertRaisesRegex(RuntimeError, 'unexpected untracked'):
            um.execute(self.root, m, apply=True, sync=lambda root: None)
        self.assertEqual(um.head(self.root), self.base)
        self.assertEqual((self.root/'diagnostic.txt').read_text(), 'keep')
        self.assertIn('return 1', (self.root/'code.py').read_text())

    def test_read_working_and_history(self):
        self.write('code.py', 'def first():\n    return 7\n')
        self.assertIn('return 7', sr.read_source(self.root, 'code.py'))
        self.assertIn('return 1', sr.read_source(self.root, 'code.py', self.base))
        self.assertIn('中文.py', sr.tracked(self.root))
        self.assertIn('return 3', sr.extract_symbol(sr.read_source(self.root, '中文.py'), 'A.hello'))
        with self.assertRaises(ValueError):
            sr.read_source(self.root, '../private.txt')

    def test_bundle_grep_and_diff(self):
        self.write('code.py', 'def first():\n    return 7\n')
        args = argparse.Namespace(rev=None, symbol=None, file=None, list=False, grep='return 7', diff=False, path=None)
        self.assertIn('code.py:2:', sr.bundle(self.root, args))
        args.grep = None
        args.diff = True
        self.assertIn('+    return 7', sr.bundle(self.root, args))


if __name__ == '__main__':
    unittest.main(verbosity=2)
