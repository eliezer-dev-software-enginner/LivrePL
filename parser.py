# parser.py
# Etapa 2 + correção de STATIC (etapa 3) + Etapa 4 do interpretador AdvPL:
# parser recursivo descendente -> AST
#
# A correção da etapa 3 desambigua "STATIC FUNCTION Foo()" (nova função) de
# "STATIC nVez := 0" (variável estática) via is_function_start/parse_function_body.
# A etapa 4 adiciona DO CASE, BEGIN SEQUENCE, code blocks e CLASS/METHOD.

if __package__:
    from .lexer import Lexer, TokenType
else:
    from lexer import Lexer, TokenType


class ParseError(Exception):
    pass


# ---------- Nós da AST ----------

class Program:
    def __init__(self, functions, classes=None, methods=None, file_statics=None):
        self.functions = functions
        self.classes = classes or []
        self.methods = methods or []
        # STATIC declarado antes da primeira funcao: visivel em todo o fonte
        self.file_statics = file_statics or []

class FunctionDecl:
    def __init__(self, name, params, body, kind="FUNCTION", annotations=None):
        self.name = name
        self.params = params
        self.body = body
        self.kind = kind
        self.annotations = annotations or []

class Annotation:
    """Anotacao TLPP antes de uma funcao, como @Post("/rota") ou
    @Get(endpoint="/rota", description="..."). Os argumentos sao literais."""
    def __init__(self, name, positional, named, line=None):
        self.name = name
        self.positional = positional
        self.named = named
        self.line = line

class VarDecl:
    def __init__(self, kind, name, expr):
        self.kind = kind   # LOCAL, PRIVATE, PUBLIC, STATIC
        self.name = name
        self.expr = expr

class Assign:
    def __init__(self, target, op, expr):
        self.target = target  # Identifier, Index ou MemberAccess
        self.op = op          # ':=', '+=', '-='
        self.expr = expr

class If:
    def __init__(self, branches, else_body):
        self.branches = branches      # lista de (cond, body)
        self.else_body = else_body

class ForLoop:
    def __init__(self, var, start, end, step, body):
        self.var = var
        self.start = start
        self.end = end
        self.step = step
        self.body = body

class WhileLoop:
    def __init__(self, cond, body):
        self.cond = cond
        self.body = body

class Return:
    def __init__(self, expr):
        self.expr = expr

class PrintStmt:
    def __init__(self, exprs, newline):
        self.exprs = exprs
        self.newline = newline  # True para '?', False para '??'

class LoopStmt:
    pass

class ExitStmt:
    pass

class ExprStmt:
    def __init__(self, expr):
        self.expr = expr

# --- nós da etapa 4 ---

class CaseStmt:
    def __init__(self, branches, otherwise_body):
        self.branches = branches            # lista de (cond, body)
        self.otherwise_body = otherwise_body

class SequenceStmt:
    def __init__(self, body, recover_var, recover_body):
        self.body = body
        self.recover_var = recover_var  # nome em RECOVER USING x, ou None
        self.recover_body = recover_body

class TransactionStmt:
    """BEGIN TRANSACTION ... END TRANSACTION. No AdvPL o comando vira BeginTran() +
    BEGIN SEQUENCE ... END SEQUENCE + EndTran(): BREAK salta para o fim do bloco."""
    def __init__(self, body):
        self.body = body

class TryStmt:
    def __init__(self, body, catch_var, catch_body, finally_body):
        self.body = body
        self.catch_var = catch_var        # nome em CATCH oErro, ou None
        self.catch_body = catch_body      # None quando nao ha CATCH
        self.finally_body = finally_body  # None quando nao ha FINALLY

class AssignExpr:
    """Atribuicao usada como expressao: If (n := Calc()) > 0, {|| lOk := F()}."""
    def __init__(self, target, op, expr):
        self.target = target
        self.op = op
        self.expr = expr

class ExprList:
    """Corpo de code block com varias expressoes separadas por virgula."""
    def __init__(self, exprs):
        self.exprs = exprs

class BlockLiteral:
    def __init__(self, params, body):
        self.params = params  # lista de nomes
        self.body = body      # única expressão (escopo v1)

class MemberAccess:
    def __init__(self, target, name):
        self.target = target
        self.name = name

class MethodCall:
    def __init__(self, target, name, args):
        self.target = target
        self.name = name
        self.args = args

class ClassDecl:
    def __init__(self, name, parent, data_fields, method_sigs):
        self.name = name
        self.parent = parent              # nome da classe pai, ou None
        self.data_fields = data_fields
        self.method_sigs = method_sigs    # lista de (nome, is_constructor)

class MethodDecl:
    def __init__(self, class_name, method_name, params, body):
        self.class_name = class_name
        self.method_name = method_name
        self.params = params
        self.body = body

# --- nós das etapas 1-3 ---

class BinOp:
    def __init__(self, left, op, right):
        self.left = left
        self.op = op
        self.right = right

