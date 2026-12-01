"""Local, fail-closed Git patch workflow for Backtest_v4. Run only trusted packages."""
import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = ('RULES.md', 'docs/PROGRESS.md', 'docs/DEVELOPMENT_HANDOFF.md')
INDEXES = ('ARCHITECTURE.md', 'docs/ARCHITECTURE.md', 'docs/dependencies.json',
           'development/management/metadata/dependencies.json',
           'development/management/metadata/external_dependencies.json')
SYNC_SCRIPT = 'docs/update_project_index.ps1'


def git(root, *args, ok=(0,), echo=False):
    p = subprocess.run(['git', '-C', str(root), *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, check=False)
    if p.returncode not in ok:
        raise RuntimeError(f'git {args[0]} failed ({p.returncode}): ' +
                           p.stderr.decode('utf-8', errors='replace'))
    if echo:
        print(p.stdout.decode('utf-8', errors='replace'), end='', flush=True)
    return p.stdout


def head(root):
    return git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()


def clean(root):
    actual = Path(git(root, 'rev-parse', '--show-toplevel').decode('utf-8').strip()).resolve()
    if actual != Path(root).resolve():
        raise RuntimeError('Not the intended Git work tree.')
    if git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=no'):
        raise RuntimeError('Work tree/index is not clean; commit reviewed changes or store them separately. No files modified.')
    for name in ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'rebase-merge', 'rebase-apply', 'sequencer'):
        value = Path(git(root, 'rev-parse', '--git-path', name).decode('utf-8').strip())
        if not value.is_absolute():
            value = root / value
        if value.exists():
            raise RuntimeError('Existing Git operation: ' + name)
    git(root, 'symbolic-ref', '--quiet', 'HEAD')  # refuse detached HEAD
    return head(root)


def paths(raw):
    return {p.decode('utf-8') for p in raw.split(b'\0') if p}


def changed(root, *args):
    return paths(git(root, 'diff', '--name-only', '--no-renames', '-z', *args, '--'))


def untracked(root):
    return paths(git(root, 'ls-files', '--others', '--exclude-standard', '-z'))


def read_package(manifest):
    manifest = Path(manifest).resolve()
    data = json.loads(manifest.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict) or data.get('schema') != 1:
        raise ValueError('Manifest schema must be 1.')
    required = {'schema', 'base_commit', 'patch', 'patch_sha256', 'message', 'tests'}
    if set(data) != required:
        raise ValueError('Manifest fields must be exactly: ' + ', '.join(sorted(required)))
    for key in ('base_commit', 'patch', 'patch_sha256', 'message'):
        if not isinstance(data[key], str) or not data[key].strip():
            raise ValueError('Invalid field: ' + key)
    for key, lengths in [('base_commit', (40, 64)), ('patch_sha256', (64,))]:
        value = data[key]
        if len(value) not in lengths or any(c not in '0123456789abcdef' for c in value):
            raise ValueError('Invalid hexadecimal field: ' + key)
    if '\n' in data['message'] or '\r' in data['message'] or len(data['message']) > 200:
        raise ValueError('Commit message must be one line, up to 200 characters.')
    patch = manifest.parent / data['patch']
    if Path(data['patch']).name != data['patch'] or patch.suffix not in ('.patch', '.diff') or not patch.is_file():
        raise ValueError('Patch must be a .patch/.diff filename next to manifest.')
    blob = patch.read_bytes()
    if hashlib.sha256(blob).hexdigest() != data['patch_sha256']:
        raise ValueError('Patch SHA-256 mismatch.')
    tests = data['tests']
    if not isinstance(tests, list) or not tests:
        raise ValueError('At least one test is required.')
    for args in tests:
        if not isinstance(args, list) or len(args) < 2 or args[0] != '{python}' or not all(isinstance(a, str) and a and '\0' not in a for a in args):
            raise ValueError('Each test must be an argv list starting with {python}.')
    return data, blob


