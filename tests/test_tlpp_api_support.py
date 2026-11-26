import unittest

from interpreter import AdvPLRuntimeError, run_source
from parser import ParseError, parse_source


def run_main(body, *extra):
    lines = ["Function Main()"] + [f"    {line}" for line in body.splitlines()]
    return run_source("\n".join(lines + list(extra)) + "\n")


class TryCatchTests(unittest.TestCase):
    def test_catch_receives_runtime_error_and_finally_runs(self):
        result = run_main(
            "Local oErro := Nil\nLocal aLog := {}\n"
            "Try\n    AAdd(aLog, 'antes')\n    nX := 1 / 0\n    AAdd(aLog, 'depois')\n"
            "Catch oErro\n    AAdd(aLog, 'catch')\n"
            "Finally\n    AAdd(aLog, 'finally')\nEndTry\n"
            "Return {aLog, 'zero' $ Lower(oErro:Description)}"
        )
        self.assertEqual([["antes", "catch", "finally"], True], result)

    def test_catch_receives_thrown_object(self):
        result = run_main(
            "Local oErro := Nil\n"
            "Try\n    UserException('falhou')\nCatch oErro\nEndTry\n"
            "Return oErro:Description"
        )
        self.assertEqual("falhou", result)

    def test_catch_without_variable_and_end_try(self):
        result = run_main(
            "Local nX := 1\nTry\n    nX := 1 / 0\nCatch\n    nX := 2\nEnd Try\nReturn nX"
        )
        self.assertEqual(2, result)

    def test_finally_runs_on_return_and_without_catch_error_propagates(self):
        source = (
            "Function Main()\n    Local aLog := {}\n    Local oErro := Nil\n"
            "    Try\n        Interno(aLog)\n    Catch oErro\n        AAdd(aLog, 'fora')\n    EndTry\n"
            "Return aLog\n"
            "Function Interno(aLog)\n"
            "    Try\n        UserException('x')\n    Finally\n        AAdd(aLog, 'finally')\n    EndTry\n"
            "Return Nil\n"
        )
        self.assertEqual(["finally", "fora"], run_source(source))

    def test_try_requires_catch_or_finally(self):
        with self.assertRaises(ParseError):
            parse_source("Function Main()\n    Try\n        x := 1\n    EndTry\nReturn\n")

    def test_variable_named_try_still_works(self):
        self.assertEqual(3, run_main("Local Try := 3\nReturn Try"))


class AnnotationTests(unittest.TestCase):
    def test_annotations_are_attached_to_function(self):
        program = parse_source(
            '@Post("/api/x")\n@Get(endpoint="/api/x/:id", description="consulta")\n'
            "User Function Rota()\nReturn .T.\n"
        )
        annotations = program.functions[0].annotations
        self.assertEqual(["Post", "Get"], [item.name for item in annotations])
        self.assertEqual(["/api/x"], annotations[0].positional)
        self.assertEqual({"endpoint": "/api/x/:id", "description": "consulta"}, annotations[1].named)

    def test_annotation_ends_previous_function_body(self):
        program = parse_source(
            "Function A()\nReturn 1\n\t@Get(\"/b\")\nFunction B()\nReturn 2\n"
        )
        self.assertEqual(["A", "B"], [function.name for function in program.functions])
        self.assertEqual([], program.functions[0].annotations)

    def test_annotation_must_precede_function(self):
        with self.assertRaises(ParseError):
            parse_source('@Get("/x")\nClass Foo\nEndClass\n')

    def test_annotation_argument_must_be_literal(self):
        with self.assertRaises(ParseError):
            parse_source('@Get(cRota)\nFunction A()\nReturn\n')


