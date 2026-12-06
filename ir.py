"""Трехадресный код. Переменные — строки, константы — int/bool."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Instr:
    op: str
    dst: str = ''
    args: tuple = ()
    target: str = ''

    def __str__(self):
        args = ', '.join(map(str, self.args))
        return (self.dst + ' = ' if self.dst else '') + self.op + (' ' + self.target if self.target else '') + (' ' + args if args else '')


class Generator:
    def __init__(self):
        self.code = []
        self.types = {}
        self.scopes = [{}]
        self.counter = 0
        self.labels = 0

    def emit(self, op, dst='', args=(), target=''):
        self.code.append(Instr(op, dst, tuple(args), target))
        return dst

    def slot(self, prefix, typ):
        self.counter += 1
        name = f'{prefix}{self.counter}'
        self.types[name] = typ
        return name

    def declare(self, f):
        name = self.slot(f['name'] + '@', f['type'])
        self.scopes[-1][f['name']] = name
        return name

    def lookup(self, name):
        return next(s[name] for s in reversed(self.scopes) if name in s)

    def label(self):
        self.labels += 1
        return f'L{self.labels}'

    def expr(self, node):
        f, k = node.fields, node.kind
        if k in ('Num', 'Bool'):
            return f['value']
        if k == 'Var':
            # Снимок значения: последующие вычисления не меняют операнд.
            return self.emit('mov', self.slot('%t', f['type']), (self.lookup(f['name']),))
        if k == 'BinOp':
            op, args, target = f['op'], (self.expr(f['left']), self.expr(f['right'])), ''
        elif k == 'UnOp':
            op, args, target = 'neg' if f['op'] == '-' else 'not', (self.expr(f['operand']),), ''
        elif k == 'Call':
            op, args, target = 'call', tuple(self.expr(a) for a in f['args']), f['name']
        elif k in ('Index', 'Store'):
            op, target = k.lower(), ''
            args = (self.expr(f['array']), self.expr(f['index']))
            if k == 'Store':
                args += (self.expr(f['value']),)
        else:
            raise ValueError(k)
        return self.emit(op, self.slot('%t', f['type']), args, target)

    def nested(self, node):
        self.scopes.append({})
        self.statement(node, root=True)
        self.scopes.pop()

    def statement(self, node, root=False):
        f, k = node.fields, node.kind
        if k == 'Block':
            if not root:
                self.nested(node)
            else:
                for s in f['body']:
                    self.statement(s)
        elif k == 'VarDecl':
            value = self.expr(f['init']) if f['init'] is not None else None
            dst = self.declare(f)
            self.emit('undef' if value is None else 'mov', dst, () if value is None else (value,))
        elif k == 'Assign':
            self.emit('mov', self.lookup(f['target']), (self.expr(f['value']),))
        elif k == 'If':
            other, end = self.label(), self.label()
            self.emit('jz', args=(self.expr(f['cond']),), target=other)
            self.nested(f['then'])
            self.emit('jmp', target=end)
            self.emit('label', target=other)
            if f['orelse'] is not None:
                self.nested(f['orelse'])
            self.emit('label', target=end)
        elif k == 'While':
            start, end = self.label(), self.label()
            self.emit('label', target=start)
            self.emit('jz', args=(self.expr(f['cond']),), target=end)
            self.nested(f['body'])
            self.emit('jmp', target=start)
            self.emit('label', target=end)
        elif k in ('Assert', 'Assume'):
            self.emit(k.lower(), args=(self.expr(f['cond']),))
        else:
            raise ValueError(k)

    def function(self, node):
        f = node.fields
        params = [self.declare(p.fields) for p in f['params']]
        returns = [self.declare(p.fields) for p in f['returns']]
        for r in returns:
            self.emit('undef', r)
        if f['requires'] is not None:
            self.emit('assert', args=(self.expr(f['requires']),))
        self.statement(f['body'], root=True)
        if f['ensures'] is not None:
            self.emit('assert', args=(self.expr(f['ensures']),))
        self.emit('ret', args=returns)
        return Function(f['name'], params, self.types, self.code)


@dataclass
class Function:
    name: str
    params: list
    types: dict
    code: list


def generate(ast):
    return {f.fields['name']: Generator().function(f) for f in ast.fields['functions']}
