# DECISIONS.md — Registro de modificacoes

Este arquivo registra todas as modificacoes realizadas no projeto. Este arquivo não é corrigido/alterado, apenas recebe entradas para ficar como histórico.

## 2026-10-05 — Comentarios apos continuacao de linha

- O lexer consome comentarios `//` depois de `;` antes de ignorar a quebra de linha. Isso desbloqueia as chamadas `AddField` do desafio1 sem alterar os fontes AdvPL.
- Testes cobrem LF/CRLF, argumentos omitidos, comentario no fim do arquivo, numeracao de linhas e preservacao de comentarios comuns e strings.
- Suite do LivrePL: 60 testes aprovados. A validacao do TRNSOL01 passa a reconhecer as 24 funcoes carregadas.

## 2026-10-05 — Utilitarios da linguagem e datas tipadas

- Migradas 21 funcoes gerais antes exclusivas do TestLab para `standard_library.py`; as integracoes de framework permanecem fora do core. O TestLab herda essas funcoes e conserva os overrides de relogio, arquivos e saida de Alert.
- `advpl_date.py` representa datas vazias e validas como tipo D. Operacoes de soma/subtracao por dias e comparacoes passam pelo interpretador, com validacao de intervalo e tipos. ValType reconhece tambem B/O e CValToChar aceita datas.
- Acrescentadas 23 funcoes depois de consultar o catalogo oficial da TOTVS e TDN; a biblioteca tem 69 nativas. O operador `$` e nativo, FreeObj aceita referencia e ErrorBlock invoca o handler nos erros de avaliacao.
- `docs/biblioteca-padrao.md` registra inventario, fontes oficiais, cobertura e limites. `exemplos/utilitarios.prw` funciona diretamente no LivrePL.
- A validacao inclui utilitarios independentes de TestLab, datas bissextas/vazias, arrays com ciclos, referencias, arquivos CP1252 reais, fixtures com data tipada e persistencia ISO sem alterar os JSON originais.
- Resultado: 88 testes do LivrePL, 110 do TestLab e 33 de integracao aprovados. Os exemplos ola/todas-etapas/utilitarios, interpreter.py e TRNSOL01 pela CLI executaram sem erro.

## 2026-09-23

### Perfis de nomes da linguagem
- Arquivos: `naming.py`, `parser.py`, `interpreter.py`, `main.py`, `README.md`, `docs/CONTEXT.md`, `tests/test_name_profiles.py`.
- O perfil `modern` permanece como padrao e nao trunca nomes, preservando os casos existentes.
- O perfil opt-in `legacy10` resolve funcoes, classes, metodos e variaveis pelos dez primeiros caracteres; `User Function` tem simbolo externo `U_` mais oito caracteres.
- Colisoes entre declaracoes de funcoes, classes, metodos ou variaveis no mesmo escopo produzem `NameCollisionError` antes da execucao. Nomes completos sao mantidos nas mensagens.
- A CLI escolhe o perfil com `--name-profile`, sem alterar a sintaxe dos fontes.

### Operador de modulo e argumentos da CLI
- Arquivos: `lexer.py`, `parser.py`, `interpreter.py`, `main.py`, `README.md`, `docs/CONTEXT.md`, `tests/test_modulo_cli.py`.
- `%` agora e reconhecido e executado como resto da divisao, com a mesma precedencia de `*` e `/`. Operandos nao numericos e modulo por zero geram erro claro.
- `--args-json` recebe um array JSON e o passa a funcao de entrada; a execucao sem argumentos permanece igual.
- Testes unitarios, exercicio real `ex5.prw` e regressao basica dos exemplos aprovados.

### Argumento textual robusto no Windows PowerShell
- Arquivos: `main.py`, `interpreter.py`, `README.md`, `docs/CONTEXT.md`, `tests/test_modulo_cli.py`.
- Em algumas invocacoes nativas do Windows PowerShell, `--args-json '["5"]'` chega ao Python como `[5]`; o fonte `ex5.prw` chama `Val(cNum)` e esperava texto.
- `--arg 5` passa explicitamente a string `"5"` e pode ser repetido para varios parametros. Nao pode ser combinado com `--args-json`.
- `Val()` agora produz erro AdvPL claro para argumento nao textual, evitando `AttributeError` Python.

## 2026-09-22

