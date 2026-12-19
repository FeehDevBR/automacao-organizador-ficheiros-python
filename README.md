# Automação — Organizador de Ficheiros em Python

Projeto de automação em Python (apenas biblioteca padrão, Python 3.10+) que organiza uma pasta desarrumada por categorias, deteta ficheiros duplicados pelo conteúdo e produz um relatório auditável em JSON — sem apagar nada.

## Funcionalidades

- Classificação por extensão: documentos, imagens, áudio, vídeo, arquivos compactados, código e outros.
- Subpastas opcionais por ano/mês da data de modificação (`--por-data`).
- Deteção de duplicados com SHA-256 lido em blocos (não carrega ficheiros grandes para a memória); duplicados vão para `duplicados/`.
- Modo de simulação (`--simular`): mostra o plano completo sem mover nem copiar nada.
- Modos `mover` ou `copiar`, pesquisa recursiva opcional e inclusão de ficheiros ocultos opcional.
- Resolução segura de conflitos de nome: `relatorio.pdf` → `relatorio (2).pdf`, nunca sobrescreve.
- Relatório JSON com cada ação, hash, tamanho e destino, mais um resumo por categoria.
- Registo (logging) com níveis configuráveis e código de saída diferente de zero em caso de erro.

## Estrutura

```text
.
├── organizador.py          # CLI + motor de organização
├── test_organizador.py     # testes com unittest
└── README.md
```

## Utilização

```bash
# 1) Simular primeiro (recomendado): nada é alterado
python organizador.py ~/Transferências --simular --recursivo

# 2) Organizar a sério, movendo e agrupando por ano/mês
python organizador.py ~/Transferências --modo mover --por-data --recursivo

# 3) Copiar para outra pasta, com relatório personalizado
python organizador.py ./entrada --destino ./organizado --modo copiar --relatorio relatorio.json
```

### Opções principais

| Opção | Descrição |
| --- | --- |
| `origem` | Pasta a organizar (obrigatório) |
| `--destino` | Pasta de destino (por omissão: a própria origem) |
| `--modo mover\|copiar` | O que fazer a cada ficheiro |
| `--simular` | Apenas planear e relatar, sem tocar nos ficheiros |
| `--recursivo` | Incluir subpastas da origem |
| `--por-data` | Criar subpastas `AAAA/MM` dentro de cada categoria |
| `--incluir-ocultos` | Não ignorar ficheiros/pastas começados por `.` |
| `--relatorio` | Caminho do relatório JSON (por omissão `relatorio-organizacao.json`) |
| `--verboso` | Registos de depuração |

## Exemplo de saída

```text
[SIMULAÇÃO] foto.jpg -> imagens/2026/12/foto.jpg
[SIMULAÇÃO] copia-foto.jpg -> duplicados/copia-foto.jpg (duplicado de foto.jpg)
Resumo: 42 ficheiros analisados, 1 duplicado, 0 erros.
```

## Testes

```bash
python -m unittest -v
```

Os testes cobrem classificação, conflitos de nome, duplicados por hash, simulação sem efeitos e organização por data, usando pastas temporárias.

## Segurança e limites

- Nunca apaga nem sobrescreve ficheiros.
- Ligações simbólicas são ignoradas para evitar ciclos.
- Ficheiros em uso ou sem permissão são registados no relatório e não interrompem o restante trabalho.

## Ideias para evoluir

- Regras personalizadas em TOML/JSON; agendamento com `cron`/Agendador de Tarefas; interface gráfica; desfazer a última execução a partir do relatório JSON.
