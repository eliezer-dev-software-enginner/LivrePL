# CONTEXT.md — Informações do projeto e rotina de trabalho

## Sobre este arquivo

Este arquivo guarda o contexto permanente do projeto para que, **em toda sessão nova**, o assistente consulte:

1. `README.md` — visão geral, funcionalidades e como testar
2. `CONTEXT.md` — este arquivo: arquitetura, rotina de trabalho e convenções
3. Os arquivos de código-fonte do projeto (`lexer.py`, `parser.py`, `interpreter.py`, `main.py`, `preprocessor.py`)

## O que é o projeto

Interpretador/executor de código AdvPL (linguagem do ERP Protheus/TOTVS) feito em Python, sem AppServer, licença ou banco de dados. Roda scripts `.prw` diretamente no terminal.

- Repositório remoto: `git@github.com:eliezer-dev-software-enginner/LivrePL.git` (branch `main`)
- Plataforma: Windows, shell PowerShell

## Arquitetura (fluxo de dados)

```
arquivo.prw
   -> preprocessor.py   (#define / #include — roda antes do lexer)
   -> lexer.py          (Etapa 1: tokenizador -> lista de Token)
   -> parser.py         (Etapa 2: parser recursivo descendente -> AST)
   -> interpreter.py    (Etapas 3+4: tree-walking executor)
```

- `source_loader.py` — descoberta recursiva de //usePrw e compilacao por fonte com escopo STATIC.
- `main.py` — CLI: `livrepl [--run] arquivo.prw [FuncaoDeEntrada] [--arg TEXTO ... | --args-json '[...]'] [--name-profile modern|legacy10] [--ast]`. `--run` e um alias opcional compativel com o AdvPLab; caminhos em subdiretorios sao aceitos. Entry point padrao e `MAIN`.
- `diagnostics.py` — formata erros conhecidos da CLI sem traceback e usa vermelho apenas em terminal interativo; `NO_COLOR` desativa ANSI. A API `run_file()` continua propagando excecoes para consumidores Python.
- `docs/` — documentação detalhada de cada etapa e dos adendos/correções.
- `.github/workflows/pull-request.yml` — testes de pull request em Python 3.8 e 3.12.
- `.agents/skills/livrepl/SKILL.md` — orientacao reutilizavel para agentes que alteram a linguagem.

## Funcionalidades implementadas

