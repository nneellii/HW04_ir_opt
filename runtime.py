"""Мини-интерпретатор IR для проверки оптимизаций."""
from optimize import OPS


def execute(program, name, args, limit=100000):
    budget = [limit]

    def run(name, args):
        fn = program[name]
        if len(args) != len(fn.params):
            raise ValueError('неверное число аргументов')
        env = dict(zip(fn.params, args))
        labels = {ins.target: i for i, ins in enumerate(fn.code) if ins.op == 'label'}
        pc = 0
        while pc < len(fn.code):
            budget[0] -= 1
            if budget[0] < 0:
                raise RuntimeError('лимит инструкций')
            ins = fn.code[pc]
            pc += 1
            op = ins.op
            a = [env[x] if isinstance(x, str) else x for x in ins.args]
            if op == 'label':
                continue
            if op == 'undef':
                env.pop(ins.dst, None)
                continue
            if op == 'jmp' or (op == 'jz' and not a[0]):
                pc = labels[ins.target]
            elif op == 'jz':
                pass
            elif op == 'ret':
                return a[0] if len(a) == 1 else tuple(a)
            elif op in ('assert', 'assume'):
                if not a[0]:
                    raise AssertionError(op)
            elif op == 'mov':
                env[ins.dst] = a[0]
            elif op in OPS:
                env[ins.dst] = OPS[op](*a)
            elif op == 'call':
                env[ins.dst] = run(ins.target, a)
            elif op in ('index', 'store'):
                array, index = a[:2]
                if not 0 <= index < len(array):
                    raise IndexError(index)
                if op == 'index':
                    env[ins.dst] = array[index]
                else:
                    copy = list(array)
                    copy[index] = a[2]
                    env[ins.dst] = copy
            else:
                raise ValueError(op)
        raise RuntimeError('нет ret')

    return run(name, args)
