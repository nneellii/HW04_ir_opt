"""CFG, локальные оптимизации, живость и жадная раскраска."""
from dataclasses import dataclass, replace
from ir import Instr


@dataclass
class Block:
    code: list
    succ: list


def cfg(code):
    blocks = []
    for ins in code:
        if not blocks or not blocks[-1].code or ins.op == 'label' or blocks[-1].code[-1].op in ('jmp', 'jz', 'ret'):
            blocks.append(Block([], []))
        blocks[-1].code.append(ins)
    labels = {b.code[0].target: i for i, b in enumerate(blocks) if b.code[0].op == 'label'}
    for i, b in enumerate(blocks):
        last = b.code[-1]
        if last.op in ('jmp', 'jz'):
            b.succ.append(labels[last.target])
        if last.op not in ('jmp', 'ret') and i + 1 < len(blocks) and i + 1 not in b.succ:
            b.succ.append(i + 1)
    return blocks


def uses(ins):
    return {a for a in ins.args if isinstance(a, str)}


def defs(ins):
    return {ins.dst} if ins.dst else set()


def liveness(blocks):
    live_in = [set() for _ in blocks]
    live_out = [set() for _ in blocks]
    changed = True
    while changed:
        changed = False
        for i in reversed(range(len(blocks))):
            out = set().union(*(live_in[j] for j in blocks[i].succ))
            live = out.copy()
            for ins in reversed(blocks[i].code):
                live = uses(ins) | (live - defs(ins))
            if live != live_in[i] or out != live_out[i]:
                live_in[i], live_out[i] = live, out
                changed = True
    return live_in, live_out


def divide(a, b):
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


OPS = {'+': lambda a,b: a+b, '-': lambda a,b: a-b, '*': lambda a,b: a*b,
       '/': divide, '%': lambda a,b: a-divide(a,b)*b,
       'neg': lambda a: -a, 'not': lambda a: not a,
       'and': lambda a,b: a and b, 'or': lambda a,b: a or b,
       '==': lambda a,b: a==b, '!=': lambda a,b: a!=b,
       '<': lambda a,b: a<b, '<=': lambda a,b: a<=b,
       '>': lambda a,b: a>b, '>=': lambda a,b: a>=b}


def simplify(ins, constants, algebra):
    a = ins.args
    if constants and ins.op in OPS and all(not isinstance(x, str) for x in a):
        try:
            return Instr('mov', ins.dst, (OPS[ins.op](*a),))
        except ZeroDivisionError:
            pass
    if algebra and len(a) == 2:
        x, y = a
        if (ins.op in ('+', '-') and type(y) is int and y == 0) or (ins.op in ('*', '/') and type(y) is int and y == 1):
            return Instr('mov', ins.dst, (x,))
        if (ins.op == '+' and type(x) is int and x == 0) or (ins.op == '*' and type(x) is int and x == 1):
            return Instr('mov', ins.dst, (y,))
    return ins


def optimize(fn, constants=True, algebra=True, dce=True):
    blocks = cfg(fn.code)
    for b in blocks:
        known = {}
        for i, ins in enumerate(b.code):
            if constants:
                ins = replace(ins, args=tuple(known.get(a, a) for a in ins.args))
            ins = simplify(ins, constants, algebra)
            known.pop(ins.dst, None)
            if ins.op == 'mov' and not isinstance(ins.args[0], str):
                known[ins.dst] = ins.args[0]
            b.code[i] = ins
    if dce:
        # Только временные и безопасные операции; вызовы и ошибки не удаляем.
        pure = (set(OPS) - {'/', '%'}) | {'mov'}
        while True:
            _, out = liveness(blocks)
            removed = False
            for i, b in enumerate(blocks):
                live = out[i].copy()
                kept = []
                for ins in reversed(b.code):
                    # Чтение потенциально неинициализированной локальной может упасть.
                    safe = all(not isinstance(a, str) or a.startswith('%t') for a in ins.args)
                    if ins.dst.startswith('%t') and ins.dst not in live and ins.op in pure and safe:
                        removed = True
                        continue
                    kept.append(ins)
                    live = uses(ins) | (live - defs(ins))
                b.code = list(reversed(kept))
            if not removed:
                break
    return replace(fn, code=[ins for b in blocks for ins in b.code])


def interference(fn):
    blocks = cfg(fn.code)
    _, out = liveness(blocks)
    graph = {v: set() for ins in fn.code for v in uses(ins) | defs(ins) if v.startswith('%t')}
    def clique(live):
        temps = live & graph.keys()
        for v in temps:
            graph[v].update(temps - {v})
    for i, b in enumerate(blocks):
        live = out[i].copy()
        clique(live)
        for ins in reversed(b.code):
            clique(live | defs(ins))
            live = uses(ins) | (live - defs(ins))
            clique(live)
    colors = {}
    for v in sorted(graph, key=lambda v: (-len(graph[v]), v)):
        occupied = {colors[w] for w in graph[v] if w in colors}
        color = 0
        while color in occupied:
            color += 1
        colors[v] = color
    return graph, colors


def metrics(fn):
    graph, colors = interference(fn)
    return {'instructions': sum(i.op != 'label' for i in fn.code), 'temporaries': len(graph), 'colors': len(set(colors.values()))}
