# interpreter.py
# Etapa 3 + Etapa 4 do interpretador AdvPL: tree-walking executor
#
# A etapa 4 adiciona: objetos (CLASS/METHOD com herança FROM), code blocks
# ({|x,y| ...} com Eval()), DO CASE e BEGIN SEQUENCE/RECOVER.

from collections.abc import MutableMapping

if __package__:
    from .parser import (
        parse_source, Program, FunctionDecl, VarDecl, Assign, If, ForLoop,
        WhileLoop, Return, PrintStmt, LoopStmt, ExitStmt, ExprStmt, BinOp,
        UnaryOp, Literal, Identifier, ReferenceArg, ArrayLiteral, Index, Call,
        CaseStmt, SequenceStmt, BlockLiteral, MemberAccess, MethodCall,
        TryStmt, AssignExpr, ExprList, TransactionStmt,
    )
    from .naming import NamePolicy
    from .advpl_date import AdvPLDate
    from .standard_library import build_utilities
else:
    from parser import (
        parse_source, Program, FunctionDecl, VarDecl, Assign, If, ForLoop,
        WhileLoop, Return, PrintStmt, LoopStmt, ExitStmt, ExprStmt, BinOp,
        UnaryOp, Literal, Identifier, ReferenceArg, ArrayLiteral, Index, Call,
        CaseStmt, SequenceStmt, BlockLiteral, MemberAccess, MethodCall,
        TryStmt, AssignExpr, ExprList, TransactionStmt,
    )
    from naming import NamePolicy
    from advpl_date import AdvPLDate
    from standard_library import build_utilities


class AdvPLRuntimeError(Exception):
    def __init__(self, message, line=None):
        super().__init__(message)
        self.line = line

    def __str__(self):
        message = super().__str__()
        return f"[linha {self.line}] {message}" if self.line is not None else message


def advpl_type(value):
    if value is None:
        return "NIL"
    if isinstance(value, bool):
        return "lógico"
    if isinstance(value, (int, float)):
        return "numérico"
    if isinstance(value, str):
        return "caractere"
    if isinstance(value, AdvPLDate):
        return "data"
    if isinstance(value, list):
        return "array"
    if getattr(value, "advpl_valtype", None) == "J":
        return "json"
    return "objeto"


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value

class LoopSignal(Exception):
    pass

class ExitSignal(Exception):
    pass

class ThrownException(Exception):
    """Exceção lançada explicitamente pelo código AdvPL (UserException/Throw).
    Carrega o valor lançado (normalmente um objeto de erro com :Description,
    mas pode ser qualquer valor/objeto que o usuário decidir lançar)."""
    def __init__(self, value):
        self.value = value


# ---------- Frame de execução (pilha de chamadas) ----------

class Frame:
    def __init__(self, func_name, self_obj=None, source_path=None):
        self.source_path = source_path
        self.func_name = (source_path, func_name) if source_path is not None else func_name
        self.locals = {}    # LOCAL: só visível neste frame
        self.privates = {}  # PRIVATE: visível neste frame e nos frames filhos
        self.self_obj = self_obj  # objeto 'SELF', quando frame de um METHOD
        self.arg_count = 0        # argumentos recebidos (PCount)


# ---------- Runtime de objetos e code blocks (etapa 4) ----------

class AdvPLObject:
    def __init__(self, class_name):
        self.class_name = class_name
        self.attrs = {}


class NativeObject(AdvPLObject):
    """Objeto nativo do runtime (implementado em Python). Os metodos sao
    despachados para native_call em vez de METHOD declarado em fonte."""
    def native_call(self, interpreter, method_name, args):
        raise AdvPLRuntimeError(
            f"Método '{method_name}' não encontrado na classe '{self.class_name}'"
        )


class _BlockLocals(MutableMapping):
    """Locais de um code block: os parametros ficam no proprio bloco e as
    demais variaveis sao as do frame onde o bloco foi criado (leitura e escrita),
    como no AdvPL: {|| lOk := F()} altera o lOk de quem criou o bloco."""
    def __init__(self, own, outer):
        self.own = own
        self.outer = outer

    def __getitem__(self, key):
        if key in self.own:
            return self.own[key]
        return self.outer[key]

    def __setitem__(self, key, value):
        if key in self.own or key not in self.outer:
            self.own[key] = value
        else:
            self.outer[key] = value

    def __delitem__(self, key):
        if key in self.own:
            del self.own[key]
        else:
            del self.outer[key]

    def __contains__(self, key):
        return key in self.own or key in self.outer

    def __iter__(self):
        yield from self.own
        for key in self.outer:
            if key not in self.own:
                yield key

    def __len__(self):
        return len(set(self.own) | set(self.outer))


