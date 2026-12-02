# preprocessor.py
# Pré-processador simples (escopo v1 do documento de escopo):
#   - #define NOME valor  -> substituição simples de constantes
#   - #include "..."      -> no-op (não simulamos os .ch completos)
#   - #command / #xtranslate -> fora do escopo v1, linhas são removidas
#
# Roda ANTES do lexer. Substituições são best-effort (por palavra, sem
# analisar se a palavra está dentro de uma string). As linhas de diretiva viram
# linhas vazias, para os erros apontarem a linha certa do fonte original.

import re

_DEFINE_RE = re.compile(
    r"^\s*#\s*define\s+([A-Za-z_][A-Za-z0-9_]*)\b\s*(.*)$",
    re.IGNORECASE,
)
_INCLUDE_RE = re.compile(r"^\s*#\s*include\b", re.IGNORECASE)
_COMMAND_RE = re.compile(r"^\s*#\s*(command|xtranslate)\b", re.IGNORECASE)


def _strip_comment(value: str) -> str:
    """Tira o comentario // ou /* */ do fim do valor de um #define, fora de strings."""
    quote = None
    for index, char in enumerate(value):
        if quote:
            if char == quote:
                quote = None
        elif char in ("'", '"'):
            quote = char
        elif value.startswith("//", index) or value.startswith("/*", index):
            return value[:index].rstrip()
    return value


def preprocess(source: str) -> str:
    defines = {}
    out_lines = []

    for raw in source.splitlines():
        m = _DEFINE_RE.match(raw)
        if m:
            name = m.group(1)
            value = _strip_comment(m.group(2).strip())
            defines[name.upper()] = value
            out_lines.append("")
            continue
        if _INCLUDE_RE.match(raw) or _COMMAND_RE.match(raw) or raw.lstrip().startswith("#"):
            # include, #command fora do escopo v1, diretiva nao reconhecida ou
            # comentario '#...': a linha fica vazia
            out_lines.append("")
            continue
        out_lines.append(raw)

    text = "\n".join(out_lines)

    for name, value in defines.items():
        # Substituicao literal: um valor com barra invertida ("\\spool\\") nao e modelo de regex.
        text = re.sub(rf"\b{name}\b", lambda _match, value=value: value, text, flags=re.IGNORECASE)

    return text