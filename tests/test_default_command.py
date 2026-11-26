import unittest

from interpreter import run_source
from parser import If, parse_source


class DefaultCommandTests(unittest.TestCase):
    def test_default_fills_only_missing_parameter(self):
        source = (
            "Function Main()\nReturn {Valor(), Valor(7), Valor(0)}\n"
            "Function Valor(nValor)\n"
            "    Local nX := 1\n"
            "    Default nValor := 5\n"
            "Return nValor\n"
        )
        self.assertEqual([5, 7, 0], run_source(source))

    def test_default_with_several_variables(self):
        source = (
            "Function Main()\nReturn Juntar(, 'B')\n"
            "Function Juntar(cA, cB, aLista)\n"
            "    Default cA := 'a', cB := 'b', aLista := {}\n"
            "Return {cA, cB, Len(aLista)}\n"
        )
        self.assertEqual(["a", "B", 0], run_source(source))

    def test_default_value_is_evaluated_only_when_missing(self):
        source = (
            "Function Main()\nReturn Valor(3)\n"
            "Function Valor(nValor)\n"
            "    Default nValor := 1 / 0\n"
            "Return nValor\n"
        )
        self.assertEqual(3, run_source(source))

    def test_keyword_is_case_insensitive(self):
        source = "Function Main()\nReturn Valor()\nFunction Valor(c)\n    DEFAULT c := 'x'\nReturn c\n"
        self.assertEqual("x", run_source(source))

    def test_variable_named_default_is_still_an_assignment(self):
        source = "Function Main()\n    Local Default := 1\n    Default := Default + 1\nReturn Default\n"
        self.assertEqual(2, run_source(source))

    def test_default_expands_to_if_with_line(self):
        program = parse_source("Function Main(a)\n    Default a := 1\nReturn a\n")
        stmt = program.functions[0].body[0]
        self.assertIsInstance(stmt, If)
        self.assertEqual(2, stmt.line)


if __name__ == "__main__":
    unittest.main()
