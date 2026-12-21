"""Sintaxe comum em fontes Protheus reais (importador NFCom, IRRF): STATIC de arquivo,
comentario no #define, linhas preservadas pelo pre-processador, ++/-- como comando e
TryException do TRYEXCEPTION.CH."""

import tempfile
import unittest
from pathlib import Path

from interpreter import AdvPLRuntimeError, Interpreter, run_source
from main import run_file
from parser import ParseError, parse_source
from preprocessor import preprocess


def run(source, entry="MAIN"):
    return Interpreter(parse_source(preprocess(source))).run(entry)


class DefineCommentTests(unittest.TestCase):
    def test_trailing_comments_are_not_part_of_the_value(self):
        source = (
            '#DEFINE ST_OK    1  // XML gravado\n'
            '#define ST_ERRO  3  /* com erro */\n'
            '#define URL "http://x//y"  // a barra dupla da string fica\n'
            "Function Main()\n"
            "    Local a := {10, 20, 30}\n"
            "Return {a[ST_OK] + a[ST_ERRO], URL}\n"
        )
        self.assertEqual([40, "http://x//y"], run(source))

    def test_value_with_backslash_is_replaced_literally(self):
        source = '#define PASTA "\\spool\\nfcom\\"\nFunction Main()\nReturn PASTA\n'
        self.assertEqual("\\spool\\nfcom\\", run(source))

    def test_directives_keep_the_original_line_numbers(self):
        source = (
            '#Include "TOTVS.CH"\n#define A 1\n#define B 2\n'
            "Function Main()\n    Local n := 0\n    n := A / n\nReturn\n"
        )
        with self.assertRaises(AdvPLRuntimeError) as ctx:
            run(source)
        self.assertEqual(6, ctx.exception.line)


class FileStaticTests(unittest.TestCase):
    def test_file_static_is_shared_by_the_functions_and_persists(self):
        source = (
            "Static nConta := 10\n"
            "Static aCache := Nil, cNome\n"
            "Function Main()\n"
            "    Soma()\n    Soma()\n"
            "Return {nConta, aCache, cNome}\n"
            "Static Function Soma()\n"
            "    nConta += 1\n"
            "    If aCache == Nil\n        aCache := {}\n    EndIf\n"
            "    AAdd(aCache, nConta)\n"
            "Return\n"
        )
        self.assertEqual([12, [11, 12], None], run(source))

    def test_static_after_a_function_still_belongs_to_that_function(self):
        source = (
            "Function Main()\n    Conta()\nReturn Conta()\n"
            "Function Conta()\n    Static nVez := 0\n    nVez += 1\nReturn nVez\n"
            "Function Outra()\nReturn nVez\n"
        )
        self.assertEqual(2, run(source))
        with self.assertRaises(AdvPLRuntimeError):
            run(source, "OUTRA")

    def test_file_static_can_be_passed_by_reference(self):
        source = (
            "Static nTotal := 1\n"
            "Function Main()\n    Dobra(@nTotal)\nReturn nTotal\n"
            "Function Dobra(n)\n    n := n * 2\nReturn\n"
        )
        self.assertEqual(2, run(source))

    def test_file_static_is_private_to_its_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            main = root / "main.prw"
            main.write_text(
                "//usePrw('aux.prw')\nStatic cDono := 'main'\n"
                "Function Main()\nReturn {cDono, U_Aux()}\n", encoding="utf-8")
            (root / "aux.prw").write_text(
                "Static cDono := 'aux'\nUser Function Aux()\nReturn cDono\n", encoding="utf-8")
            self.assertEqual(["main", "aux"], run_file(main))

            (root / "aux.prw").write_text(
                "User Function Aux()\nReturn cDono\n", encoding="utf-8")
            with self.assertRaises(AdvPLRuntimeError):
                run_file(main)


class IncrementTests(unittest.TestCase):
    def test_postfix_and_prefix_as_statements(self):
        source = (
            "Function Main()\n"
            "    Local n := 1\n    Local a := {0, 0, 0}\n    Local nI := 2\n"
            "    n++\n    ++n\n    n--\n"
            "    a[nI]++\n    a[nI]++\n    --a[1]\n"
            "Return {n, a}\n"
        )
        self.assertEqual([2, [-1, 2, 0]], run(source))

    def test_increment_inside_an_expression_is_still_rejected(self):
        with self.assertRaises(ParseError):
            parse_source("Function Main()\n    Local n := 1, x\n    x := n++\nReturn x\n")


class TryExceptionTests(unittest.TestCase):
    def test_catch_using_receives_the_runtime_error(self):
        source = (
            '#Include "TRYEXCEPTION.CH"\n'
            "Function Main()\n"
            "    Local oException, aLog := {}\n"
            "    TryException\n"
            "        AAdd(aLog, 'antes')\n        n := 1 / 0\n        AAdd(aLog, 'depois')\n"
            "    CatchException Using oException\n"
            "        AAdd(aLog, 'erro')\n"
            "    EndException\n"
            "Return {aLog, 'zero' $ Lower(oException:Description)}\n"
        )
        self.assertEqual([["antes", "erro"], True], run(source))

    def test_user_exception_and_spaced_keywords(self):
        source = (
            "Function Main()\n"
            "    Local oErro\n"
            "    Try Exception\n        UserException('falhou')\n"
            "    Catch Exception Using oErro\n"
            "    End Try\n"
            "Return oErro:Description\n"
        )
        self.assertEqual("falhou", run_source(source))

    def test_without_catch_the_error_is_discarded(self):
        source = (
            "Function Main()\n"
            "    Local nX := 1\n"
            "    TryException\n        nX := 2\n        nX := nX / 0\n"
            "    EndException NoDelStackError\n"
            "Return nX\n"
        )
        self.assertEqual(2, run_source(source))

    def test_nested_blocks_and_tlpp_endtry_still_works(self):
        source = (
            "Function Main()\n"
            "    Local aLog := {}, oFora, oDentro\n"
            "    TryException\n"
            "        TryException\n            UserException('dentro')\n"
            "        CatchException Using oDentro\n            AAdd(aLog, oDentro:Description)\n"
            "        EndException\n"
            "        UserException('fora')\n"
            "    CatchException Using oFora\n        AAdd(aLog, oFora:Description)\n"
            "    EndException\n"
            "    Try\n        UserException('tlpp')\n    Catch oFora\n        AAdd(aLog, oFora:Description)\n    EndTry\n"
            "Return aLog\n"
        )
        self.assertEqual(["dentro", "fora", "tlpp"], run_source(source))

    def test_missing_end_is_a_parse_error(self):
        with self.assertRaises(ParseError):
            parse_source("Function Main()\n    TryException\n        x := 1\nReturn\n")


if __name__ == "__main__":
    unittest.main()