class UnaryOp:
    def __init__(self, op, expr):
        self.op = op
        self.expr = expr

class Literal:
    def __init__(self, value):
        self.value = value

class Identifier:
    def __init__(self, name):
        self.name = name

class ReferenceArg:
    def __init__(self, name):
        self.name = name

class ArrayLiteral:
    def __init__(self, elements):
        self.elements = elements

class Index:
    def __init__(self, target, index_expr):
        self.target = target
        self.index_expr = index_expr

class Call:
    def __init__(self, name, args):
        self.name = name
        self.args = args


class _Expansion(list):
    """Comandos gerados por um comando de pre-processador (DEFAULT): entram um a um no corpo."""


# ---------- Parser ----------

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    @staticmethod
    def located(node, line):
        node.line = line
        return node

    # --- utilidades ---
    def peek(self, offset=0):
        return self.tokens[self.pos + offset]

    def current(self):
        return self.peek()

    def at(self, *types):
        return self.current().type in types

    def advance(self):
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def expect(self, type_, msg=None):
        if self.current().type != type_:
            raise ParseError(
                msg or f"Esperado {type_}, encontrado {self.current().type} "
                       f"({self.current().value!r}) na linha {self.current().line}"
            )
        return self.advance()

    def skip_newlines(self):
        while self.at(TokenType.NEWLINE):
            self.advance()

    def skip_terminator(self):
        # fim de comando: uma ou mais quebras de linha (ou EOF)
        if self.at(TokenType.EOF):
            return
        if not self.at(TokenType.NEWLINE):
            raise ParseError(
                f"Esperado fim de linha, encontrado {self.current().type} "
                f"na linha {self.current().line}"
            )
        self.skip_newlines()

    # --- ponto de entrada ---
    def parse_program(self):
        functions, classes, methods, file_statics = [], [], [], []
        self.skip_newlines()
        while not self.at(TokenType.EOF):
            if (not functions and not methods and self.at(TokenType.STATIC)
                    and self.peek(1).type == TokenType.IDENTIFIER):
                # STATIC de arquivo (antes da primeira funcao), como no Clipper.
                # Depois de uma funcao, o STATIC pertence ao corpo dela.
                decl = self.parse_vardecl()
                file_statics.extend(decl if isinstance(decl, list) else [decl])
                self.skip_terminator()
                continue
            if self.is_annotation_start():
                annotations = []
                while self.is_annotation_start():
                    annotations.append(self.parse_annotation())
                    self.skip_newlines()
                if not self.at(TokenType.FUNCTION, TokenType.STATIC, TokenType.USER):
                    raise ParseError(
                        f"Anotacao @{annotations[-1].name} deve preceder uma funcao "
                        f"(linha {annotations[-1].line})"
                    )
                function = self.parse_function()
                function.annotations = annotations
                functions.append(function)
                self.skip_newlines()
                continue
            if self.at(TokenType.CLASS):
                classes.append(self.parse_class())
            elif self.at(TokenType.METHOD):
                methods.append(self.parse_method_impl())
            else:
                functions.append(self.parse_function())
            self.skip_newlines()
        return Program(functions, classes, methods, file_statics)

    def is_function_start(self):
        # Um novo bloco de topo começa em: FUNCTION, STATIC FUNCTION,
        # USER FUNCTION, CLASS, ou METHOD
        if self.at(TokenType.FUNCTION):
            return True
        if self.at(TokenType.STATIC, TokenType.USER) and self.peek(1).type == TokenType.FUNCTION:
            return True
        if self.at(TokenType.CLASS, TokenType.METHOD):
            return True
        return self.is_annotation_start()

    def is_annotation_start(self):
        # @Nome( no inicio de um comando so pode ser anotacao TLPP: a passagem
        # por referencia (@var) aparece apenas dentro de argumentos.
        return (self.at(TokenType.AT)
                and self.peek(1).type == TokenType.IDENTIFIER
                and self.peek(2).type == TokenType.LPAREN)

    def parse_annotation(self):
        line = self.expect(TokenType.AT).line
        name = self.expect(TokenType.IDENTIFIER).value
        self.expect(TokenType.LPAREN)
        positional, named = [], {}
        while not self.at(TokenType.RPAREN):
            if self.at(TokenType.IDENTIFIER) and self.peek(1).type == TokenType.EQ:
                key = self.advance().value
                self.advance()
                named[key.lower()] = self.parse_annotation_value(name)
            else:
                positional.append(self.parse_annotation_value(name))
            if not self.at(TokenType.COMMA):
                break
            self.advance()
        self.expect(TokenType.RPAREN)
        return Annotation(name, positional, named, line)

    def parse_annotation_value(self, name):
        token = self.current()
        if token.type in (TokenType.STRING, TokenType.NUMBER, TokenType.LOGICAL):
            self.advance()
            return token.value
        raise ParseError(
            f"Argumento da anotacao @{name} deve ser literal (linha {token.line})"
        )

    def parse_function(self):
        kind = "FUNCTION"
        if self.at(TokenType.STATIC, TokenType.USER):
            kind = self.advance().type.name
        self.expect(TokenType.FUNCTION)
        name = self.expect(TokenType.IDENTIFIER).value
        self.expect(TokenType.LPAREN)
        params = []
        if not self.at(TokenType.RPAREN):
            params.append(self.expect(TokenType.IDENTIFIER).value)
            while self.at(TokenType.COMMA):
                self.advance()
                params.append(self.expect(TokenType.IDENTIFIER).value)
        self.expect(TokenType.RPAREN)
        self.skip_terminator()

        body = self.parse_function_body()
        return FunctionDecl(name, params, body, kind=kind)

    def parse_function_body(self):
        stmts = []
        self.skip_newlines()
        while not (self.is_function_start() or self.at(TokenType.EOF)):
            self._add_statement(stmts)
            self.skip_terminator()
        return stmts

    def parse_statement_list(self, stop_types):
        stmts = []
        self.skip_newlines()
        while not self.at(*stop_types):
            self._add_statement(stmts)
            self.skip_terminator()
        return stmts

    def _add_statement(self, stmts):
        # DEFAULT com varias variaveis expande para varios comandos no mesmo nivel.
        # As listas de VarDecl ("Local a, b") continuam como um item so.
        stmt = self.parse_statement()
        if isinstance(stmt, _Expansion):
            stmts.extend(stmt)
        else:
            stmts.append(stmt)

    # --- statements ---
    def parse_statement(self):
        t = self.current().type

        if t in (TokenType.LOCAL, TokenType.PRIVATE, TokenType.PUBLIC, TokenType.STATIC):
            return self.parse_vardecl()
        if t == TokenType.IF:
            return self.parse_if()
        if t == TokenType.FOR:
            return self.parse_for()
        if t == TokenType.WHILE:
            return self.parse_while()
        if t == TokenType.DO:
            if self.peek(1).type == TokenType.CASE:
                return self.parse_docase()
            return self.parse_while()
        if t == TokenType.BEGIN:
            if self.is_word("TRANSACTION", 1):
                return self.parse_transaction()
            return self.parse_sequence()
        if t == TokenType.RETURN:
            return self.parse_return()
        if t == TokenType.LOOP:
            self.advance()
            return LoopStmt()
        if t == TokenType.EXIT:
            self.advance()
            return ExitStmt()
        if t == TokenType.IDENTIFIER and self.current().value in ("?", "??"):
            return self.parse_print()
        if self.is_default_command():
            return self.parse_default()
        if self.is_try_exception_start():
            return self.parse_try_exception()
        if self.is_word("TRY") and self.peek(1).type in (TokenType.NEWLINE, TokenType.EOF):
            return self.parse_try()
        if self.is_word("BREAK") and self.peek(1).type in (TokenType.NEWLINE, TokenType.EOF):
            # Comando BREAK (sem parenteses) dentro de BEGIN SEQUENCE = Break().
            token = self.advance()
            return ExprStmt(self.located(Call(token.value, []), token.line))

        return self.parse_assign_or_call()

    def is_word(self, word, offset=0):
        token = self.peek(offset)
        return token.type == TokenType.IDENTIFIER and token.value.upper() == word

    def at_try_clause(self):
        if self.is_word("CATCH") and self.peek(1).type in (
                TokenType.IDENTIFIER, TokenType.NEWLINE, TokenType.EOF):
            return True
        if (self.is_word("FINALLY") or self.is_word("ENDTRY")) and self.peek(1).type in (
                TokenType.NEWLINE, TokenType.EOF):
            return True
        return self.at(TokenType.END) and self.is_word("TRY", 1)

    def parse_try_block(self):
        stmts = []
        self.skip_newlines()
        while not self.at_try_clause():
            if self.at(TokenType.EOF) or self.is_function_start():
                raise ParseError(
                    f"TRY sem ENDTRY (linha {self.current().line})"
                )
            self._add_statement(stmts)
            self.skip_terminator()
        return stmts

    def parse_try(self):
        # TRY ... CATCH [oErro] ... [FINALLY ...] ENDTRY (TLPP)
        line = self.advance().line
        self.skip_terminator()
        body = self.parse_try_block()
        catch_var, catch_body, finally_body = None, None, None
        if self.is_word("CATCH"):
            self.advance()
            if self.at(TokenType.IDENTIFIER):
                catch_var = self.advance().value
            self.skip_terminator()
            catch_body = self.parse_try_block()
        if self.is_word("FINALLY"):
            self.advance()
            self.skip_terminator()
            finally_body = self.parse_try_block()
        if catch_body is None and finally_body is None:
            raise ParseError(f"TRY sem CATCH ou FINALLY (linha {line})")
        if self.at(TokenType.END):
            self.advance()
            self.advance()
        elif self.is_word("ENDTRY"):
            self.advance()
        else:
            raise ParseError(f"Esperado ENDTRY (linha {self.current().line})")
        return self.located(TryStmt(body, catch_var, catch_body, finally_body), line)

    # --- TRYEXCEPTION.CH (TOTVS) ---
    # TryException / Try Exception ... CatchException [Using oErro] / Catch Exception ...
    # EndException / End Exception / End Try / EndTry [NoDelStackError].
    # O .ch monta um BEGIN SEQUENCE com ErrorBlock que desvia o erro para o RECOVER e
    # entrega o objeto de erro; aqui vira o mesmo TryStmt do TRY/CATCH do TLPP.

    def _at_line_end(self, offset=0):
        return self.peek(offset).type in (TokenType.NEWLINE, TokenType.EOF)

    def is_try_exception_start(self):
        return ((self.is_word("TRYEXCEPTION") and self._at_line_end(1))
                or (self.is_word("TRY") and self.is_word("EXCEPTION", 1) and self._at_line_end(2)))

    def _try_exception_catch_size(self):
        """Tokens da clausula de catch na posicao atual (0 = nao e catch)."""
        if self.is_word("CATCHEXCEPTION"):
            return 1
        if self.is_word("CATCH") and self.is_word("EXCEPTION", 1):
            return 2
        return 0

    def _try_exception_end_size(self):
        """Tokens do fechamento na posicao atual (0 = nao e fechamento)."""
        if self.is_word("ENDEXCEPTION") or self.is_word("ENDTRY"):
            size = 1
        elif self.at(TokenType.END) and (self.is_word("EXCEPTION", 1) or self.is_word("TRY", 1)):
            size = 2
        else:
            return 0
        if self.is_word("NODELSTACKERROR", size):
            size += 1
        return size if self._at_line_end(size) else 0

    def _parse_try_exception_block(self, line):
        stmts = []
        self.skip_newlines()
        while not (self._try_exception_catch_size() or self._try_exception_end_size()):
            if self.at(TokenType.EOF) or self.is_function_start():
                raise ParseError(f"TryException sem EndException (linha {line})")
            self._add_statement(stmts)
            self.skip_terminator()
        return stmts

    def parse_try_exception(self):
        line = self.current().line
        self.advance()
        if self.is_word("EXCEPTION"):
            self.advance()
        self.skip_terminator()
        body = self._parse_try_exception_block(line)
        catch_var, catch_body = None, []
        size = self._try_exception_catch_size()
        if size:
            for _ in range(size):
                self.advance()
            if self.at(TokenType.USING):
                self.advance()
                catch_var = self.expect(TokenType.IDENTIFIER).value
            self.skip_terminator()
            catch_body = self._parse_try_exception_block(line)
        for _ in range(self._try_exception_end_size()):
            self.advance()
        # Sem CatchException o erro e descartado e a execucao segue depois do bloco.
        return self.located(TryStmt(body, catch_var, catch_body, None), line)

    def is_default_command(self):
        # "Default x := valor" (comando do protheus.ch/common.ch). Uma variavel chamada
        # Default continua valendo: "Default := 1" nao e o comando.
        return (self.at(TokenType.IDENTIFIER)
                and self.current().value.upper() == "DEFAULT"
                and self.peek(1).type == TokenType.IDENTIFIER
                and self.peek(2).type == TokenType.ASSIGN)

    def parse_default(self):
        # #xcommand DEFAULT <v> := <x> [, <vN> := <xN>]
        #   => <v> := If(<v> == nil, <x>, <v>) [; ...]
        # Expande para "If v == NIL / v := x / EndIf": so avalia <x> quando falta o valor.
        keyword = self.advance()
        stmts = _Expansion()
        while True:
            name_tok = self.expect(TokenType.IDENTIFIER)
            self.expect(TokenType.ASSIGN)
            value = self.parse_expr()
            target = self.located(Identifier(name_tok.value), name_tok.line)
            cond = self.located(
                BinOp(self.located(Identifier(name_tok.value), name_tok.line), "==",
                      self.located(Literal(None), name_tok.line)),
                name_tok.line,
            )
            assign = self.located(Assign(target, ":=", value), name_tok.line)
            stmts.append(self.located(If([(cond, [assign])], None), keyword.line))
            if not self.at(TokenType.COMMA):
                return stmts
            self.advance()

    def parse_vardecl(self):
        keyword = self.advance()
        kind = keyword.type.name  # LOCAL/PRIVATE/PUBLIC/STATIC
        decls = []
        name = self.expect(TokenType.IDENTIFIER).value
        expr = None
        if self.at(TokenType.ASSIGN):
            self.advance()
            expr = self.parse_expr()
        decls.append(self.located(VarDecl(kind, name, expr), keyword.line))
        while self.at(TokenType.COMMA):
            self.advance()
            name = self.expect(TokenType.IDENTIFIER).value
            expr = None
            if self.at(TokenType.ASSIGN):
                self.advance()
                expr = self.parse_expr()
            decls.append(self.located(VarDecl(kind, name, expr), keyword.line))
        # Se houver mais de uma declaração na mesma linha, devolvemos
        # uma lista "achatada" -- o interpretador trata VarDecl individualmente.
        if len(decls) == 1:
            return decls[0]
        return decls  # o interpretador precisa saber lidar com listas

    def parse_if(self):
        self.expect(TokenType.IF)
        cond = self.parse_expr()
        self.skip_terminator()
        branches = []
        body = self.parse_statement_list(
            stop_types=(TokenType.ELSEIF, TokenType.ELSE, TokenType.ENDIF)
        )
        branches.append((cond, body))
        while self.at(TokenType.ELSEIF):
            self.advance()
            cond = self.parse_expr()
            self.skip_terminator()
            body = self.parse_statement_list(
                stop_types=(TokenType.ELSEIF, TokenType.ELSE, TokenType.ENDIF)
            )
            branches.append((cond, body))
        else_body = None
        if self.at(TokenType.ELSE):
            self.advance()
            self.skip_terminator()
            else_body = self.parse_statement_list(stop_types=(TokenType.ENDIF,))
        self.expect(TokenType.ENDIF)
        return If(branches, else_body)

    def parse_for(self):
        self.expect(TokenType.FOR)
        var = self.expect(TokenType.IDENTIFIER).value
        self.expect(TokenType.ASSIGN)
        start = self.parse_expr()
        self.expect(TokenType.TO)
        end = self.parse_expr()
        step = None
        if self.at(TokenType.STEP):
            self.advance()
            step = self.parse_expr()
        self.skip_terminator()
        body = self.parse_statement_list(stop_types=(TokenType.NEXT,))
        self.expect(TokenType.NEXT)
        if self.at(TokenType.IDENTIFIER):
            self.advance()  # 'NEXT x' -- nome da variável é opcional/documentacional
        return ForLoop(var, start, end, step, body)

    def parse_while(self):
        if self.at(TokenType.DO):
            self.advance()
        self.expect(TokenType.WHILE)
        cond = self.parse_expr()
        self.skip_terminator()
        body = self.parse_statement_list(stop_types=(TokenType.ENDDO,))
        self.expect(TokenType.ENDDO)
        return WhileLoop(cond, body)

    def parse_docase(self):
        self.expect(TokenType.DO)
        self.expect(TokenType.CASE)
        self.skip_terminator()
        branches = []
        while self.at(TokenType.CASE):
            self.advance()
            cond = self.parse_expr()
            self.skip_terminator()
            body = self.parse_statement_list(
                stop_types=(TokenType.CASE, TokenType.OTHERWISE, TokenType.ENDCASE)
            )
            branches.append((cond, body))
        otherwise_body = None
        if self.at(TokenType.OTHERWISE):
            self.advance()
            self.skip_terminator()
            otherwise_body = self.parse_statement_list(stop_types=(TokenType.ENDCASE,))
        self.expect(TokenType.ENDCASE)
        return CaseStmt(branches, otherwise_body)

    def parse_transaction(self):
        self.expect(TokenType.BEGIN)
        self.advance()  # TRANSACTION
        self.skip_terminator()
        body = self.parse_statement_list(stop_types=(TokenType.END,))
        if self.at(TokenType.END) and not self.is_word("TRANSACTION", 1):
            raise ParseError(f"END sem TRANSACTION na linha {self.current().line}")
        self.expect(TokenType.END)
        self.advance()  # TRANSACTION
        return TransactionStmt(body)

    def parse_sequence(self):
        self.expect(TokenType.BEGIN)
        self.expect(TokenType.SEQUENCE)
        self.skip_terminator()
        body = self.parse_statement_list(stop_types=(TokenType.RECOVER, TokenType.END))
        recover_var, recover_body = None, []
        if self.at(TokenType.RECOVER):
            self.advance()
            if self.at(TokenType.USING):
                self.advance()
                recover_var = self.expect(TokenType.IDENTIFIER).value
            self.skip_terminator()
            recover_body = self.parse_statement_list(stop_types=(TokenType.END,))
        self.expect(TokenType.END)
        self.expect(TokenType.SEQUENCE)
        return SequenceStmt(body, recover_var, recover_body)

    def parse_return(self):
        self.expect(TokenType.RETURN)
        expr = None
        if not self.at(TokenType.NEWLINE, TokenType.EOF):
            expr = self.parse_expr()
        return Return(expr)

    def parse_print(self):
        newline = self.current().value == "?"
        self.advance()
        exprs = []
        if not self.at(TokenType.NEWLINE, TokenType.EOF):
            exprs.append(self.parse_expr())
            while self.at(TokenType.COMMA):
                self.advance()
                exprs.append(self.parse_expr())
        return PrintStmt(exprs, newline)

    def _at_increment(self):
        """'++' ou '--' (dois tokens colados) na posicao atual: devolve '+=' ou '-='."""
        first, second = self.current(), self.peek(1)
        for kind, op in ((TokenType.PLUS, "+="), (TokenType.MINUS, "-=")):
            if first.type == kind and second.type == kind and first.line == second.line:
                return op
        return None

    def parse_assign_or_call(self):
        # ++x / --x e x++ / x-- como comando: o mesmo que x += 1 / x -= 1.
        # Como expressao (y := x++), continuam sem suporte.
        op = self._at_increment()
        if op:
            line = self.current().line
            self.advance()
            self.advance()
            target = self.parse_postfix()
            return Assign(target, op, self.located(Literal(1), line))
        expr = self.parse_postfix()
        op = self._at_increment()
        if op and self._at_line_end(2):
            self.advance()
            self.advance()
            return Assign(expr, op, self.located(Literal(1), getattr(expr, "line", None)))
        if self.at(TokenType.ASSIGN, TokenType.PLUS_ASSIGN, TokenType.MINUS_ASSIGN):
            op = self.advance().value
            value = self.parse_expr()
            return Assign(expr, op, value)
        return ExprStmt(expr)

    # --- declaração de classe e implementação de método (etapa 4) ---

    def parse_class(self):
        self.expect(TokenType.CLASS)
        name = self.expect(TokenType.IDENTIFIER).value
        parent = None
        if self.at(TokenType.FROM):
            self.advance()
            parent = self.expect(TokenType.IDENTIFIER).value
        self.skip_terminator()

        data_fields, method_sigs = [], []
        while not self.at(TokenType.ENDCLASS):
            if self.at(TokenType.DATA):
                self.advance()
                data_fields.append(self.expect(TokenType.IDENTIFIER).value)
                self.skip_terminator()
            elif self.at(TokenType.METHOD):
                self.advance()
                mname = self.expect(TokenType.IDENTIFIER).value
                self.expect(TokenType.LPAREN)
                while not self.at(TokenType.RPAREN):
                    self.advance()
                self.expect(TokenType.RPAREN)
                is_ctor = False
                if self.at(TokenType.CONSTRUCTOR):
                    self.advance()
                    is_ctor = True
                method_sigs.append((mname, is_ctor))
                self.skip_terminator()
            else:
                raise ParseError(
                    f"Esperado DATA ou METHOD dentro de CLASS, encontrado "
                    f"{self.current().type} na linha {self.current().line}"
                )
        self.expect(TokenType.ENDCLASS)
        return ClassDecl(name, parent, data_fields, method_sigs)

    def parse_method_impl(self):
        self.expect(TokenType.METHOD)
        method_name = self.expect(TokenType.IDENTIFIER).value
        self.expect(TokenType.LPAREN)
        params = []
        if not self.at(TokenType.RPAREN):
            params.append(self.expect(TokenType.IDENTIFIER).value)
            while self.at(TokenType.COMMA):
                self.advance()
                params.append(self.expect(TokenType.IDENTIFIER).value)
        self.expect(TokenType.RPAREN)
        if self.at(TokenType.CONSTRUCTOR):
            self.advance()
        self.expect(TokenType.CLASS)
        class_name = self.expect(TokenType.IDENTIFIER).value
        self.skip_terminator()
        body = self.parse_function_body()
        return MethodDecl(class_name, method_name, params, body)

    # --- expressões (precedência) ---
    def parse_expr(self):
        expr = self.parse_or()
        if (self.at(TokenType.ASSIGN, TokenType.PLUS_ASSIGN, TokenType.MINUS_ASSIGN)
                and isinstance(expr, (Identifier, Index, MemberAccess))):
            token = self.advance()
            value = self.parse_expr()
            return self.located(AssignExpr(expr, token.value, value), token.line)
        return expr

    def parse_or(self):
        left = self.parse_and()
        while self.at(TokenType.OR):
            line = self.advance().line
            right = self.parse_and()
            left = self.located(BinOp(left, "OR", right), line)
        return left

    def parse_and(self):
        left = self.parse_not()
        while self.at(TokenType.AND):
            line = self.advance().line
            right = self.parse_not()
            left = self.located(BinOp(left, "AND", right), line)
        return left

    def parse_not(self):
        if self.at(TokenType.NOT):
            line = self.advance().line
            expr = self.parse_not()
            return self.located(UnaryOp("NOT", expr), line)
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_additive()
        while self.at(TokenType.EQ, TokenType.NEQ, TokenType.LT,
                      TokenType.GT, TokenType.LTE, TokenType.GTE, TokenType.CONTAINS):
            token = self.advance()
            right = self.parse_additive()
            left = self.located(BinOp(left, token.value, right), token.line)
        return left

    def parse_additive(self):
        left = self.parse_term()
        while self.at(TokenType.PLUS, TokenType.MINUS):
            token = self.advance()
            right = self.parse_term()
            left = self.located(BinOp(left, token.value, right), token.line)
        return left

    def parse_term(self):
        left = self.parse_power()
        while self.at(TokenType.STAR, TokenType.SLASH, TokenType.PERCENT):
            token = self.advance()
            right = self.parse_power()
            left = self.located(BinOp(left, token.value, right), token.line)
        return left

    def parse_power(self):
        left = self.parse_unary()
        if self.at(TokenType.POWER):
            line = self.advance().line
            right = self.parse_power()  # associatividade à direita
            return self.located(BinOp(left, "**", right), line)
        return left

    def parse_unary(self):
        if self.at(TokenType.AT):
            token = self.advance()
            name = self.expect(TokenType.IDENTIFIER, "'@' exige nome de variável").value
            return self.located(ReferenceArg(name), token.line)
        if self.at(TokenType.MINUS, TokenType.PLUS):
            token = self.advance()
            expr = self.parse_unary()
            return self.located(UnaryOp(token.value, expr), token.line)
        return self.parse_postfix()

    def parse_postfix(self):
        expr = self.parse_primary()
        while True:
            if self.at(TokenType.LPAREN):
                self.advance()
                args = self.parse_call_args()
                self.expect(TokenType.RPAREN)
                if isinstance(expr, Identifier):
                    expr = self.located(Call(expr.name, args), expr.line)
                elif isinstance(expr, MemberAccess):
                    expr = self.located(MethodCall(expr.target, expr.name, args), expr.line)
                else:
                    raise ParseError("Chamada inválida")
            elif self.at(TokenType.LBRACKET):
                self.advance()
                idx = self.parse_expr()
                self.expect(TokenType.RBRACKET)
                expr = self.located(Index(expr, idx), expr.line)
            elif self.at(TokenType.COLON):
                self.advance()
                name = self.expect_member_name()
                expr = self.located(MemberAccess(expr, name), expr.line)
            else:
                break
        return expr

    def expect_member_name(self):
        # Depois de ":" ou "::" o nome e de metodo/atributo, mesmo quando e uma
        # palavra reservada: oDlg:End(), oModel:Activate(), ::Data.
        token = self.current()
        if token.type != TokenType.IDENTIFIER and not (
                isinstance(token.value, str) and token.value.isidentifier()):
            raise ParseError(
                f"Esperado nome de metodo ou atributo, encontrado {token.type} "
                f"na linha {token.line}"
            )
        self.advance()
        return token.value

    def parse_call_args(self):
        args = []
        if self.at(TokenType.RPAREN):
            return args
        while True:
            if self.at(TokenType.COMMA, TokenType.RPAREN):
                args.append(self.located(Literal(None), self.current().line))
            else:
                args.append(self.parse_expr())
            if not self.at(TokenType.COMMA):
                return args
            self.advance()

    def parse_primary(self):
        tok = self.current()

        if tok.type == TokenType.NUMBER:
            self.advance()
            return self.located(Literal(tok.value), tok.line)
        if tok.type == TokenType.STRING:
            self.advance()
            return self.located(Literal(tok.value), tok.line)
        if tok.type == TokenType.LOGICAL:
            self.advance()
            return self.located(Literal(tok.value), tok.line)
        if tok.type == TokenType.NIL:
            self.advance()
            return self.located(Literal(None), tok.line)
        if tok.type == TokenType.IDENTIFIER:
            self.advance()
            return self.located(Identifier(tok.value), tok.line)
        if tok.type == TokenType.DCOLON:
            self.advance()
            name = self.expect_member_name()
            return self.located(MemberAccess(self.located(Identifier("SELF"), tok.line), name), tok.line)
        if tok.type == TokenType.LPAREN:
            self.advance()
            expr = self.parse_expr()
            self.expect(TokenType.RPAREN)
            return expr
        if tok.type == TokenType.LBRACE:
            self.advance()
            if self.at(TokenType.PIPE):
                return self.located(self.parse_block_literal(), tok.line)
            elements = []
            if not self.at(TokenType.RBRACE):
                elements.append(self.parse_expr())
                while self.at(TokenType.COMMA):
                    self.advance()
                    elements.append(self.parse_expr())
            self.expect(TokenType.RBRACE)
            return self.located(ArrayLiteral(elements), tok.line)

        raise ParseError(
            f"Token inesperado {tok.type} ({tok.value!r}) na linha {tok.line}"
        )

    def parse_block_literal(self):
        self.expect(TokenType.PIPE)
        params = []
        if not self.at(TokenType.PIPE):
            params.append(self.expect(TokenType.IDENTIFIER).value)
            while self.at(TokenType.COMMA):
                self.advance()
                params.append(self.expect(TokenType.IDENTIFIER).value)
        self.expect(TokenType.PIPE)
        body = self.parse_expr()
        if self.at(TokenType.COMMA):
            exprs = [body]
            while self.at(TokenType.COMMA):
                self.advance()
                exprs.append(self.parse_expr())
            body = ExprList(exprs)
        self.expect(TokenType.RBRACE)
        return BlockLiteral(params, body)