### Suporte ao TestLab: `WHILE` direto e `IIf`
- Arquivos: `parser.py`, `interpreter.py`, `README.md`
- `WHILE ... ENDDO` passa a ser aceito alem de `DO WHILE ... ENDDO`.
- `IIf(condicao, valorVerdadeiro, valorFalso)` passa a ser funcao nativa, com tres argumentos.
- Uso: interpretacao headless de fontes reais AdvPL pelo projeto irmao `advpl-testlab`.

### 04f — `NEXT x` (nome da variável após NEXT)
- Arquivo: `parser.py`, `README.md`
- `parse_for` passou a consumir opcionalmente um `IDENTIFIER` logo após `NEXT` (apenas documentacional/legibilidade, descartado sem validação)
- Teste real: FOR aninhado 3x3 com `NEXT y`/`NEXT x` e `CRLF` (doc 04f) imprimiu exatamente a saída esperada
- Regressao OK: `exemplos/ola.prw`, `exemplos/todas-etapas.prw`, `python interpreter.py`
- README.md atualizado: referencia ao doc 04f
- Ref.: `docs/interpretador-advpl-04f-next-com-variavel.md`

## 2026-09-15

### 04e — `CRLF` e `??`
- Arquivo: `interpreter.py`, `README.md`
- Constante `CRLF` (`Chr(13)+Chr(10)`) injetada em `self.globals` na criacao do `Interpreter`, disponivel em qualquer script como PUBLIC normal (sem necessidade de `#include`)
- `??` (impressao sem quebra de linha) ja era reconhecido pelo lexer/parser; confirmado com teste real descrito no doc 04e
- Teste real: script temporario do doc 04e (User Function `ex`, laco FOR gravando em `cResultado` com `CRLF` e `?? cResultado`) imprime linha a linha `1 + i = n`
- Regressao OK: `exemplos/ola.prw`, `exemplos/todas-etapas.prw`, `python interpreter.py`
- README.md atualizado: bullets de saida (`?`/`??`) e constante `CRLF`; referencia ao doc 04e
- Ref.: `docs/interpretador-advpl-04e-crlf-dois-interrogacao.md`

## 2026-09-14

### 04b — `UserException` / `Throw` no BEGIN SEQUENCE
- Arquivo: `interpreter.py`
- Nova exceção `ThrownException` (carrega o valor lancado, não só mensagem)
- Builtins novos: `USEREXCEPTION` (cria objeto `ERROR` com `:Description` e lanca) e `THROW` (lanca qualquer valor)
- `RECOVER USING x` agora distingue: `Throw`/`UserException` -> `x` recebe o valor exato; erro interno do interpretador -> `x` recebe objeto `ERROR` com `:Description`
- Exceção propaga corretamente atraves de chamadas de funcao (pilha Python)
- Ref.: `docs/interpretador-advpl-04b-userexception-throw.md`

### 04c — `USER FUNCTION`
- Arquivos: `lexer.py`, `parser.py`
- `USER` virou palavra reservada (`TokenType.USER` + `KEYWORDS`)
- `parse_function` e `is_function_start` aceitam `STATIC` ou `USER` como prefixo opcional de `FUNCTION`
- `USER FUNCTION` tratada igual a `FUNCTION` comum (sem distincao de visibilidade)
- Ref.: `docs/interpretador-advpl-04c-user-function.md`

### 04d — `cValToChar`
- Arquivo: `interpreter.py`
- Novo builtin `CVALTOCHAR`: converte qualquer valor escalar em string (numero, logico, texto); `NIL` vira `""`; array gera erro
- Biblioteca nativa passa de 23 para 24 funcoes
- Ref.: `docs/interpretador-advpl-04d-cvaltochar.md`

### Outras alteracoes
- Criado `.gitignore` (Python: `__pycache__/`, bytecode, venv, artefatos de IDE/teste)
- Criado `docs/CONTEXT.md` (contexto do projeto e rotina de trabalho)
- README.md atualizado: funcionalidades 04b/04d, contagem de nativas (21 -> 24), seção "Testar um User Function", referencia aos docs 04b/04c/04d
- Correção do README: fragmento UTF-16 (`# LivrePL`) colado no fim do arquivo foi removido (quebrava a renderizacao no GitHub)
- Subido para `origin/main` no repositório `LivrePL`

## 2026-09-23 — Diagnosticos de runtime