def apply_patch(root, blob, check):
    args = ['git', '-C', str(root), 'apply', '--index', '--whitespace=nowarn']
    if check:
        args.append('--check')
    # Send the already hash-verified bytes, not an editable path.
    p = subprocess.run(args + ['-'], input=blob, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError('git apply failed: ' + p.stderr.decode('utf-8', errors='replace'))


def run_tests(root, tests):
    for args in tests:
        cmd = [sys.executable, *args[1:]]
        print('TEST:', repr(cmd), flush=True)
        subprocess.run(cmd, cwd=root, check=True)


def append_note(root, name, note):
    p = root / name
    if not p.is_file():
        raise RuntimeError('Required document missing: ' + name)
    old = p.read_bytes()
    old.decode('utf-8-sig')  # don't damage unexpected encodings
    p.write_bytes(old.rstrip(b'\r\n') + b'\n\n' + note.encode('utf-8') + b'\n')


def sync_index(root):
    if not (root / SYNC_SCRIPT).is_file():
        raise RuntimeError('Missing ' + SYNC_SCRIPT)
    subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                    '-File', str(root / SYNC_SCRIPT)], cwd=root, check=True)


def rollback(root, base):
    if head(root) != base:
        raise RuntimeError('HEAD changed during update. Automatic rollback refused; inspect Git history.')
    affected = changed(root, base) | changed(root, '--cached', base)
    if affected:
        git(root, 'restore', '--source=' + base, '--staged', '--worktree', '--', *sorted(affected), echo=True)
    leftovers = untracked(root)
    if leftovers:
        print('Untracked test outputs retained:', sorted(leftovers), flush=True)
    print('Tracked files and Git index restored to', base, flush=True)


def execute(root, manifest, *, apply=False, sync=sync_index):
    root = Path(root).resolve()
    data, blob = read_package(manifest)
    base = clean(root)
    original_untracked = untracked(root)
    if base != data['base_commit']:
        raise RuntimeError(f'Base commit mismatch: expected {data["base_commit"]}, actual {base}')
    # Confirm required project integration paths before any changes.
    for name in (*DOCS, *INDEXES, SYNC_SCRIPT):
        if not (root / name).is_file():
            raise RuntimeError('Required project path missing: ' + name)
    apply_patch(root, blob, True)
    print('PATCH CHECK PASS', base, flush=True)
    if not apply:
        return base
    try:
        apply_patch(root, blob, False)
        patched = changed(root, '--cached', base)
        if not patched:
            raise RuntimeError('Patch has no changes.')
        staged_tree = git(root, 'write-tree')
        run_tests(root, data['tests'])
        if head(root) != base or changed(root) or git(root, 'write-tree') != staged_tree or untracked(root) != original_untracked:
            raise RuntimeError('Tests changed tracked files, index, HEAD or created unexpected untracked files.')
        note = (f'## Git update: {data["message"]}\n\n'
                f'- Date: {datetime.now().astimezone().isoformat(timespec="seconds")}\n'
                f'- Base: `{base}`\n- Patch SHA-256: `{data["patch_sha256"]}`\n'
                '- Changed paths: ' + ', '.join(sorted(patched)) + '\n'
                '- Passed tests: ' + '; '.join(repr(a) for a in data['tests']) + '\n'
                '- Manual GUI and external-service acceptance: not implied by these tests.')
        for name in DOCS[1:]:
            append_note(root, name, note)
        sync(root)
        permitted = set(DOCS[1:]) | set(INDEXES)
        if head(root) != base or git(root, 'write-tree') != staged_tree or changed(root) - permitted or untracked(root) != original_untracked:
            raise RuntimeError('Unexpected changes during documentation/index update.')
        for name in sorted(permitted):
            if not (root / name).is_file():
                raise RuntimeError('Index/document missing after sync: ' + name)
        git(root, 'add', '--', *sorted(permitted))
        if changed(root) or untracked(root) != original_untracked:
            raise RuntimeError('Unexpected unstaged files before commit.')
        git(root, 'commit', '-m', data['message'], echo=True)
    except BaseException:
        rollback(root, base)
        raise
    result = head(root)
    print('UPDATE PASS', result, flush=True)
    if git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=no'):
        print('WARNING: post-commit working tree is not clean; inspect git status.', flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'apply'))
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    try:
        execute(ROOT, args.manifest, apply=args.action == 'apply')
    except (Exception, KeyboardInterrupt) as exc:
        print('UPDATE FAILED:', exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
