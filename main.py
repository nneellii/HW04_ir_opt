import argparse
import json
import sys
from pathlib import Path
from funny_parser import parse
from semantic import analyze
from ir import generate
from optimize import cfg, optimize, interference, metrics
from runtime import execute


def compile_source(source):
    ast, errors = parse(source)
    if not errors:
        errors = analyze(ast)
    return ast, errors


def show(fn):
    for i, ins in enumerate(fn.code):
        print(f'  {i:02} {ins}')


def main():
    p = argparse.ArgumentParser(description='Funny HW4: IR, CFG, оптимизации')
    p.add_argument('file', nargs='?')
    p.add_argument('--no-opt', action='store_true')
    for flag in ('const', 'algebra', 'dce'):
        p.add_argument('--no-' + flag, action='store_true')
    p.add_argument('--run', metavar='FUNCTION')
    p.add_argument('--args', default='[]', help='аргументы JSON')
    args = p.parse_args()
    ast, errors = compile_source(Path(args.file).read_text(encoding='utf-8') if args.file else sys.stdin.read())
    if errors:
        for line, col, msg in errors:
            print(f'{args.file or "<stdin>"}:{line}:{col}: ошибка: {msg}', file=sys.stderr)
        return 1
    before = generate(ast)
    after = {n: f if args.no_opt else optimize(f, not args.no_const, not args.no_algebra, not args.no_dce) for n, f in before.items()}
    for name, fn in after.items():
        print(f'\n=== {name}: IR до ===')
        show(before[name])
        print('=== IR после ===')
        show(fn)
        print('CFG:')
        for i, b in enumerate(cfg(fn.code)):
            print(f'  B{i}: ' + '; '.join(map(str, b.code)) + ' -> ' + ', '.join(f'B{j}' for j in b.succ))
        graph, colors = interference(fn)
        print('Граф конфликтов (временные):')
        for v in sorted(graph):
            print(f'  {v}: {", ".join(sorted(graph[v]))}; цвет {colors[v]}')
        print('Метрики до:', metrics(before[name]))
        print('Метрики после:', metrics(fn))
    if args.run:
        try:
            values = json.loads(args.args)
            a = execute(before, args.run, values)
            b = execute(after, args.run, values)
            print(f'Результат до: {a}\nРезультат после: {b}')
            return int(a != b)
        except (ValueError, KeyError, IndexError, AssertionError, ArithmeticError, RuntimeError, TypeError) as e:
            print(f'Ошибка выполнения: {e}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
