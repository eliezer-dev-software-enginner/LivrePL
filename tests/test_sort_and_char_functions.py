"""ASort, IsDigit, IsAlpha, DecodeUTF8 e nativas que recebem argumento @."""

import unittest

from interpreter import AdvPLRuntimeError, run_source


def run_main(body):
    lines = ["Function Main()"] + [f"    {line}" for line in body.splitlines()]
    return run_source("\n".join(lines) + "\n")


class ASortTests(unittest.TestCase):
    def test_sorts_in_place_and_returns_the_array(self):
        self.assertEqual([[1, 2, 3], True], run_main(
            "Local a := {3, 1, 2}, b\nb := ASort(a)\nReturn {a, a == b}"))

    def test_range_and_block(self):
        self.assertEqual([["d", "a", "b", "c"], [3, 2, 1]], run_main(
            "Local a := {'d', 'c', 'b', 'a'}, n := {1, 3, 2}\n"
            "ASort(a, 2, 3)\nASort(n,,, {|x, y| x > y})\nReturn {a, n}"))

    def test_sorts_arrays_of_arrays_by_block(self):
        self.assertEqual(["y", "x"], run_main(
            "Local a := {{2, 'x'}, {1, 'y'}}\nASort(a,,, {|x, y| x[1] < y[1]})\n"
            "Return {a[1][2], a[2][2]}"))

    def test_mixed_types_without_block_is_an_error(self):
        with self.assertRaises(AdvPLRuntimeError):
            run_main("Return ASort({1, 'a'})")


class CharTests(unittest.TestCase):
    def test_isdigit_and_isalpha_look_at_the_first_character(self):
        self.assertEqual([True, False, False, True, False, False], run_main(
            "Return {IsDigit('7a'), IsDigit('a7'), IsDigit(''), IsAlpha('ab'), IsAlpha('1'), IsAlpha('')}"))

    def test_decodeutf8_keeps_the_text(self):
        self.assertEqual("ação", run_main("Return DecodeUTF8('ação')"))


class IIfTests(unittest.TestCase):
    def test_only_the_chosen_branch_is_evaluated(self):
        self.assertEqual(["texto", "novo"], run_main(
            "Local cTxt := 'texto', b := {|u| IIf(PCount() > 0, cTxt := u, cTxt)}, a := {}\n"
            "AAdd(a, Eval(b))\nEval(b, 'novo')\nAAdd(a, cTxt)\n"
            "IIf(.T., Nil, 1 / 0)\nReturn a"))


class ReferenceBuiltinTests(unittest.TestCase):
    def test_only_marked_builtins_accept_references(self):
        self.assertIsNone(run_main("Local o := JsonObject():New()\nFreeObj(@o)\nReturn o"))
        with self.assertRaises(AdvPLRuntimeError):
            run_main("Local c := 'a'\nReturn Upper(@c)")


if __name__ == "__main__":
    unittest.main()