- Tipos: caracter, numérico, lógico, array, NIL, code block
- Controle de fluxo: IF/ELSEIF/ELSE, FOR..TO..STEP/NEXT, DO WHILE/ENDDO, WHILE/ENDDO, DO CASE, BEGIN SEQUENCE/RECOVER, `BREAK` como comando, TRY/CATCH/FINALLY/ENDTRY (TLPP, `TryStmt`)
- Escopo: LOCAL, PRIVATE (dinâmico), PUBLIC, STATIC (persistente). STATIC antes da primeira funcao e de arquivo: `Program.file_statics` (lista; dict por fonte no carregador) e `Interpreter.file_statics`, procurado depois do STATIC da funcao e antes de PRIVATE
- `TryException`/`CatchException [Using x]`/`EndException` do `TRYEXCEPTION.CH` (e as formas com espaco) viram o mesmo `TryStmt` do TRY/CATCH; sem `CatchException`, o erro e descartado
- `x++`, `++x`, `x--`, `--x` (inclusive `a[i]++`) como comando: `Assign` com `+=`/`-=` 1
- Pre-processador: diretivas viram linha vazia (numeracao preservada), comentario no fim do `#define` e descartado e o valor e substituido literalmente (barra invertida nao e escape de regex)
- OOP: CLASS/DATA/METHOD, herança simples (FROM), SELF, `::attr`, `obj:Metodo()`
- Code blocks `{|x| expr}` e `{|| e1, e2}` (`ExprList`) com `Eval()`; o frame do bloco usa `_BlockLocals`: parametros proprios e demais locais lidos e gravados no frame de origem
- Atribuicao como expressao (`AssignExpr`), usada em condicoes e blocos
- Anotacoes TLPP antes de funcoes (`Annotation` em `FunctionDecl.annotations`), argumentos literais posicionais ou nomeados
- Objetos nativos (`NativeObject.native_call`) e `JsonObject` (`json_object.py`), com indexacao por texto e `ValType` `J`; palavras reservadas aceitas como nome de metodo/atributo
- Exceções: `UserException(cMsg)` e `Throw(valor)` capturadas por `RECOVER USING x`
- Exceções internas do interpretador convertidas em objeto `ERROR` com `:Description`
- `User Function` como prefixo opcional de `FUNCTION`
- `@nome` passa variavel por referencia a funcoes/metodos AdvPL definidos no fonte; alteracoes do parametro atualizam o escopo de origem. Funcoes nativas nao recebem `@`.
- Chamadas de funcoes/metodos aceitam posicoes de argumento vazias entre virgulas, representadas como `NIL` na AST.
- `Default v := x [, vN := xN]` (comando do `protheus.ch`/`common.ch`) e reconhecido pelo parser e expandido em `If v == NIL / v := x / EndIf` por variavel, com a linha do comando; `x` so e avaliado quando falta o valor. Uma variavel chamada `Default` continua valendo (`Default := 1`).
- Operador `%` de modulo, com precedencia de multiplicacao/divisao; argumentos opcionais da entrada via `--args-json`.
- `--arg` passa cada parametro como texto, sem exigir aspas JSON internas do shell; `Val()` rejeita valores nao textuais com `AdvPLRuntimeError`.
- `naming.py` centraliza os perfis de nomes: `modern` conserva o identificador completo; `legacy10` usa dez caracteres significativos e `U_` mais oito para funcoes de usuario, detectando colisoes de declaracoes.
- 77 funcoes nativas (ASort, IsDigit, IsAlpha e DecodeUTF8 em 02/12/2026), inventariadas em `docs/biblioteca-padrao.md`. `standard_library.py` centraliza os utilitarios independentes de Protheus; `advpl_date.py` implementa datas tipadas, inclusive vazias. O TestLab herda esses utilitarios e sobrescreve o relogio e os arquivos para manter os fixtures deterministas.

## Convenções de código

- Sem comentários no código, salvo se o usuário pedir
- Nomes de builtins e palavras reservadas sempre em MAIÚSCULAS
- Variáveis AdvPL são case-insensitive (normalizadas via `.upper()`)
- Arrays AdvPL são 1-based
- Não usar emojis em arquivos
- Erros internos propagam como `AdvPLRuntimeError`
- Erros comuns de expressao incluem linha de origem e tipos AdvPL; a CLI deixa a excecao propagar e o Python imprime traceback. Cobertura em `tests/test_runtime_diagnostics.py`.

## Rotina do assistente em uma correção nova

Quando chega um novo arquivo `.md` em `docs/` descrevendo uma correção/etapa:

1. Ler o `.md` novo inteiro
2. Comparar com o código atual (ler `lexer.py`/`parser.py`/`interpreter.py` e/ou `main.py` conforme o alvo)
3. Aplicar exatamente o que o `.md` especifica (código, registro de builtin, etc.)
4. Rodar o teste real descrito no `.md` e confirmar a saída esperada
5. Rodar regressão básica: `python main.py exemplos/ola.prw`, `python main.py exemplos/todas-etapas.prw`, `python interpreter.py`
6. Atualizar o `README.md` se a correção muda funcionalidades/testes/listas (ex.: contagem de nativas)
7. Registrar a alteração em `DECISIONS.md`
8. Fazer commit (só quando o usuário pedir) e push

## Formatação de texto

O usuário escreve sem acentos. Manter o mesmo estilo nos arquivos (sem acentos) a menos que seja necessário.

## Documentacao e contribuicao

Toda mudanca nova deve atualizar a documentacao pertinente em `docs/`. `CONTEXT.md` consolida o estado atual, `DECISIONS.md` registra decisoes duradouras e documentos tecnicos explicam desenho, compatibilidade e limites.

O README permanece a entrada publica e portatil para instalacao e uso. Historico de implementacao, caminhos absolutos, arquivos locais, configuracao da maquina e notas de sessao ficam em `docs/`, `AGENTS.md` ou `docs/contributing.md`.

Pull requests executam a suite em Python 3.8 e 3.12 sem depender do ambiente local. A skill do projeto pode ser instalada a partir de `.agents/skills/livrepl/SKILL.md`; os comandos estao em `docs/contributing.md`.
