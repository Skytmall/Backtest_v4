"""Read tracked source files, exact symbols, literal matches and Git differences."""
import argparse
import ast
import subprocess
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[3]


def git(root, *args, ok=(0,)):
    p = subprocess.run(['git', '-C', str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode not in ok:
        raise RuntimeError(p.stderr.decode('utf-8', errors='replace') or f'git {args[0]}: {p.returncode}')
    return p.stdout


def decode(raw):
    return raw.decode('utf-8-sig')


def revision(root, name):
    return decode(git(root, 'rev-parse', '--verify', '--end-of-options', name + '^{commit}')).strip()


def tracked(root, rev=None):
    raw = git(root, 'ls-tree', '-r', '--name-only', '-z', rev) if rev else git(root, 'ls-files', '-z')
    return sorted(set(decode(raw).split('\0')) - {''})


def read_source(root, name, rev=None):
    name = name.replace('\\', '/')
    p = PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or ':' in name or p.as_posix() != name:
        raise ValueError('Use a repository-relative file path: ' + name)
    if name not in tracked(root, rev):
        raise ValueError('File is not tracked in requested version: ' + name)
    if rev:
        raw = git(root, 'show', rev + ':' + name)
    else:
        file = root / name
        if not file.resolve().is_relative_to(root.resolve()) or file.is_symlink() or not file.is_file():
            raise ValueError('Unsafe or missing file: ' + name)
        raw = file.read_bytes()
    if b'\0' in raw:
        raise ValueError('Binary source not supported: ' + name)
    return decode(raw)


def extract_symbol(source, symbol):
    tree = ast.parse(source)
    found = []
    def visit(node, prefix=''):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                qualified = prefix + child.name
                if symbol in (child.name, qualified):
                    found.append((qualified, child))
                visit(child, qualified + '.')
            else:
                visit(child, prefix)
    visit(tree)
    if len(found) != 1:
        raise ValueError(f'Expected one symbol {symbol!r}, found {[n for n, _ in found]}. Use qualified name.')
    name, node = found[0]
    start = min([node.lineno, *[d.lineno for d in node.decorator_list]])
    end = node.end_lineno
    return f'### {name}: lines {start}-{end}\n' + '\n'.join(source.splitlines()[start-1:end]) + '\n'


def bundle(root, args):
    root = Path(root).resolve()
    actual = Path(decode(git(root, 'rev-parse', '--show-toplevel')).strip()).resolve()
    if actual != root:
        raise ValueError('Not the intended work tree.')
    base = revision(root, 'HEAD')
    rev = revision(root, args.rev) if args.rev else None
    if args.symbol and not args.file:
        raise ValueError('--symbol requires --file.')
    status = decode(git(root, '-c', 'core.quotePath=false', 'status', '--short', '--untracked-files=normal'))
    parts = [f'HEAD: {base}\nSource: {rev or "WORKING TREE (tracked files only)"}\nWorking-tree status:\n{status or "clean"}\n']
    if args.list:
        parts.append('\n'.join(tracked(root, rev)) + '\n')
    if args.file:
        for name in args.file:
            source = read_source(root, name, rev)
            parts.append(f'\n========== BEGIN: {name} ==========\n' +
                         (extract_symbol(source, args.symbol) if args.symbol else source) +
                         f'\n========== END: {name} ==========\n')
    if args.grep is not None:
        scope = [rev] if rev else []
        parts.append('\n========== Literal matches ==========\n' + decode(git(root, '-c', 'core.quotePath=false', 'grep', '-n', '-I', '-F', '-e', args.grep, *scope, '--', *(args.path or ['*.py']), ok=(0, 1))))
    if args.diff:
        parts.append('\n========== Diff ==========\n' + decode(git(root, 'diff', '--no-ext-diff', '--no-textconv', rev or base, '--', *(args.path or []))))
        if rev:
            parts.append('\nDiff compares requested revision with current tracked work tree.\n')
    return '\n'.join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--list', action='store_true')
    mode.add_argument('--file', action='append')
    mode.add_argument('--grep')
    mode.add_argument('--diff', action='store_true')
    parser.add_argument('--symbol')
    parser.add_argument('--rev', help='Commit, tag or ref; default working tree')
    parser.add_argument('--path', action='append', help='Git pathspec for grep/diff')
    parser.add_argument('--output', type=Path, help='New TXT outside repo or in ignored path')
    args = parser.parse_args()
    try:
        content = bundle(ROOT, args)
        out = args.output or ROOT / 'workspace/exports' / ('source_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.txt')
        out = out.resolve()
        if out.suffix.lower() != '.txt':
            raise ValueError('Output must be .txt')
        if out.is_relative_to(ROOT):
            rel = out.relative_to(ROOT).as_posix()
            # A tracked file never passes standard check-ignore.
            git(ROOT, 'check-ignore', '-q', '--', rel)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(content)
        print(out)
    except (Exception, KeyboardInterrupt) as exc:
        print('SOURCE READ FAILED:', exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