- Expressoes da AST passam a guardar a linha do token; `AdvPLRuntimeError` inclui `[linha N]` quando a origem e conhecida.
- Operacoes aritmeticas, concatenacao, comparacoes, indices de array e alguns builtins frequentes validam tipos e limites antes da operacao Python.
- `+` entre caractere e numerico sugere `cValToChar()`; erros exibem tipos AdvPL, nao tipos Python.
- Foram adicionados testes de regressao para erros comuns e caminhos validos. A logica do algoritmo continua responsabilidade do programa AdvPL; a numeracao pode ser deslocada por preprocessamento que remove linhas.

### Excecoes visiveis na CLI

- `main.py` nao captura mais erros de lexer, parser, nomes ou runtime do `.prw`; o Python mostra traceback e retorna codigo nao zero.
- Mensagens de uso incorreto das opcoes da CLI continuam com `[ERRO]` e codigo 2.
- Os testes foram atualizados para verificar a excecao propagada e a saida real do processo.

## 2026-09-23 — Parametros por referencia

- O lexer reconhece `@` e o parser representa `@nome` como argumento por referencia.
- O interpretador liga parametros a variaveis `LOCAL`, `PRIVATE`, `PUBLIC` ou `STATIC` do chamador; leitura, atribuicao e repasse de referencia preservam o mesmo valor de origem.
- Fora de argumentos de chamada, `@` gera erro explicito. Funcoes nativas do LivrePL ainda nao implementam parametros por referencia.
- Uma fixture propria reproduz o exercicio `ex13b.prw` sem depender do repositorio `caminho-protheus` nos testes do LivrePL.

## 2026-09-23 — Argumentos omitidos em chamadas

- O parser aceita lacunas em listas de argumentos de funcoes e metodos, inclusive quando ha comentario de bloco entre virgulas. Cada lacuna vira `Literal(None)` e mantem sua posicao.
- Testes cobrem lacunas iniciais, intermediarias e finais, chamadas sem argumentos e preservacao de erro sintatico real.
- Em `ZA1MVC.prw`, isso elimina o falso erro de sintaxe em `AddFields`; a verificacao seguinte encontra `oStruZA1` nao declarado, divergente do `oStruct` existente no proprio fonte.

## 2026-09-25 — Localizacao de declaracoes na AST

- `VarDecl` guarda a linha da palavra-chave (`LOCAL`, `STATIC`, `PRIVATE` ou `PUBLIC`), inclusive quando uma linha declara varias variaveis.
- O parser do LivrePL continua aceitando declaracoes em qualquer posicao: a ordem estrita pedida pelo usuario e politica do AdvPL TestLab, nao regra universal da linguagem conforme a documentacao TOTVS.
- Um teste proprio confirma a coordenada, sem depender do repositorio TestLab.

## 2026-10-09 — Instalacao da CLI

- pyproject.toml define o pacote livrepl e console script livrepl.main:main; __main__.py permite python -m livrepl. Sem dependencias de runtime.
- Imports relativos quando executado como pacote evitam colisao com parser.py/main.py no diretorio dos fontes; imports antigos permanecem no modo script para compatibilidade com testes e consumidores existentes.
- O comando preserva o diretorio de trabalho: fontes e I/O relativo do AdvPL continuam relativos ao terminal.
- README documenta pipx, instalacao editavel, atualizacao/remocao e ambiente virtual em Linux/PowerShell. Requisito Python corrigido para 3.8+, compativel com o empacotamento.
- --help/-h exibem a sintaxe do comando instalado. Artefatos de build e ambientes ficam ignorados pelo Git.

## 2026-10-09 — Dependencias usePrw no LivrePL

- source_loader.py descobre comentarios usePrw fora de strings/comentarios de bloco, resolve dependencias relativas recursivas e deduplica caminhos. A pasta principal delimita os fontes, seguindo o TestLab. Leitura aceita UTF-8-sig e CP1252.
- CLI compila cada unidade separadamente, preprocessa e combina funcoes publicas/classes/metodos. AST tambem inclui dependencias. Erros de parser e nomes preservam o tipo original e recebem o caminho de origem.
- Interpreter resolve Static Function pelo fonte do frame, propaga origem a metodos/code blocks e separa buckets de variaveis STATIC. run_source em memoria permanece compativel.
- Adicionados nove testes para recursao, deduplicacao/ciclos, escopo/estado STATIC, callbacks, falhas de caminhos, colisoes, comentarios e codificacoes. README documenta uso e reinstalacao.

## 2026-10-09 — Guia de instalacao completo

