"""Проверка имен и типов в AST из HW2."""
ERROR = '<error>'


def unify(a, b):
    # Для конкретных типов унификация сводится к равенству.
    if ERROR in (a, b):
        return ERROR
    return a if a == b else None


class Semantic:
    def __init__(self):
        self.functions = {}
        self.scopes = []
        self.errors = []
        self.pending = []

    def error(self, node, message):
        self.errors.append((node.line, node.col, message))

    def check(self, node, actual, expected):
        if unify(actual, expected) is None:
            self.error(node, f'ожидался тип {expected}, получен {actual}')
            return False
        return ERROR not in (actual, expected)

    def lookup(self, name):
        for scope in reversed(self.scopes):
            if name in scope:
                return scope
        return None

    def declare(self, node, name):
        if name in self.scopes[-1]:
            self.error(node, f'повторное объявление {name}')
        else:
            self.scopes[-1][name] = node

    def run(self, ast):
        # Сначала собираем сигнатуры, затем проверяем тела.
        for fn in ast.fields['functions']:
            f = fn.fields
            name = f['name']
            signature = ([p.fields['type'] for p in f['params']],
                         [p.fields['type'] for p in f['returns']])
            if name in self.functions:
                self.error(fn, f'повторное объявление функции {name}')
            else:
                self.functions[name] = signature
        for fn in ast.fields['functions']:
            f = fn.fields
            self.scopes = [{}]
            for p in f['params'] + f['returns']:
                self.declare(p, p.fields["name"])
            for key in ('requires', 'ensures'):
                if f[key] is not None:
                    self.condition(f[key])
            # Верхний блок функции разделяет область с параметрами.
            for stmt in f['body'].fields['body']:
                self.statement(stmt)
        for decl in self.pending:
            if decl.fields['type'] is None:
                self.error(decl, f"не удалось вывести тип {decl.fields['name']}")
        return sorted(set(self.errors))

    def condition(self, node):
        self.check(node, self.expr(node), 'bool')

    def nested(self, node):
        self.scopes.append({})
        if node.kind == 'Block':
            for stmt in node.fields['body']:
                self.statement(stmt)
        else:
            self.statement(node)
        self.scopes.pop()

    def statement(self, node):
        f = node.fields
        k = node.kind
        if k == 'Block':
            self.nested(node)
        elif k in ('If', 'While'):
            self.condition(f['cond'])
            if k == 'While':
                self.nested(f['body'])
            else:
                self.nested(f['then'])
                if f['orelse'] is not None:
                    self.nested(f['orelse'])
        elif k in ('Assert', 'Assume'):
            self.condition(f['cond'])
        elif k == 'VarDecl':
            typ = f['type']
            if f['init'] is not None:
                actual = self.expr(f['init'])
                if typ is None:
                    typ = actual if actual != ERROR else None
                else:
                    self.check(node, actual, typ)
            self.declare(node, f["name"])
            f['type'] = typ
            if typ is None:
                self.pending.append(node)
        elif k == 'Assign':
            actual = self.expr(f['value'])
            name = f['target']
            scope = self.lookup(name)
            if scope is None:
                self.error(node, f'неизвестное имя {name}')
            else:
                decl = scope[name].fields
                if decl['type'] is None:
                    if actual != ERROR:
                        decl['type'] = actual
                else:
                    self.check(node, actual, decl['type'])
            f['target_type'] = (scope[name].fields['type'] or ERROR) if scope is not None else ERROR


    def expr(self, node):
        f = node.fields
        k = node.kind
        typ = ERROR
        if k == 'Num':
            typ = 'int'
        elif k == 'Bool':
            typ = 'bool'
        elif k == 'Var':
            name = f['name']
            scope = self.lookup(name)
            if scope is None:
                self.error(node, f'неизвестное имя {name}')
            elif scope[name].fields['type'] is None:
                self.error(node, f'тип {name} еще не выведен')
            else:
                typ = scope[name].fields['type']
        elif k == 'UnOp':
            expected = 'bool' if f['op'] == 'not' else 'int'
            if self.check(node, self.expr(f['operand']), expected):
                typ = expected
        elif k == 'BinOp':
            a, b = self.expr(f['left']), self.expr(f['right'])
            op = f['op']
            if op in ('==', '!='):
                if self.check(node, b, a):
                    typ = 'bool'
            else:
                expected = 'bool' if op in ('and', 'or') else 'int'
                ok1 = self.check(f['left'], a, expected)
                ok2 = self.check(f['right'], b, expected)
                if ok1 and ok2:
                    typ = 'bool' if op in ('and', 'or', '<', '>', '<=', '>=') else 'int'
        elif k in ('Index', 'Store'):
            array = self.expr(f['array'])
            index = self.expr(f['index'])
            ok = self.check(f['index'], index, 'int')
            value = self.expr(f['value']) if k == 'Store' else None
            if array != ERROR and not array.endswith('[]'):
                self.error(node, f'ожидался массив, получен {array}')
            elif array != ERROR:
                if k == 'Store':
                    valid = self.check(f['value'], value, array[:-2])
                    if ok and valid:
                        typ = array
                elif ok:
                    typ = array[:-2]
        elif k == 'Call':
            args = [self.expr(arg) for arg in f['args']]
            name = f['name']
            if self.lookup(name) is not None or name not in self.functions:
                self.error(node, f'неизвестная функция {name}')
            else:
                params, returns = self.functions[name]
                ok = len(args) == len(params)
                if not ok:
                    self.error(node, f'{name}: ожидалось аргументов {len(params)}, получено {len(args)}')
                for arg, actual, expected in zip(f['args'], args, params):
                    ok = self.check(arg, actual, expected) and ok
                if len(returns) != 1:
                    self.error(node, 'в выражении функция должна возвращать одно значение')
                elif ok:
                    typ = returns[0]
        f['type'] = typ
        return typ


def analyze(ast):
    return Semantic().run(ast)
