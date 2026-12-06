import unittest
from main import compile_source


def program(body):
    return 'f(a: int[], n: int) returns r: int {\n' + body + '\n}'


class SemanticTests(unittest.TestCase):
    def good(self, source):
        ast, errors = compile_source(source)
        self.assertEqual(errors, [])
        return ast.to_dict()

    def bad(self, source, *messages):
        _, errors = compile_source(source)
        self.assertTrue(errors)
        for text in messages:
            self.assertTrue(any(text in msg for _, _, msg in errors), errors)
        for line, col, msg in errors:
            self.assertGreaterEqual(line, 1)
            self.assertGreaterEqual(col, 1)
            self.assertTrue(msg)
        return errors

    def test_inference_and_ast(self):
        ast = self.good(program('var x; x = 1; var b = x < n; r = x + 2;'))
        body = ast['functions'][0]['body']['body']
        self.assertEqual(body[0]['type'], 'int')
        self.assertEqual(body[2]['type'], 'bool')
        self.assertEqual(body[3]['value']['type'], 'int')
        self.assertEqual(body[3]['value']['left']['type'], 'int')

    def test_arrays(self):
        ast = self.good(program('a[0] = n; r = a[0];'))
        value = ast['functions'][0]['body']['body'][0]['value']
        self.assertEqual((value['node'], value['type']), ('Store', 'int[]'))
        self.good('f(a: int[][]) returns r: int { a[0][1] = 2; r = a[0][1]; }')

    def test_scopes(self):
        self.good(program('var x: int = 1; { var x: bool = true; assert x; } r = x;'))
        self.bad(program('{ var x = 1; } r = x;'), 'неизвестное имя x')
        self.bad(program('r = x; var x = 1;'), 'неизвестное имя x')

    def test_duplicate(self):
        self.bad(program('var n: int; var x = 1; var x = true;'), 'повторное объявление n', 'повторное объявление x')
        self.bad('f(x: int, x: bool) returns r: int {}', 'повторное объявление x')
        self.bad('f() returns r: int {} f() returns r: int {}', 'повторное объявление функции f')

    def test_calls(self):
        self.good('f() returns r: int { r = g(1); } g(x: int) returns y: int { y = x; }')
        self.bad('g(x: int) returns y: bool {} f() returns r: int { r = g(true); r = g(); r = missing(); r = g(1); }', 'ожидался тип int, получен bool', 'ожидалось аргументов 1', 'неизвестная функция missing')
        self.bad('g() returns (x: int, y: bool) {} f() returns r: int { r = g(); }', 'одно значение')

    def test_types(self):
        self.bad(program('var x: bool = 1; r = true; assert n; a[true] = false; r = n[0];'), 'ожидался тип bool, получен int', 'ожидался тип int, получен bool', 'ожидался массив')
        self.bad(program('r = true + 1; assume 1 and true; r = -false; assert 1 == true;'), 'ожидался тип int', 'ожидался тип bool')

    def test_contracts_and_conditions(self):
        self.good('f(x: int) returns r: int requires x >= 0 ensures r >= x { if (x > 0) r = x; else r = 0; while (false) { assume true; } }')
        self.bad('f() returns r: int requires 1 ensures 2 { if (1) r = 0; while (2) r = 1; }', 'ожидался тип bool')

    def test_inference_errors(self):
        self.bad(program('var x; var y = missing; var z = 1; z = true;'), 'не удалось вывести тип x', 'не удалось вывести тип y', 'ожидался тип int, получен bool')
        self.good(program('var x; x = 1; r = x;'))
        self.bad(program('var x; r = x; x = 1;'), 'тип x еще не выведен')

    def test_position(self):
        errors = self.bad(program('r = missing;'), 'неизвестное имя missing')
        self.assertIn((2, 5, 'неизвестное имя missing'), errors)

    def test_syntax_errors(self):
        self.bad('', 'пустая программа')
        self.bad('f() returns r: int { r = (1; }', 'ожидалось')


if __name__ == '__main__':
    unittest.main()
