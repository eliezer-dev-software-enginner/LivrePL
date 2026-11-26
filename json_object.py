# json_object.py
# Classe nativa JsonObject do AdvPL/TLPP.
#
# Comportamento seguido (TDN, classe JsonObject):
#   - JsonObject():New() cria um objeto vazio; ValType() devolve "J";
#   - oJson["chave"] le ou grava; chave ausente devolve Nil; chaves diferenciam
#     maiusculas de minusculas;
#   - FromJson(cJson) devolve Nil em sucesso e o texto do erro em falha; um array
#     na raiz nao e aceito (o JsonObject representa um objeto);
#   - ToJson() devolve o texto JSON compacto.

import json

if __package__:
    from .interpreter import AdvPLRuntimeError, NativeObject, VariableReference, is_number
    from .advpl_date import AdvPLDate
else:
    from interpreter import AdvPLRuntimeError, NativeObject, VariableReference, is_number
    from advpl_date import AdvPLDate


def _json_type(value):
    if value is None:
        return "U"
    if isinstance(value, bool):
        return "L"
    if is_number(value):
        return "N"
    if isinstance(value, str):
        return "C"
    if isinstance(value, list):
        return "A"
    if isinstance(value, JsonObject):
        return "J"
    return "U"


def to_plain(value, path="valor"):
    """Converte valores AdvPL para tipos JSON do Python."""
    if value is None or isinstance(value, (bool, str)):
        return value
    if is_number(value):
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value
    if isinstance(value, list):
        return [to_plain(item, f"{path}[{index}]") for index, item in enumerate(value, 1)]
    if isinstance(value, JsonObject):
        return {key: to_plain(item, f"{path}.{key}") for key, item in value.data.items()}
    if isinstance(value, AdvPLDate):
        raise AdvPLRuntimeError(
            f"ToJson: {path} e uma data; converta com DToS() ou FwTimeStamp() antes de serializar"
        )
    raise AdvPLRuntimeError(f"ToJson: {path} tem tipo nao serializavel em JSON")


def from_plain(value):
    if isinstance(value, dict):
        result = JsonObject()
        result.data = {key: from_plain(item) for key, item in value.items()}
        return result
    if isinstance(value, list):
        return [from_plain(item) for item in value]
    return value


def dumps(value):
    return json.dumps(to_plain(value), ensure_ascii=False, separators=(",", ":"))


class JsonObject(NativeObject):
    advpl_valtype = "J"

    def __init__(self):
        super().__init__("JSONOBJECT")
        self.data = {}

    @staticmethod
    def _key(name, key):
        if not isinstance(key, str):
            raise AdvPLRuntimeError(f"JsonObject: {name} espera chave caractere")
        return key

    def get_item(self, key):
        return self.data.get(self._key("indice", key))

    def set_item(self, key, value):
        self.data[self._key("indice", key)] = value

    def display(self):
        return dumps(self)

    def from_json(self, text):
        if not isinstance(text, str):
            return "FromJson espera texto JSON"
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as error:
            return f"JSON invalido na linha {error.lineno}, coluna {error.colno}: {error.msg}"
        if not isinstance(parsed, dict):
            return "JSON da raiz deve ser um objeto"
        self.data = from_plain(parsed).data
        return None

    def native_call(self, interpreter, method_name, args):
        method = method_name.upper()
        values = [arg.get() if isinstance(arg, VariableReference) else arg for arg in args]
        if method == "NEW":
            return self
        if method == "FROMJSON":
            return self.from_json(values[0] if values else None)
        if method == "TOJSON":
            return dumps(self)
        if method == "GETNAMES":
            return list(self.data)
        if method == "HASPROPERTY":
            return self._key("HasProperty", values[0] if values else None) in self.data
        if method == "DELNAME":
            key = self._key("DelName", values[0] if values else None)
            return self.data.pop(key, _MISSING) is not _MISSING
        if method == "GETJSONOBJECT":
            return self.get_item(values[0] if values else None)
        if method == "GETJSONTEXT":
            key = self._key("GetJsonText", values[0] if values else None)
            if key not in self.data:
                return "null"
            value = self.data[key]
            return value if isinstance(value, str) else dumps(value)
        if method == "GETJSONVALUE":
            key = self._key("GetJsonValue", values[0] if values else None)
            found = key in self.data
            value = self.data.get(key)
            if len(args) > 1 and isinstance(args[1], VariableReference):
                args[1].set(value)
            if len(args) > 2 and isinstance(args[2], VariableReference):
                args[2].set(_json_type(value))
            return found
        return super().native_call(interpreter, method_name, args)


_MISSING = object()


def build_json_builtins():
    return {"JSONOBJECT": lambda args: JsonObject()}