- README explica requisitos, clonagem por HTTPS ou download/extracao de ZIP e como localizar a pasta com pyproject.toml antes de instalar.
- Inclui preparacao de pipx em Ubuntu/Debian e Windows, PATH, uso fora do repositorio, significado de install ., atualizacao do codigo antes de reinstalar e alternativa venv sem ativacao no PowerShell.

## 2026-10-09 — Ordem do README

- Instalacao e primeiro programa executavel ficam no inicio, seguidos por exemplos, limites e FAQ.
- Arquitetura, funcionalidades detalhadas, estrutura, AST, diagnosticos, perfis de nomes e execucao interna foram agrupados ao final em Aspectos tecnicos do interpretador.
- Conteudo existente preservado, requisitos repetidos removidos e instrucoes de atualizacao simplificadas.

## 2026-10-09 — Exemplos simples com parametros

- README inclui utils.prw apos o primeiro programa, com Soma(x, y), conversao por Val(), Alert() e retorno numerico, alem de Saudacao(cSaudacao).
- Comandos com --arg e saidas esperadas permitem testar as duas funcoes no terminal. Fonte disponivel em exemplos/utils.prw.

## 2026-11-05 — CI, skill e politica de documentacao

- Pull requests executam a suite propria em Python 3.8 e 3.12, instalando o pacote em modo editavel em um runner limpo.
- `.agents/skills/livrepl/SKILL.md` distingue a base da linguagem dos recursos Protheus que pertencem ao AdvPLab; `AGENTS.md` torna a orientacao descobrivel no checkout.
- Mudancas novas atualizam `docs/`. O README fica concentrado em instalacao, uso, capacidades e limites publicos; detalhes de implementacao e conteudo local da maquina ficam na documentacao interna.
- O relato de construcao foi movido do README para `docs/project-history.md`.
- Validacao local: skill aprovada pelo validador do Codex, workflow lido como YAML, instalacao editavel limpa e 98 testes aprovados. Python 3.8 sera exercitado pelo runner porque a maquina local possui somente Python 3.12.

## 2026-11-06 — Alias --run e fontes em subdiretorios

- A CLI aceita `livrepl --run Fontes/Utils.prw Soma --arg 2`, alem da forma posicional historica sem `--run`.
- `--run` e somente um alias de interface: o carregador continua resolvendo o caminho informado e dependencias `usePrw` a partir do fonte principal.
- Um teste de processo executa um PRW criado em `Fontes/` com funcao posicional e argumento textual.

## 2026-11-06 — Diagnosticos curtos e coloridos na CLI

- Erros conhecidos de carregamento, lexer, parser, nomes e runtime sao capturados por `main()` e exibidos como `TipoDoErro: mensagem`, sem traceback Python.
- A mensagem usa vermelho somente quando `stderr` e um terminal interativo e `NO_COLOR` nao esta definido, seguindo o comportamento do AdvPLab. Saidas capturadas ou redirecionadas permanecem texto puro.
- `run_file()` preserva a excecao original para testes e consumidores Python; somente a fronteira da CLI converte a falha em diagnostico e codigo de saida 1.
- Testes cobrem runtime propagado pela API, processo sem traceback e formatacao ANSI vermelha.

## 2026-11-26 — Comando Default no parser

- **Contexto:** o agente do DGB Knowledge Hub gerou `Default nValor := 0` e o LivrePL recusou (`Esperado fim de linha`). No Protheus, `Default` é um `#xcommand` do `protheus.ch`/`common.ch`; o LivrePL ignora `#include` e não tem motor de `#xcommand` (fora do escopo v1).
- **Decisão:** reconhecer `Default` no parser, sem depender do `#include`, como já acontece com o resto da linguagem. Cada par `v := x` vira um nó `If` comum (`v == NIL` → `v := x`), com a linha do comando, entregue ao corpo por uma expansão (`_Expansion`) que não muda o formato das listas de `VarDecl`. O comando só é reconhecido em `Default <identificador> :=`; `Default := 1` continua uma atribuição à variável.
- **Por que nós existentes:** interpretador e validação semântica do AdvPLab passam a tratar o comando sem código novo. Como no Protheus, é um comando executável: no AdvPLab, que exige declarações antes dos comandos, `Default` fica depois dos `Local`.
- **Validação:** `tests/test_default_command.py` (parâmetro ausente, presente e zero; várias variáveis; avaliação preguiçosa do valor; maiúsculas; variável chamada `Default`; linha no nó) e a suíte completa.