class ExpressionAndBlockTests(unittest.TestCase):
    def test_inline_assignment_returns_value(self):
        self.assertEqual([10, 10], run_main(
            "Local nX := 0\nLocal nY := 0\nIf (nX := 10) > 5\n    nY := nX\nEndIf\nReturn {nX, nY}"
        ))

    def test_block_writes_back_to_creator_locals(self):
        result = run_main(
            "Local lOk := .F.\nLocal nX := 1\n"
            "Local bAcao := {|nInc| lOk := .T., nX += nInc, nX}\n"
            "Return {Eval(bAcao, 4), lOk, nX}"
        )
        self.assertEqual([5, True, 5], result)

    def test_block_parameter_does_not_leak(self):
        self.assertEqual("fora", run_main(
            "Local cNome := 'fora'\nLocal bA := {|cNome| cNome := 'dentro'}\n"
            "Eval(bA, 'x')\nReturn cNome"
        ))

    def test_by_reference_argument_inside_block(self):
        source = (
            "Function Main()\n    Local cEtapa := 'inicio'\n    Local bA := {|| Marca(@cEtapa)}\n"
            "    Eval(bA)\nReturn cEtapa\n"
            "Static Function Marca(cEtapa)\n    cEtapa := 'fim'\nReturn Nil\n"
        )
        self.assertEqual("fim", run_source(source))

    def test_break_command_without_parentheses(self):
        self.assertEqual("recover", run_main(
            "Local cRes := 'corpo'\nBegin Sequence\n    Break\n    cRes := 'depois'\n"
            "Recover\n    cRes := 'recover'\nEnd Sequence\nReturn cRes"
        ))

    def test_keyword_as_method_name(self):
        program = parse_source("Function Main()\n    oDlg:End()\n    ::End()\nReturn\n")
        self.assertEqual("END", program.functions[0].body[0].expr.name.upper())

    def test_pcount(self):
        source = (
            "Function Main()\nReturn {Conta(), Conta(1), Conta(1, 2)}\n"
            "Function Conta(a, b)\nReturn PCount()\n"
        )
        self.assertEqual([0, 1, 2], run_source(source))

    def test_encode64_and_decode64(self):
        self.assertEqual(["dXN1YXJpbzpzZW5oYQ==", "usuario:senha"], run_main(
            "Local c := Encode64('usuario:senha')\nReturn {c, Decode64(c)}"
        ))

    def test_begin_transaction_break_jumps_to_end(self):
        self.assertEqual(["antes", "depois do bloco"], run_main(
            "Local aLog := {}\nBegin Transaction\n    AAdd(aLog, 'antes')\n    Break\n"
            "    AAdd(aLog, 'nao roda')\nEnd Transaction\nAAdd(aLog, 'depois do bloco')\nReturn aLog"
        ))

    def test_transaction_hooks_and_error(self):
        source = ("Function Main()\n    Begin Transaction\n        x := 1 / 0\n    End Transaction\n"
                  "Return Nil\n")
        program = parse_source(source)
        from interpreter import Interpreter
        calls = []

        class Hooked(Interpreter):
            def begin_transaction(self):
                calls.append("begin")

            def end_transaction(self):
                calls.append("end")

            def abort_transaction(self):
                calls.append("abort")

        with self.assertRaises(Exception):
            Hooked(program).run("Main")
        self.assertEqual(["begin", "abort"], calls)

    def test_strtokarr_follows_tdn_example(self):
        self.assertEqual([["A"], ["B"], [], ["A", "B"], ["A", "B"], ["A", "B", "C"]], run_main(
            "Return {StrTokArr('A,', ','), StrTokArr(',B', ','), StrTokArr(',', ','), "
            "StrTokArr('A,,B', ','), StrTokArr('A,,,B', ','), StrTokArr('A,B-C', ',-')}"
        ))

    def test_caret_is_power(self):
        self.assertEqual([1000, 512, True], run_main(
            "Local n := 3\nReturn {10 ^ n, 2 ^ 3 ^ 2, 2 ** 3 == 2 ^ 3}"
        ))

    def test_sha256_hex_and_raw(self):
        # Exemplo do TDN: sha256sum de "0123456789abcdefghijklmnopqrstuvxz".
        result = run_main(
            "Local c := '0123456789abcdefghijklmnopqrstuvxz'\n"
            "Return {SHA256(c), SHA256(c, 2), Len(SHA256(c, 1))}"
        )
        expected = "f56673ef5ce7798129ed88486ac6f6d864c60b46540b4adf3199d7fdb70fb9aa"
        self.assertEqual([expected, expected, 32], result)


class JsonObjectTests(unittest.TestCase):
    def test_build_and_serialize(self):
        result = run_main(
            "Local oJ := JsonObject():New()\nLocal oSub := JsonObject():New()\n"
            "oSub['ok'] := .T.\noJ['nome'] := 'Ana'\noJ['itens'] := {1, 2.5, Nil}\n"
            "oJ['sub'] := oSub\noJ['sub']['n'] := 3\n"
            "Return {ValType(oJ), oJ:ToJson(), oJ['ausente'], oJ:GetNames()}"
        )
        self.assertEqual(
            ["J", '{"nome":"Ana","itens":[1,2.5,null],"sub":{"ok":true,"n":3}}', None,
             ["nome", "itens", "sub"]],
            result,
        )

    def test_from_json_success_and_types(self):
        result = run_main(
            "Local oJ := JsonObject():New()\n"
            "Local xRet := oJ:FromJson('{\"a\": [1, {\"b\": \"x\"}], \"c\": null, \"d\": false}')\n"
            "Return {ValType(xRet), ValType(oJ['a']), ValType(oJ['a'][2]), oJ['a'][2]['b'], "
            "oJ:HasProperty('c'), ValType(oJ['c']), oJ['d']}"
        )
        self.assertEqual(["U", "A", "J", "x", True, "U", False], result)

    def test_from_json_errors_return_text(self):
        result = run_main(
            "Local oJ := JsonObject():New()\n"
            "Return {ValType(oJ:FromJson('{x')), ValType(oJ:FromJson('[1]'))}"
        )
        self.assertEqual(["C", "C"], result)

    def test_keys_are_case_sensitive_and_del_name(self):
        result = run_main(
            "Local oJ := JsonObject():New()\noJ['Nome'] := 'A'\n"
            "Return {oJ['nome'], oJ:DelName('Nome'), oJ:HasProperty('Nome')}"
        )
        self.assertEqual([None, True, False], result)

    def test_get_json_text_and_value(self):
        result = run_main(
            "Local oJ := JsonObject():New()\nLocal xVal := Nil\nLocal cTipo := ''\n"
            "Local lAchou := .F.\n"
            "oJ:FromJson('{\"n\": 5, \"t\": \"x\"}')\n"
            "lAchou := oJ:GetJsonValue('n', @xVal, @cTipo)\n"
            "Return {oJ:GetJsonText('t'), oJ:GetJsonText('n'), oJ:GetJsonText('z'), lAchou, xVal, cTipo}"
        )
        self.assertEqual(["x", "5", "null", True, 5, "N"], result)

    def test_date_is_not_serialized_silently(self):
        with self.assertRaises(AdvPLRuntimeError):
            run_main("Local oJ := JsonObject():New()\noJ['d'] := Date()\nReturn oJ:ToJson()")


if __name__ == "__main__":
    unittest.main()
