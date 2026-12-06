import unittest
from main import compile_source
from ir import generate, Function, Instr
from optimize import cfg, optimize, interference, metrics
from runtime import execute


def build(source):
    ast, errors = compile_source(source)
    assert not errors, errors
    before = generate(ast)
    return before, {n: optimize(f) for n, f in before.items()}


class IRTests(unittest.TestCase):
    def compare(self, source, name, inputs):
        before, after = build(source)
        for args, expected in inputs:
            self.assertEqual(execute(before, name, args), expected)
            self.assertEqual(execute(after, name, args), expected)
        for fn in after.values():
            graph, colors = interference(fn)
            for v, neighbors in graph.items():
                for w in neighbors:
                    self.assertNotEqual(colors[v], colors[w])
                    self.assertIn(v, graph[w])
        return before[name], after[name]

    def test_constants(self):
        a, b = self.compare('f() returns r: int { var x = 2 + 3 * 4; r = x + 0; }', 'f', [([], 14)])
        self.assertLess(metrics(b)['instructions'], metrics(a)['instructions'])
        self.assertEqual(b.code[-1].args, (14,))

    def test_branch(self):
        a, b = self.compare('f(x: int) returns r: int { if (x > 0) { r = x; } else { r = 0 - x; } }', 'f', [([4], 4), ([-3], 3), ([0], 0)])
        self.assertTrue(any(len(block.succ) == 2 for block in cfg(b.code)))

    def test_loop(self):
        a, b = self.compare('f(n: int) returns r: int { var i = 0; r = 0; while (i < n) { r = r + i; i = i + 1; } }', 'f', [([0], 0), ([5], 10), ([10], 45)])
        self.assertTrue(any(j <= i for i, block in enumerate(cfg(b.code)) for j in block.succ))

    def test_call_array(self):
        self.compare('inc(x: int) returns r: int { r = x + 1; } f(a: int[]) returns r: int { a[0] = inc(a[0]); r = a[0]; }', 'f', [([[4, 8]], 5)])

    def test_shadow(self):
        self.compare('f(x: int) returns r: int { { var x = 3; r = x; } r = r + x; }', 'f', [([8], 11)])

    def test_flags(self):
        a, b = build('f() returns r: int { r = 2 + 3; }')
        self.assertEqual(optimize(a['f'], False, False, False).code, a['f'].code)

    def test_dce(self):
        fn = Function('f', [], {'%t1':'int', '%t2':'int'}, [Instr('+','%t1',(2,3)), Instr('*','%t2',('%t1',4)), Instr('ret',args=(0,))])
        self.assertEqual(optimize(fn, False, False, True).code, [Instr('ret',args=(0,))])

    def test_algebra(self):
        a,b = build('f(x: int) returns r: int { r = x * 1 + 0; }')
        self.assertFalse(any(i.op in ('*','+') for i in b['f'].code))
        self.assertEqual(execute(b,'f',[7]),7)

    def test_trap(self):
        a,b = build('f() returns r: int { var x = 1 / 0; r = 1; }')
        for p in (a,b):
            with self.assertRaises(ZeroDivisionError):
                execute(p,'f',[])

    def test_contract(self):
        a,b = build('f(x: int) returns r: int requires x >= 0 ensures r >= 0 { r = x; }')
        for p in (a,b):
            self.assertEqual(execute(p,'f',[2]),2)
            with self.assertRaises(AssertionError):
                execute(p,'f',[-1])

    def test_negative(self):
        _, errors = compile_source('f() returns r: int { r = true; }')
        self.assertTrue(errors)

    def test_multiple_returns(self):
        self.compare('f(x: int) returns (a: int, b: int) { a = x; b = x + 1; }','f',[([3],(3,4))])


if __name__ == '__main__':
    unittest.main()