## 2026-11-26 — Suporte de linguagem para APIs TLPP (GAP013)

- **Contexto:** o Eliezer pediu que o AdvPLab teste codigo de API; o projeto GAP013 usa `@Post(...)`, `Try/Catch`, `JsonObject`, `{|| lOk := F()}`, `Break` sem parenteses, `oDlg:End()` e `Encode64`. Tudo isso e linguagem ou classe nativa do AppServer, portanto pertence ao LivrePL; `oRest` e `FWRest` ficam no AdvPLab.
- **Decisoes:**
  - Anotacoes `@Nome(args)` no topo sao guardadas na funcao seguinte; so literais sao aceitos e anotacao sem funcao e erro de sintaxe. `@` dentro de argumentos continua sendo passagem por referencia.
  - `TRY` so e comando quando sozinho na linha (variavel chamada `Try` continua valendo). `CATCH` sem variavel e permitido; `FINALLY` roda tambem em `Return` e quando o erro sobe por falta de `CATCH`. Erros internos viram objeto `ERROR` com `:Description`, como no `RECOVER`.
  - Code blocks deixam de ser closure so de leitura: atribuicoes alteram as variaveis do frame onde o bloco foi criado (como no AdvPL); parametros do bloco ficam isolados. Muda o comportamento anterior documentado ("closure de leitura").
  - Atribuicao vale como expressao quando o lado esquerdo e variavel, indice ou membro; blocos aceitam varias expressoes separadas por virgula.
  - `JsonObject` segue o TDN: `FromJson` devolve NIL em sucesso e texto em erro, array na raiz nao e aceito, chaves diferenciam maiusculas. Datas em `ToJson` sao erro explicito.
- **Validacao:** `tests/test_tlpp_api_support.py` (24 casos), suite completa (130) e regressao basica com saida identica a anterior.

## 2026-11-26 — Potencia com `^` e `SHA256` (validacao integral do GAP013)

- **Contexto:** `UGAP013P.tlpp` usa `10 ^ nDigitos` e `SHA256(cTexto, 2)`.
- **Decisoes:** `^` e sinonimo de `**` (mesmo token, precedencia e associatividade a direita); `SHA256` segue o TDN (2 ou omitido = hexadecimal, 1 = bruto), conferido com o exemplo do proprio TDN.
- **Validacao:** suite completa (132).

## 2026-11-26 — `BEGIN TRANSACTION` como bloco e `StrTokArr` (FAT010)

- **Contexto:** a FAT010 usa `DisarmTransaction()` + `Break` dentro de `Begin Transaction` e `StrTokArr` para ler as opcoes `X3_CBOX`.
- **Decisoes:** `BEGIN TRANSACTION ... END TRANSACTION` vira o no `TransactionStmt` (o comando do Protheus abre um `BEGIN SEQUENCE`): `Break` segue para depois do bloco; o interpretador chama `begin_transaction`, `end_transaction` e, quando um erro atravessa o bloco, `abort_transaction`, vazios aqui e sobrescritos por quem simula tabelas (AdvPLab). `StrTokArr` segue o TDN, conferido com a imagem do exemplo: cada caractere do token separa e tokens vazios sao descartados.
- **Validacao:** suite completa (135).

## 2026-12-02 — Sintaxe de fontes Protheus reais (importador NFCom, IRRF, Reclamacao)

- **Contexto:** os fontes do importador NFCom e do IRRF da Hughes nao passavam nem na validacao de sintaxe: `Static` no topo do arquivo, `#DEFINE ST_OK 1 // comentario` (o comentario entrava na substituicao e engolia o resto da linha), `TryException ... CatchException Using oErro ... EndException` e `aResCarga[nStatus]++`. Um `#define` com `"\spool\"` derrubava o pre-processador (`re.PatternError`), e os erros apontavam linhas erradas porque as diretivas eram removidas.
- **Decisoes:**
  - `Static` antes da primeira funcao e de arquivo, como no Clipper: visivel em todas as funcoes, metodos e blocos do fonte, e so dele; inicializado uma vez, ao criar o interpretador. Depois de uma funcao, continua sendo STATIC daquela funcao.
  - `TryException` segue o `TRYEXCEPTION.CH` da TOTVS (conferido no pacote de fontes 12.1.2410): o .ch monta um `BEGIN SEQUENCE` com `ErrorBlock` que desvia para o `RECOVER` e entrega o objeto de erro. Reaproveita o `TryStmt`, sem implementar `#xcommand`. Sem `CatchException`, o erro e descartado, como no .ch.
  - `++`/`--` so como comando (o caso real); como expressao continua erro de sintaxe, para nao aceitar algo que o interpretador nao avaliaria certo.
  - Diretivas viram linha vazia em vez de sumir. O AdvPLab, que compensava inserindo linhas, foi ajustado no mesmo dia.