class AdvPLBlock:
    """Codeblock com closure de leitura sobre o frame onde foi criado
    (escopo v1: closure só de leitura, sem write-back para o frame original)."""
    def __init__(self, params, body_expr, captured_frame):
        self.params = params
        self.body_expr = body_expr
        self.captured_frame = captured_frame


class VariableReference:
    def __init__(self, mapping, key):
        self.mapping = mapping
        self.key = key

    def get(self):
        return self.mapping[self.key]

    def set(self, value):
        self.mapping[self.key] = value


# ---------- Interpretador ----------

class Interpreter:
    def __init__(self, program: Program, name_profile="modern"):
        self.name_policy = NamePolicy(name_profile)
        self.name_policy.validate_program(program)
        self.functions = {self.name_policy.key(f.name): f for f in program.functions}
        self.user_functions = {
            self.name_policy.user_symbol(f.name): f
            for f in program.functions if f.kind == "USER"
        }
        self.entry_source = getattr(program, "entry_source", None)
        self.static_functions = {
            source: {self.name_policy.key(f.name): f for f in declarations}
            for source, declarations in getattr(program, "static_functions", {}).items()
        }
        self.classes = {self.name_policy.key(c.name): c for c in program.classes}
        self.methods = {}
        for m in program.methods:
            self.methods[(self.name_policy.key(m.class_name), self.name_policy.key(m.method_name))] = m
        self.globals = {}     # PUBLIC
        self.globals["CRLF"] = "\r\n"  # constante padrão do PROTHEUS.CH
        self.statics = {}     # nome_funcao -> {nome_var: valor}
        # STATIC de arquivo: fonte -> {nome_var: valor}. Um Program de um fonte so
        # (sem o carregador) traz uma lista; o carregador traz um dict por fonte.
        declared = getattr(program, "file_statics", None) or {}
        if isinstance(declared, list):
            declared = {self.entry_source: declared}
        self._file_static_decls = declared
        self.file_statics = {}
        self.call_stack = []  # lista de Frame
        self.date_format = "%d/%m/%Y"
        self._error_block = None
        self._handling_error = False
        self._open_files = set()
        self._file_error = 0
        self.builtins = self._build_builtins()
        self._init_file_statics()

    def _init_file_statics(self):
        # O inicializador roda uma vez, antes da primeira funcao, num frame do proprio fonte.
        for source, decls in self._file_static_decls.items():
            bucket = self.file_statics.setdefault(source, {})
            if not decls:
                continue
            self.call_stack.append(Frame("(static)", source_path=source))
            try:
                for decl in decls:
                    value = self.eval(decl.expr) if decl.expr is not None else None
                    bucket[self.name_policy.key(decl.name)] = value
            finally:
                self.call_stack.pop()

    def _file_static_bucket(self, frame):
        source = frame.source_path if frame.source_path is not None else self.entry_source
        return self.file_statics.get(source)

    # --- ponto de entrada ---
    def run(self, entry="MAIN", args=None):
        key = self.name_policy.key(entry)
        if key not in self.functions and key not in self.user_functions and key not in self.static_functions.get(self.entry_source, {}):
            raise AdvPLRuntimeError(f"Função de entrada '{entry}' não encontrada")
        return self.call_function(entry, args or [])

    # --- resolução/escrita de variáveis ---
    def declare(self, kind, name, value):
        upper = self.name_policy.key(name)
        frame = self.call_stack[-1]
        if kind == "LOCAL":
            frame.locals[upper] = value
        elif kind == "PRIVATE":
            frame.privates[upper] = value
        elif kind == "PUBLIC":
            self.globals[upper] = value
        elif kind == "STATIC":
            bucket = self.statics.setdefault(frame.func_name, {})
            # inicializador de STATIC só roda na primeira vez
            if upper not in bucket:
                bucket[upper] = value
        else:
            raise AdvPLRuntimeError(f"Tipo de declaração desconhecido: {kind}")

    # Ganchos de BEGIN/END TRANSACTION: sem banco, o LivrePL nao faz nada; um ambiente
    # que simule tabelas (como o AdvPLab) sobrescreve para gravar e desfazer.
    def begin_transaction(self):
        pass

    def end_transaction(self):
        pass

    def abort_transaction(self):
        pass

    def lookup(self, name):
        upper = self.name_policy.key(name)
        frame = self.call_stack[-1]

        if upper == "SELF":
            if frame.self_obj is not None:
                return frame.self_obj
            raise AdvPLRuntimeError("SELF usado fora de um METHOD")

        if upper in frame.locals:
            value = frame.locals[upper]
            return value.get() if isinstance(value, VariableReference) else value

        for bucket in (self.statics.get(frame.func_name), self._file_static_bucket(frame)):
            if bucket and upper in bucket:
                value = bucket[upper]
                return value.get() if isinstance(value, VariableReference) else value

        # PRIVATE: escopo dinâmico -- procura do frame atual até a base da pilha
        for f in reversed(self.call_stack):
            if upper in f.privates:
                value = f.privates[upper]
                return value.get() if isinstance(value, VariableReference) else value

        if upper in self.globals:
            value = self.globals[upper]
            return value.get() if isinstance(value, VariableReference) else value

        raise AdvPLRuntimeError(f"Variável '{name}' não declarada")

    def assign_existing(self, name, value):
        upper = self.name_policy.key(name)
        frame = self.call_stack[-1]

        if upper in frame.locals:
            current = frame.locals[upper]
            if isinstance(current, VariableReference):
                current.set(value)
            else:
                frame.locals[upper] = value
            return

        for bucket in (self.statics.get(frame.func_name), self._file_static_bucket(frame)):
            if bucket and upper in bucket:
                current = bucket[upper]
                if isinstance(current, VariableReference):
                    current.set(value)
                else:
                    bucket[upper] = value
                return

        for f in reversed(self.call_stack):
            if upper in f.privates:
                current = f.privates[upper]
                if isinstance(current, VariableReference):
                    current.set(value)
                else:
                    f.privates[upper] = value
                return

        if upper in self.globals:
            current = self.globals[upper]
            if isinstance(current, VariableReference):
                current.set(value)
            else:
                self.globals[upper] = value
            return

        # não declarada em lugar nenhum -> criada implicitamente como PRIVATE
        # (comportamento padrão do Clipper/AdvPL para atribuição sem declaração)
        frame.privates[upper] = value

    def reference_to(self, name):
        upper = self.name_policy.key(name)
        frame = self.call_stack[-1]
        if upper in frame.locals:
            mapping = frame.locals
        else:
            bucket = self.statics.get(frame.func_name)
            file_bucket = self._file_static_bucket(frame)
            if bucket is not None and upper in bucket:
                mapping = bucket
            elif file_bucket is not None and upper in file_bucket:
                mapping = file_bucket
            else:
                mapping = next((f.privates for f in reversed(self.call_stack)
                                if upper in f.privates), None)
                if mapping is None and upper in self.globals:
                    mapping = self.globals
        if mapping is None:
            raise AdvPLRuntimeError(f"Variável '{name}' não declarada para passagem por referência")
        value = mapping[upper]
        return value if isinstance(value, VariableReference) else VariableReference(mapping, upper)

    def eval_argument(self, node):
        if isinstance(node, ReferenceArg):
            try:
                return self.reference_to(node.name)
            except AdvPLRuntimeError as error:
                if error.line is None:
                    error.line = node.line
                raise
        return self.eval(node)

    # --- chamada de função ---
    def call_function(self, name, args):
        upper = name.upper()

        key = self.name_policy.key(name)
        source = self.call_stack[-1].source_path if self.call_stack else self.entry_source
        decl = (self.static_functions.get(source, {}).get(key)
                or self.functions.get(key) or self.user_functions.get(key))
        if decl is not None:
            frame = Frame(self.name_policy.key(decl.name), source_path=getattr(decl, "source_path", None))
            frame.arg_count = len(args)
            for i, param in enumerate(decl.params):
                frame.locals[self.name_policy.key(param)] = args[i] if i < len(args) else None
            self.call_stack.append(frame)
            try:
                self.exec_block(decl.body)
                result = None
            except ReturnSignal as r:
                result = r.value
            finally:
                self.call_stack.pop()
            return result

        if upper in self.builtins:
            # Uma nativa que grava em argumento @ (FreeObj, ou XmlParser no AdvPLab) se marca
            # com accepts_references = True e recebe o VariableReference.
            builtin = self.builtins[upper]
            if (not getattr(builtin, "accepts_references", False)
                    and any(isinstance(arg, VariableReference) for arg in args)):
                raise AdvPLRuntimeError(
                    f"Passagem por referência não suportada pela função nativa '{name}'"
                )
            return self.builtins[upper](args)

        # se o nome chamado não é FUNCTION nem nativa, mas é o nome de uma
        # CLASS (ex.: Pessoa()), retorna uma instância "crua" da classe.
        # O padrão real do AdvPL: X() cria a instância, e :New(...) inicializa.
        if key in self.classes:
            return self.instantiate(key)

        raise AdvPLRuntimeError(f"Função '{name}' não encontrada")

    def attribute_key(self, obj, name):
        """Atributos criados pelo runtime (Error:Description, nos de XML) guardam o nome
        completo; os declarados no fonte seguem o perfil de nomes."""
        upper = name.upper()
        return upper if upper in obj.attrs else self.name_policy.key(name)

    # --- classes e métodos (etapa 4) ---
    def class_chain(self, class_name_upper):
        """Do mais específico (folha) até o mais genérico (raiz), seguindo FROM."""
        chain = []
        cur = class_name_upper
        while cur and cur in self.classes:
            chain.append(cur)
            parent = self.classes[cur].parent
            cur = self.name_policy.key(parent) if parent else None
        return chain

    def instantiate(self, class_name_upper):
        decl = self.classes[class_name_upper]
        obj = AdvPLObject(decl.name)
        for cname in reversed(self.class_chain(class_name_upper)):  # raiz -> folha
            for field in self.classes[cname].data_fields:
                obj.attrs[self.name_policy.key(field)] = None
        return obj

    def call_method(self, obj, method_name, args):
        if isinstance(obj, NativeObject):
            return obj.native_call(self, method_name, args)
        upper_method = self.name_policy.key(method_name)
        for cname in self.class_chain(self.name_policy.key(obj.class_name)):
            key = (cname, upper_method)
            if key in self.methods:
                decl = self.methods[key]
                frame = Frame(f"{cname}.{upper_method}", self_obj=obj, source_path=getattr(decl, "source_path", None))
                frame.arg_count = len(args)
                for i, param in enumerate(decl.params):
                    frame.locals[self.name_policy.key(param)] = args[i] if i < len(args) else None
                self.call_stack.append(frame)
                try:
                    self.exec_block(decl.body)
                    result = None
                except ReturnSignal as r:
                    result = r.value
                finally:
                    self.call_stack.pop()
                return result
        raise AdvPLRuntimeError(
            f"Método '{method_name}' não encontrado na classe '{obj.class_name}'"
        )

    # --- code blocks (etapa 4) ---
    def invoke_block(self, block, args):
        frame = Frame("(block)", source_path=block.captured_frame.source_path)
        own = {
            self.name_policy.key(param): args[i] if i < len(args) else None
            for i, param in enumerate(block.params)
        }
        frame.locals = _BlockLocals(own, block.captured_frame.locals)
        frame.arg_count = len(args)  # PCount() no bloco conta os argumentos do Eval
        self.call_stack.append(frame)
        try:
            return self.eval(block.body_expr)
        finally:
            self.call_stack.pop()

    # --- execução de comandos ---
    def exec_block(self, stmts):
        for stmt in stmts:
            self.exec_stmt(stmt)

    def exec_stmt(self, stmt):
        if isinstance(stmt, list):  # múltiplas VarDecl na mesma linha
            for s in stmt:
                self.exec_stmt(s)
            return

        if isinstance(stmt, VarDecl):
            value = self.eval(stmt.expr) if stmt.expr is not None else None
            self.declare(stmt.kind, stmt.name, value)

        elif isinstance(stmt, Assign):
            self.perform_assign(stmt)

        elif isinstance(stmt, TryStmt):
            self.exec_try(stmt)

        elif isinstance(stmt, If):
            for cond, body in stmt.branches:
                if truthy(self.eval(cond)):
                    self.exec_block(body)
                    return
            if stmt.else_body is not None:
                self.exec_block(stmt.else_body)

        elif isinstance(stmt, CaseStmt):
            for cond, body in stmt.branches:
                if truthy(self.eval(cond)):
                    self.exec_block(body)
                    return
            if stmt.otherwise_body is not None:
                self.exec_block(stmt.otherwise_body)

        elif isinstance(stmt, TransactionStmt):
            self.begin_transaction()
            try:
                self.exec_block(stmt.body)
            except ThrownException:
                pass  # BREAK: segue para depois do END TRANSACTION
            except BaseException:
                self.abort_transaction()
                raise
            self.end_transaction()

        elif isinstance(stmt, SequenceStmt):
            try:
                self.exec_block(stmt.body)
            except ThrownException as e:
                if stmt.recover_var:
                    self.assign_existing(stmt.recover_var, e.value)
                self.exec_block(stmt.recover_body)
            except (AdvPLRuntimeError, ZeroDivisionError, TypeError,
                     ValueError, IndexError) as e:
                if stmt.recover_var:
                    err_obj = AdvPLObject("ERROR")
                    err_obj.attrs["DESCRIPTION"] = str(e)
                    self.assign_existing(stmt.recover_var, err_obj)
                self.exec_block(stmt.recover_body)

        elif isinstance(stmt, ForLoop):
            start = self.eval(stmt.start)
            end = self.eval(stmt.end)
            step = self.eval(stmt.step) if stmt.step is not None else 1
            self.assign_or_declare_loopvar(stmt.var, start)
            while (step > 0 and self.lookup(stmt.var) <= end) or \
                  (step < 0 and self.lookup(stmt.var) >= end):
                try:
                    self.exec_block(stmt.body)
                except LoopSignal:
                    pass
                except ExitSignal:
                    break
                self.assign_existing(stmt.var, self.lookup(stmt.var) + step)

        elif isinstance(stmt, WhileLoop):
            while truthy(self.eval(stmt.cond)):
                try:
                    self.exec_block(stmt.body)
                except LoopSignal:
                    continue
                except ExitSignal:
                    break

        elif isinstance(stmt, Return):
            value = self.eval(stmt.expr) if stmt.expr is not None else None
            raise ReturnSignal(value)

        elif isinstance(stmt, PrintStmt):
            parts = [to_display(self.eval(e)) for e in stmt.exprs]
            text = " ".join(parts)
            if stmt.newline:
                print(text)
            else:
                print(text, end="")

        elif isinstance(stmt, LoopStmt):
            raise LoopSignal()

        elif isinstance(stmt, ExitStmt):
            raise ExitSignal()

        elif isinstance(stmt, ExprStmt):
            self.eval(stmt.expr)

        else:
            raise AdvPLRuntimeError(f"Comando não suportado: {type(stmt).__name__}")

    def perform_assign(self, stmt):
        value = self.eval(stmt.expr)
        try:
            if stmt.op == "+=":
                value = self.apply_binop("+", self.eval(stmt.target), value)
            elif stmt.op == "-=":
                value = self.apply_binop("-", self.eval(stmt.target), value)
        except AdvPLRuntimeError as error:
            if error.line is None:
                error.line = getattr(stmt.target, "line", None)
            raise
        self.assign_target(stmt.target, value)
        return value

    @staticmethod
    def error_object(error):
        err_obj = AdvPLObject("ERROR")
        err_obj.attrs["DESCRIPTION"] = str(error)
        return err_obj

    def exec_try(self, stmt):
        try:
            try:
                self.exec_block(stmt.body)
            except ThrownException as e:
                if stmt.catch_body is None:
                    raise
                if stmt.catch_var:
                    self.assign_existing(stmt.catch_var, e.value)
                self.exec_block(stmt.catch_body)
            except (AdvPLRuntimeError, ZeroDivisionError, TypeError,
                    ValueError, IndexError) as e:
                if stmt.catch_body is None:
                    raise
                if stmt.catch_var:
                    self.assign_existing(stmt.catch_var, self.error_object(e))
                self.exec_block(stmt.catch_body)
        finally:
            if stmt.finally_body is not None:
                self.exec_block(stmt.finally_body)

    def assign_or_declare_loopvar(self, name, value):
        # a variável do FOR normalmente já foi declarada com LOCAL antes;
        # se não foi, cria como PRIVATE implicitamente (mesma regra de sempre)
        self.assign_existing(name, value)

    def assign_target(self, target, value):
        if isinstance(target, Identifier):
            self.assign_existing(target.name, value)
        elif isinstance(target, Index):
            container = self.eval(target.target)
            idx = self.eval(target.index_expr)
            try:
                if isinstance(container, NativeObject) and hasattr(container, "set_item"):
                    container.set_item(idx, value)
                    return
                container[self.array_index(container, idx)] = value
            except AdvPLRuntimeError as error:
                if error.line is None:
                    error.line = getattr(target, "line", None)
                raise
        elif isinstance(target, MemberAccess):
            obj = self.eval(target.target)
            if not isinstance(obj, AdvPLObject):
                raise AdvPLRuntimeError("Tentativa de atribuir atributo em valor que não é objeto")
            obj.attrs[self.attribute_key(obj, target.name)] = value
        else:
            raise AdvPLRuntimeError("Alvo de atribuição inválido")

    # --- avaliação de expressões ---
    def eval(self, node):
        try:
            return self._eval(node)
        except AdvPLRuntimeError as error:
            if error.line is None:
                error.line = getattr(node, "line", None)
            if self._error_block is not None and not self._handling_error and not getattr(error, "handler_dispatched", False):
                error.handler_dispatched = True
                error_object = AdvPLObject("ERROR")
                error_object.attrs["DESCRIPTION"] = str(error)
                self._handling_error = True
                try:
                    self.invoke_block(self._error_block, [error_object])
                finally:
                    self._handling_error = False
            raise

    @staticmethod
    def array_index(container, idx):
        if not isinstance(container, list):
            raise AdvPLRuntimeError(
                f"Acesso por índice exige array; recebido {advpl_type(container)}"
            )
        if not is_number(idx) or not float(idx).is_integer():
            raise AdvPLRuntimeError(
                f"Índice de array deve ser numérico inteiro; recebido {advpl_type(idx)}"
            )
        index = int(idx)
        if index < 1 or index > len(container):
            raise AdvPLRuntimeError(
                f"Índice {index} fora dos limites do array (1..{len(container)})"
            )
        return index - 1

    def _eval(self, node):
        if isinstance(node, Literal):
            return node.value

        if isinstance(node, Identifier):
            return self.lookup(node.name)

        if isinstance(node, ArrayLiteral):
            return [self.eval(e) for e in node.elements]

        if isinstance(node, Index):
            container = self.eval(node.target)
            idx = self.eval(node.index_expr)
            if isinstance(container, NativeObject) and hasattr(container, "get_item"):
                return container.get_item(idx)
            return container[self.array_index(container, idx)]

        if isinstance(node, AssignExpr):
            return self.perform_assign(node)

        if isinstance(node, ExprList):
            result = None
            for expr in node.exprs:
                result = self.eval(expr)
            return result

        if isinstance(node, Call):
            if node.name.upper() == "IIF" and len(node.args) == 3:
                # IIf avalia so o ramo escolhido, como no AdvPL: em
                # {|u| IIf(PCount() > 0, cVar := u, cVar)} a atribuicao so roda com argumento.
                chosen = node.args[1] if truthy(self.eval(node.args[0])) else node.args[2]
                return self.eval(chosen)
            args = [self.eval_argument(a) for a in node.args]
            return self.call_function(node.name, args)

        if isinstance(node, ReferenceArg):
            raise AdvPLRuntimeError("'@' só pode ser usado em argumento de função")

        if isinstance(node, UnaryOp):
            value = self.eval(node.expr)
            if node.op == "-":
                if not is_number(value):
                    raise AdvPLRuntimeError(
                        f"Operador unário '-' exige numérico; recebido {advpl_type(value)}"
                    )
                return -value
            if node.op == "+":
                if not is_number(value):
                    raise AdvPLRuntimeError(
                        f"Operador unário '+' exige numérico; recebido {advpl_type(value)}"
                    )
                return value
            if node.op == "NOT":
                return not truthy(value)
            raise AdvPLRuntimeError(f"Operador unário desconhecido: {node.op}")

        if isinstance(node, BinOp):
            if node.op == "AND":
                return truthy(self.eval(node.left)) and truthy(self.eval(node.right))
            if node.op == "OR":
                return truthy(self.eval(node.left)) or truthy(self.eval(node.right))
            left = self.eval(node.left)
            right = self.eval(node.right)
            return self.apply_binop(node.op, left, right)

        if isinstance(node, MemberAccess):
            obj = self.eval(node.target)
            if not isinstance(obj, AdvPLObject):
                raise AdvPLRuntimeError("Acesso de membro em valor que não é objeto")
            upper = self.attribute_key(obj, node.name)
            if upper not in obj.attrs:
                raise AdvPLRuntimeError(
                    f"Atributo '{node.name}' não existe em objetos da classe '{obj.class_name}'"
                )
            return obj.attrs[upper]

        if isinstance(node, MethodCall):
            obj = self.eval(node.target)
            args = [self.eval_argument(a) for a in node.args]
            return self.call_method(obj, node.name, args)

        if isinstance(node, BlockLiteral):
            return AdvPLBlock(node.params, node.body, self.call_stack[-1])

        raise AdvPLRuntimeError(f"Nó de expressão não suportado: {type(node).__name__}")

    def apply_binop(self, op, left, right):
        if op == "$":
            if not isinstance(left, str) or not isinstance(right, str):
                raise AdvPLRuntimeError("Operador '$' espera dois textos")
            return left in right
        if op in ("+", "-") and isinstance(left, AdvPLDate) and is_number(right):
            if not float(right).is_integer():
                raise AdvPLRuntimeError("Calculo com data exige numero inteiro de dias")
            try:
                return left.shift(int(right) if op == "+" else -int(right))
            except (ValueError, OverflowError) as exc:
                raise AdvPLRuntimeError("Data fora do intervalo suportado") from exc
        if op == "+" and is_number(left) and isinstance(right, AdvPLDate):
            return self.apply_binop(op, right, left)
        if op == "-" and isinstance(left, AdvPLDate) and isinstance(right, AdvPLDate):
            return left.ordinal - right.ordinal
        if op == "+":
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if is_number(left) and is_number(right):
                return left + right
            if isinstance(left, str) or isinstance(right, str):
                hint = " Use cValToChar() para converter o número." if is_number(left) or is_number(right) else ""
                raise AdvPLRuntimeError(
                    f"Não é possível concatenar {advpl_type(left)} com {advpl_type(right)} "
                    f"usando '+'.{hint}"
                )
            raise AdvPLRuntimeError(
                f"Operador '+' exige dois numéricos ou dois caracteres; "
                f"recebidos {advpl_type(left)} e {advpl_type(right)}"
            )
        if op in ("-", "*", "/", "%", "**"):
            if not is_number(left) or not is_number(right):
                raise AdvPLRuntimeError(
                    f"Operador '{op}' exige operandos numericos; "
                    f"recebidos {advpl_type(left)} e {advpl_type(right)}"
                )
            if op == "-":
                return left - right
            if op == "*":
                return left * right
            if op == "/":
                if right == 0:
                    raise AdvPLRuntimeError("Divisão por zero no operador '/'")
                return left / right
            if right == 0:
                if op == "%":
                    raise AdvPLRuntimeError("Operador '%': modulo por zero")
            if op == "%":
                return left % right
            return left ** right
        if op == "==":
            return left == right
        if op == "<>":
            return left != right
        if op in ("<", ">", "<=", ">="):
            if not ((is_number(left) and is_number(right)) or
                    (isinstance(left, str) and isinstance(right, str)) or
                    (isinstance(left, AdvPLDate) and isinstance(right, AdvPLDate))):
                raise AdvPLRuntimeError(
                    f"Comparação '{op}' exige tipos compatíveis; "
                    f"recebidos {advpl_type(left)} e {advpl_type(right)}"
                )
            return {"<": lambda: left < right, ">": lambda: left > right,
                    "<=": lambda: left <= right, ">=": lambda: left >= right}[op]()
        raise AdvPLRuntimeError(f"Operador binário desconhecido: {op}")

    # --- biblioteca padrão mínima ---
    def _build_builtins(self):
        def b_len(args):
            if not args or not isinstance(args[0], (str, list)):
                received = advpl_type(args[0]) if args else "nenhum argumento"
                raise AdvPLRuntimeError(
                    f"Len: esperado caractere ou array; recebido {received}"
                )
            v = args[0]
            return len(v)

        def b_substr(args):
            s, start, *rest = args
            length = rest[0] if rest else len(s) - start + 1
            start = int(start)
            if start < 1:
                start = 1
            return s[start - 1: start - 1 + int(length)]

        def b_alltrim(args):
            if not args or not isinstance(args[0], str):
                received = advpl_type(args[0]) if args else "nenhum argumento"
                raise AdvPLRuntimeError(
                    f"AllTrim: esperado caractere; recebido {received}"
                )
            return args[0].strip()

        def b_upper(args):
            if not args or not isinstance(args[0], str):
                received = advpl_type(args[0]) if args else "nenhum argumento"
                raise AdvPLRuntimeError(
                    f"Upper: esperado caractere; recebido {received}"
                )
            return args[0].upper()

        def b_lower(args):
            if not args or not isinstance(args[0], str):
                received = advpl_type(args[0]) if args else "nenhum argumento"
                raise AdvPLRuntimeError(
                    f"Lower: esperado caractere; recebido {received}"
                )
            return args[0].lower()

        def b_cvaltochar(args):
            v = args[0]
            if isinstance(v, AdvPLDate):
                return self.builtins["DTOC"]([v])
            if v is None:
                return ""
            if isinstance(v, bool):
                return ".T." if v else ".F."
            if isinstance(v, float) and v.is_integer():
                return str(int(v))
            if isinstance(v, (int, float)):
                return str(v)
            if isinstance(v, str):
                return v
            raise AdvPLRuntimeError("cValToChar: tipo não suportado")

        def b_val(args):
            if not args or not isinstance(args[0], str):
                raise AdvPLRuntimeError("Val: esperado argumento caractere")
            s = args[0].strip()
            try:
                if "." in s:
                    return float(s)
                return int(s)
            except ValueError:
                return 0

        def b_space(args):
            return " " * int(args[0])

        def b_padr(args):
            s, size = args[0], int(args[1])
            return s[:size].ljust(size)

        def b_padl(args):
            s, size = args[0], int(args[1])
            return s[:size].rjust(size)

        def b_aadd(args):
            if len(args) < 2 or not isinstance(args[0], list):
                received = advpl_type(args[0]) if args else "nenhum argumento"
                raise AdvPLRuntimeError(
                    f"AAdd: esperado array e valor; primeiro argumento é {received}"
                )
            arr, value = args[0], args[1]
            arr.append(value)
            return value

        def b_asize(args):
            arr, size = args[0], int(args[1])
            if size < len(arr):
                del arr[size:]
            else:
                arr.extend([None] * (size - len(arr)))
            return arr

        def b_alen(args):
            return len(args[0])

        def b_valtype(args):
            v = args[0]
            if isinstance(v, AdvPLDate):
                return "D"
            if isinstance(v, AdvPLBlock):
                return "B"
            if getattr(v, "advpl_valtype", None):
                return v.advpl_valtype
            if isinstance(v, AdvPLObject):
                return "O"
            if v is None:
                return "U"
            if isinstance(v, bool):
                return "L"
            if isinstance(v, (int, float)):
                return "N"
            if isinstance(v, str):
                return "C"
            if isinstance(v, list):
                return "A"
            return "U"

        def b_empty(args):
            v = args[0]
            if isinstance(v, AdvPLDate):
                return v.ordinal == 0
            if v is None:
                return True
            if isinstance(v, (int, float)):
                return v == 0
            if isinstance(v, str):
                return v.strip() == ""
            if isinstance(v, list):
                return len(v) == 0
            if isinstance(v, bool):
                return v is False
            return False

        def b_iif(args):
            if len(args) != 3:
                raise AdvPLRuntimeError("IIf espera 3 argumentos")
            return args[1] if truthy(args[0]) else args[2]

        def b_round(args):
            v, decimals = args[0], int(args[1])
            return round(v, decimals)

        def b_int(args):
            return int(args[0])

        def b_abs(args):
            return abs(args[0])

        def b_max(args):
            return max(args[0], args[1])

        def b_min(args):
            return min(args[0], args[1])

        def b_eval(args):
            block, rest = args[0], args[1:]
            return self.invoke_block(block, rest)

        def b_userexception(args):
            msg = args[0] if args else ""
            err_obj = AdvPLObject("ERROR")
            err_obj.attrs["DESCRIPTION"] = msg
            raise ThrownException(err_obj)

        def b_throw(args):
            value = args[0] if args else None
            raise ThrownException(value)

        builtins = {
            "LEN": b_len,
            "SUBSTR": b_substr,
            "ALLTRIM": b_alltrim,
            "UPPER": b_upper,
            "LOWER": b_lower,
            "CVALTOCHAR": b_cvaltochar,
            "VAL": b_val,
            "SPACE": b_space,
            "PADR": b_padr,
            "PADL": b_padl,
            "AADD": b_aadd,
            "ASIZE": b_asize,
            "ALEN": b_alen,
            "VALTYPE": b_valtype,
            "EMPTY": b_empty,
            "IIF": b_iif,
            "ROUND": b_round,
            "INT": b_int,
            "ABS": b_abs,
            "MAX": b_max,
            "MIN": b_min,
            "EVAL": b_eval,
            "USEREXCEPTION": b_userexception,
            "THROW": b_throw,
        }
        builtins.update(build_utilities(self))
        return builtins


# ---------- helpers ----------

def truthy(value):
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value != ""
    if isinstance(value, list):
        return len(value) > 0
    return True


def to_display(value):
    if value is None:
        return "NIL"
    if isinstance(value, bool):
        return ".T." if value else ".F."
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, list):
        return "{" + ", ".join(to_display(v) for v in value) + "}"
    if hasattr(value, "display"):
        return value.display()
    if isinstance(value, AdvPLObject):
        return f"<Objeto {value.class_name}>"
    return str(value)


def run_source(source, entry="MAIN", args=None, name_profile="modern"):
    program = parse_source(source)
    interpreter = Interpreter(program, name_profile=name_profile)
    return interpreter.run(entry, args)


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

    Private cMsg := "definida em Main"
    ? "Chamando MostraPrivate..."
    MostraPrivate()

    ? "AllTrim teste:", AllTrim("  espacos  ")
    ? "ValType nTotal:", ValType(nTotal)

Return NIL

Function MostraPrivate()
    ? "Dentro de MostraPrivate, cMsg =", cMsg
Return NIL
'''
    run_source(exemplo)
