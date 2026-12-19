"""Organizador automático de ficheiros.

Classifica ficheiros por categoria, deteta duplicados pelo conteúdo
(SHA-256), resolve conflitos de nome sem sobrescrever nada e gera um
relatório JSON auditável. Apenas biblioteca padrão.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import shutil
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

LOG = logging.getLogger("organizador")

CATEGORIAS: dict[str, str] = {}
for _categoria, _extensoes in {
    "documentos": ".pdf .doc .docx .odt .txt .md .rtf .xls .xlsx .csv .ppt .pptx",
    "imagens": ".jpg .jpeg .png .gif .webp .svg .bmp .tiff .heic",
    "audio": ".mp3 .wav .flac .ogg .m4a .aac",
    "video": ".mp4 .mkv .mov .avi .webm",
    "arquivos": ".zip .rar .7z .tar .gz .bz2 .xz",
    "codigo": ".py .js .ts .html .css .json .xml .java .c .cpp .rs .go .sh",
    "instaladores": ".exe .msi .dmg .pkg .deb .rpm .apk",
}.items():
    for _ext in _extensoes.split():
        CATEGORIAS[_ext] = _categoria

PASTAS_RESERVADAS = set(CATEGORIAS.values()) | {"duplicados", "outros"}


def categoria_de(caminho: Path) -> str:
    """Devolve a categoria de um ficheiro pela sua extensão."""
    return CATEGORIAS.get(caminho.suffix.lower(), "outros")


def hash_sha256(caminho: Path, tamanho_bloco: int = 1024 * 64) -> str:
    """SHA-256 do conteúdo, lido em blocos para ficheiros grandes."""
    digest = hashlib.sha256()
    with caminho.open("rb") as ficheiro:
        for bloco in iter(lambda: ficheiro.read(tamanho_bloco), b""):
            digest.update(bloco)
    return digest.hexdigest()


def destino_unico(destino: Path, reservados: set[Path] | None = None) -> Path:
    """Evita sobrescrever: relatorio.pdf -> relatorio (2).pdf, (3)..."""
    reservados = reservados or set()
    if not destino.exists() and destino not in reservados:
        return destino
    numero = 2
    while True:
        candidato = destino.with_name(f"{destino.stem} ({numero}){destino.suffix}")
        if not candidato.exists() and candidato not in reservados:
            return candidato
        numero += 1


@dataclass
class Opcoes:
    origem: Path
    destino: Path
    modo: str = "mover"  # "mover" ou "copiar"
    simular: bool = False
    recursivo: bool = False
    por_data: bool = False
    incluir_ocultos: bool = False


@dataclass
class Acao:
    origem: str
    destino: str
    categoria: str
    tamanho: int
    hash_sha256: str
    duplicado_de: str | None = None
    estado: str = "planeado"  # planeado | simulado | concluido | erro
    erro: str | None = None

    def para_dict(self) -> dict:
        return asdict(self)


def _oculto(caminho: Path, raiz: Path) -> bool:
    return any(parte.startswith(".") for parte in caminho.relative_to(raiz).parts)


def iterar_ficheiros(opcoes: Opcoes) -> list[Path]:
    """Lista os ficheiros candidatos, com proteções contra ciclos."""
    origem = opcoes.origem.resolve()
    destino = opcoes.destino.resolve()
    padrao = "**/*" if opcoes.recursivo else "*"
    encontrados: list[Path] = []
    for caminho in sorted(origem.glob(padrao)):
        if caminho.is_symlink() or not caminho.is_file():
            continue
        if not opcoes.incluir_ocultos and _oculto(caminho, origem):
            continue
        # Não voltar a processar o que já está organizado no destino.
        if destino != origem and destino in caminho.parents:
            continue
        if destino == origem and caminho.parent != origem:
            primeira = caminho.relative_to(origem).parts[0]
            if primeira in PASTAS_RESERVADAS:
                continue
        encontrados.append(caminho)
    return encontrados


def planear(opcoes: Opcoes) -> list[Acao]:
    """Constrói o plano completo sem tocar em nenhum ficheiro."""
    acoes: list[Acao] = []
    vistos: dict[str, Path] = {}  # hash -> primeiro ficheiro com esse conteúdo
    reservados: set[Path] = set()
    for caminho in iterar_ficheiros(opcoes):
        try:
            digest = hash_sha256(caminho)
            tamanho = caminho.stat().st_size
        except OSError as exc:
            LOG.warning("Ignorado %s: %s", caminho, exc)
            acoes.append(Acao(str(caminho), "", categoria_de(caminho), 0, "",
                              estado="erro", erro=str(exc)))
            continue
        duplicado_de = vistos.get(digest)
        if duplicado_de is None:
            vistos[digest] = caminho
            categoria = categoria_de(caminho)
        else:
            categoria = "duplicados"
        pasta = opcoes.destino / categoria
        if opcoes.por_data and categoria != "duplicados":
            data = datetime.fromtimestamp(caminho.stat().st_mtime)
            pasta = pasta / f"{data:%Y}" / f"{data:%m}"
        destino = destino_unico(pasta / caminho.name, reservados)
        reservados.add(destino)
        acoes.append(Acao(
            origem=str(caminho), destino=str(destino), categoria=categoria,
            tamanho=tamanho, hash_sha256=digest,
            duplicado_de=str(duplicado_de) if duplicado_de else None,
        ))
    return acoes


def executar(acoes: list[Acao], opcoes: Opcoes) -> list[Acao]:
    """Executa o plano (ou apenas o simula). Erros não param o resto."""
    for acao in acoes:
        if acao.estado == "erro":
            continue
        if opcoes.simular:
            acao.estado = "simulado"
            continue
        try:
            destino = Path(acao.destino)
            destino.parent.mkdir(parents=True, exist_ok=True)
            if opcoes.modo == "copiar":
                shutil.copy2(acao.origem, destino)
            else:
                shutil.move(acao.origem, destino)
            acao.estado = "concluido"
        except OSError as exc:
            acao.estado = "erro"
            acao.erro = str(exc)
            LOG.error("Falhou %s: %s", acao.origem, exc)
    return acoes


def resumo(acoes: list[Acao]) -> dict:
    return {
        "total": len(acoes),
        "duplicados": sum(1 for a in acoes if a.duplicado_de),
        "erros": sum(1 for a in acoes if a.estado == "erro"),
        "bytes": sum(a.tamanho for a in acoes),
        "por_categoria": dict(Counter(a.categoria for a in acoes)),
    }


def escrever_relatorio(caminho: Path, acoes: list[Acao], opcoes: Opcoes) -> None:
    dados = {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "origem": str(opcoes.origem), "destino": str(opcoes.destino),
        "modo": opcoes.modo, "simulacao": opcoes.simular,
        "resumo": resumo(acoes),
        "acoes": [a.para_dict() for a in acoes],
    }
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                       encoding="utf-8")


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Organiza ficheiros por categoria e deteta duplicados.")
    parser.add_argument("origem", type=Path, help="Pasta a organizar")
    parser.add_argument("--destino", type=Path, default=None,
                        help="Pasta de destino (por omissão: a origem)")
    parser.add_argument("--modo", choices=["mover", "copiar"], default="mover")
    parser.add_argument("--simular", action="store_true",
                        help="Apenas planear, sem tocar nos ficheiros")
    parser.add_argument("--recursivo", action="store_true")
    parser.add_argument("--por-data", action="store_true",
                        help="Subpastas AAAA/MM dentro de cada categoria")
    parser.add_argument("--incluir-ocultos", action="store_true")
    parser.add_argument("--relatorio", type=Path, default=None,
                        help="Caminho do relatório JSON")
    parser.add_argument("--verboso", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = construir_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verboso else logging.INFO,
                        format="%(levelname)s %(message)s")
    if not args.origem.is_dir():
        LOG.error("A origem não é uma pasta: %s", args.origem)
        return 2
    opcoes = Opcoes(origem=args.origem, destino=args.destino or args.origem,
                    modo=args.modo, simular=args.simular,
                    recursivo=args.recursivo, por_data=args.por_data,
                    incluir_ocultos=args.incluir_ocultos)
    acoes = executar(planear(opcoes), opcoes)
    prefixo = "[SIMULAÇÃO] " if args.simular else ""
    for acao in acoes:
        extra = f" (duplicado de {Path(acao.duplicado_de).name})" if acao.duplicado_de else ""
        print(f"{prefixo}{Path(acao.origem).name} -> {acao.destino}{extra}")
    dados = resumo(acoes)
    print(f"Resumo: {dados['total']} ficheiros analisados, "
          f"{dados['duplicados']} duplicados, {dados['erros']} erros.")
    relatorio = args.relatorio
    if relatorio is None and not args.simular:
        relatorio = Path("relatorio-organizacao.json")
    if relatorio is not None:
        escrever_relatorio(relatorio, acoes, opcoes)
        print(f"Relatório escrito em {relatorio}")
    return 1 if dados["erros"] else 0


if __name__ == "__main__":
    sys.exit(main())