- **Validacao:** suite completa (149); `UHGCOMFG.PRW` e `UHGJOB01.PRW` validam sem alteracao no AdvPLab.

## 2026-12-02 — ASort, IsDigit, IsAlpha, DecodeUTF8 e nativas com argumento @

- **Contexto:** o job do importador NFCom (Hughes) usa `ASort`, `IsDigit` e `DecodeUTF8`; o AdvPLab precisava de um `XmlParser` que grava o erro em `@cErro`, e o interpretador so deixava `FreeObj` receber `@`.
- **Decisoes:** as quatro funcoes sao da linguagem e ficam em `standard_library.py`. A excecao de `FreeObj` virou uma marca na funcao (`accepts_references = True`), para um ambiente que estende o LivrePL declarar nativas que gravam em argumentos sem mexer no interpretador.
- **Validacao:** suite completa (156).

## 2026-12-02 — IIf em curto-circuito e PCount dentro de blocos

- **Contexto:** a tela NFCOMA01 (Hughes) usa o `bSetGet` classico `{|u| IIf(PCount() > 0, cTxtLog := u, cTxtLog)}`. O `IIf` era uma nativa comum (avaliava os dois ramos e a atribuicao apagava o texto) e `PCount()` no bloco sempre dava 0.
- **Decisoes:** `IIf(c, a, b)` com tres argumentos e avaliado pelo interpretador, so no ramo escolhido; a nativa continua para chamadas indiretas. O frame do bloco guarda quantos argumentos o `Eval` passou.
- **Validacao:** suite completa (157) e regressao basica.

## 2026-12-04 — Push na branch `dev`

- **Decisao do usuario:** em todos os projetos, o trabalho vai para a branch `dev`; so ele integra na `main`. O push na `dev` do LivrePL continua liberado a qualquer dia e horario.
- **Mudanca:** `AI_RULES.md` (Regra 1) troca `git push origin main` por `git push origin dev` e proibe push, merge e rebase na `main`.

## 2026-12-10 — Str com tamanho, decimais e alinhamento do AdvPL

- **Contexto:** num exercicio do AdvPLab, `Str(7898, 12, 2)` devolveu `7898`: a nativa ignorava tamanho e decimais e nunca alinhava a direita. Fontes que montam texto com `Str` sem `AllTrim` saiam diferentes do Protheus.
- **Decisoes:** `Str` foi para `standard_library.py` com o comportamento do AdvPL: sem tamanho, parte inteira em 10 posicoes mais as casas do numero; com tamanho, `nDec` casas (padrao 0), arredondamento da metade para longe do zero (`Decimal`, `ROUND_HALF_UP`) e asteriscos quando nao cabe. Sem tamanho, um numero com mais de 8 casas (dizima de conta) sai com 2 casas, o `SET DECIMALS` padrao, porque o interpretador nao guarda quantas casas o literal tinha. `StrZero` passou a usar o mesmo arredondamento (antes `2.675` virava `2.67` pelo arredondamento binario do Python). `-0.00` sai sem sinal.
- **Efeito:** `"Total: " + Str(n)` agora tem os espacos do Protheus; quem quer o numero sem espacos usa `AllTrim(Str(n))`, como no AdvPL.
- **Validacao:** `tests/test_additional_utilities.py` (`test_str_width_decimals_rounding_and_overflow`); suite completa (158) e a do AdvPLab (245).

## 2026-12-31 — Atributos nativos longos no perfil `legacy10`

- **Contexto:** o AdvPLab passou a usar `legacy10` por padrao em `.prw`. `oErro:Description` falhava: o interpretador grava `DESCRIPTION` inteiro, mas a leitura procurava `DESCRIPTIO`. O mesmo valia para tags longas de XML.
- **Decisoes:** `Interpreter.attribute_key` usa o nome completo quando o objeto ja o tem e, senao, aplica o perfil. `DATA` declarada no fonte continua cortada. O padrao do LivrePL continua `modern`.
- **Validacao:** `tests/test_name_profiles.py` e suite completa.
