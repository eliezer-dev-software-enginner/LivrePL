# AI_RULES.md — Regras do assistente de IA

## Regra 1: Commit e push liberados

Autorizacao permanente do usuario (26/11/2026, renovada em 04/12/2026): commit e push na
branch `dev` podem ser feitos a qualquer dia e horario, sem pedir de novo, depois de validar a
mudanca. A `main` e do usuario: so ele integra a `dev` nela e publica. Nao fazer push, merge
nem rebase na `main`, nem `push --force`.

Fluxo:

1. Rodar `python -m unittest discover -s tests -v` (e a regressao basica, quando a mudanca
   tocar o interpretador) e confirmar que passou
2. Conferir `git rev-parse --show-toplevel`, o remoto e a branch (deve ser a `dev`)
3. Fazer commit com mensagem clara e descritiva
4. Rodar `git push origin dev` e informar o commit enviado

Nao fazer push de mudanca com teste falhando nem de alteracoes alheias a tarefa.

## Regra 2: Commit

- Fazer commit ao concluir e validar a mudanca, sem esperar novo pedido
- Mensagem de commit concisa, no padrao do repositorio
- Stage apenas os arquivos relevantes para a mudanca
- Nunca commitar segredos/chaves

## Regra 3: Consultar contexto no inicio de toda sessao

Em toda sessao nova, consultar antes de qualquer alteracao:

1. `README.md`
2. `docs/CONTEXT.md`
3. Codigo-fonte do projeto (`lexer.py`, `parser.py`, `interpreter.py`, `main.py`, `preprocessor.py`)
4. `docs/DECISIONS.md` (historico de modificacoes)

## Regra 4: Registrar modificacoes

Toda alteracao de codigo ou arquivo do projeto deve ser registrada em `docs/DECISIONS.md` antes do commit.