def parse_source(source):
    tokens = Lexer(source).tokenize()
    return Parser(tokens).parse_program()


# ---------- impressão da AST para depuração ----------

def dump(node, indent=0):
    pad = "  " * indent
    if isinstance(node, list):
        for n in node:
            dump(n, indent)
        return
    if isinstance(node, Program):
        print(f"{pad}Program")
        if node.functions:
            print(f"{pad}  funcoes:")
            for f in node.functions:
                dump(f, indent + 1)
        if node.classes:
            print(f"{pad}  classes:")
            for c in node.classes:
                dump(c, indent + 1)
        if node.methods:
            print(f"{pad}  methods:")
            for m in node.methods:
                dump(m, indent + 1)
    elif isinstance(node, FunctionDecl):
        print(f"{pad}FunctionDecl {node.name}({', '.join(node.params)})")
        for s in node.body:
            dump(s, indent + 1)
    elif isinstance(node, ClassDecl):
        print(f"{pad}ClassDecl {node.name} parent={node.parent}")
        print(f"{pad}  data: {node.data_fields}")
        print(f"{pad}  methods: {node.method_sigs}")
    elif isinstance(node, MethodDecl):
        print(f"{pad}MethodDecl {node.class_name}.{node.method_name}"
              f"({', '.join(node.params)})")
        for s in node.body:
            dump(s, indent + 1)
    elif isinstance(node, VarDecl):
        print(f"{pad}VarDecl {node.kind} {node.name} := ...")
        if node.expr:
            dump(node.expr, indent + 1)
    elif isinstance(node, If):
        print(f"{pad}If")
        for cond, body in node.branches:
            print(f"{pad}  branch cond=")
            dump(cond, indent + 2)
            dump(body, indent + 2)
        if node.else_body is not None:
            print(f"{pad}  else:")
            dump(node.else_body, indent + 2)
    elif isinstance(node, CaseStmt):
        print(f"{pad}CaseStmt")
        for cond, body in node.branches:
            print(f"{pad}  case cond=")
            dump(cond, indent + 2)
            dump(body, indent + 2)
        if node.otherwise_body is not None:
            print(f"{pad}  otherwise:")
            dump(node.otherwise_body, indent + 2)
    elif isinstance(node, SequenceStmt):
        print(f"{pad}SequenceStmt recover_var={node.recover_var}")
        dump(node.body, indent + 1)
        dump(node.recover_body, indent + 1)
    elif isinstance(node, ForLoop):
        print(f"{pad}ForLoop {node.var}")
        dump(node.body, indent + 1)
    elif isinstance(node, WhileLoop):
        print(f"{pad}WhileLoop")
        dump(node.body, indent + 1)
    elif isinstance(node, Return):
        print(f"{pad}Return")
        if node.expr:
            dump(node.expr, indent + 1)
    elif isinstance(node, PrintStmt):
        print(f"{pad}PrintStmt (newline={node.newline})")
        for e in node.exprs:
            dump(e, indent + 1)
    elif isinstance(node, Assign):
        print(f"{pad}Assign {node.op}")
        dump(node.target, indent + 1)
        dump(node.expr, indent + 1)
    elif isinstance(node, ExprStmt):
        print(f"{pad}ExprStmt")
        dump(node.expr, indent + 1)
    elif isinstance(node, BinOp):
        print(f"{pad}BinOp {node.op}")
        dump(node.left, indent + 1)
        dump(node.right, indent + 1)
    elif isinstance(node, UnaryOp):
        print(f"{pad}UnaryOp {node.op}")
        dump(node.expr, indent + 1)
    elif isinstance(node, Literal):
        print(f"{pad}Literal {node.value!r}")
    elif isinstance(node, Identifier):
        print(f"{pad}Identifier {node.name}")
    elif isinstance(node, ReferenceArg):
        print(f"{pad}ReferenceArg @{node.name}")
    elif isinstance(node, ArrayLiteral):
        print(f"{pad}ArrayLiteral")
        for e in node.elements:
            dump(e, indent + 1)
    elif isinstance(node, BlockLiteral):
        print(f"{pad}BlockLiteral params={node.params}")
        dump(node.body, indent + 1)
    elif isinstance(node, MemberAccess):
        print(f"{pad}MemberAccess .{node.name}")
        dump(node.target, indent + 1)
    elif isinstance(node, MethodCall):
        print(f"{pad}MethodCall .{node.name}")
        dump(node.target, indent + 1)
        for a in node.args:
            dump(a, indent + 1)
    elif isinstance(node, Index):
        print(f"{pad}Index")
        dump(node.target, indent + 1)
        dump(node.index_expr, indent + 1)
    elif isinstance(node, Call):
        print(f"{pad}Call {node.name}")
        for a in node.args:
            dump(a, indent + 1)
    else:
        print(f"{pad}{node}")


if __name__ == "__main__":
    exemplo = '''
Function Main()
    Local nTotal := 0
    Local aItens := {10, 20, 30}
    Local i

    For i := 1 To Len(aItens)
        nTotal += aItens[i]
    Next

    If nTotal > 50
        ? "Total alto:", Str(nTotal)
    Else
        ? "Total baixo:", Str(nTotal)
    EndIf

Return NIL
'''
    program = parse_source(exemplo)
    dump(program)
