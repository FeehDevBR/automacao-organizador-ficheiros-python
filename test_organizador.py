"""Testes do organizador: python -m unittest -v"""

import os
import tempfile
import time
import unittest
from pathlib import Path

from organizador import (Opcoes, categoria_de, destino_unico, executar,
                         hash_sha256, planear, resumo)


class TestOrganizador(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def criar(self, nome, conteudo=b"dados"):
        caminho = self.raiz / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo)
        return caminho

    def opcoes(self, **extra):
        return Opcoes(origem=self.raiz, destino=self.raiz, **extra)

    def test_categorias(self):
        self.assertEqual(categoria_de(Path("a.PDF")), "documentos")
        self.assertEqual(categoria_de(Path("foto.jpeg")), "imagens")
        self.assertEqual(categoria_de(Path("x.desconhecido")), "outros")

    def test_hash_igual_para_conteudo_igual(self):
        a = self.criar("a.txt", b"igual")
        b = self.criar("b.txt", b"igual")
        self.assertEqual(hash_sha256(a), hash_sha256(b))

    def test_destino_unico_nao_sobrescreve(self):
        self.criar("documentos/relatorio.pdf")
        destino = destino_unico(self.raiz / "documentos" / "relatorio.pdf")
        self.assertEqual(destino.name, "relatorio (2).pdf")

    def test_simulacao_nao_move_nada(self):
        original = self.criar("foto.jpg", b"imagem")
        acoes = executar(planear(self.opcoes(simular=True)),
                         self.opcoes(simular=True))
        self.assertTrue(original.exists())
        self.assertEqual(acoes[0].estado, "simulado")
        self.assertIn("imagens", acoes[0].destino)

    def test_duplicado_vai_para_pasta_duplicados(self):
        self.criar("a.txt", b"mesmo")
        self.criar("b.txt", b"mesmo")
        acoes = planear(self.opcoes())
        duplicados = [a for a in acoes if a.duplicado_de]
        self.assertEqual(len(duplicados), 1)
        self.assertEqual(duplicados[0].categoria, "duplicados")
        self.assertEqual(resumo(acoes)["duplicados"], 1)

    def test_mover_e_por_data(self):
        foto = self.criar("foto.png", b"png")
        instante = time.mktime((2025, 3, 15, 12, 0, 0, 0, 0, -1))
        os.utime(foto, (instante, instante))
        opcoes = self.opcoes(por_data=True)
        executar(planear(opcoes), opcoes)
        self.assertTrue((self.raiz / "imagens" / "2025" / "03" / "foto.png").exists())
        self.assertFalse(foto.exists())

    def test_ocultos_ignorados_por_omissao(self):
        self.criar(".secreto.txt")
        self.criar("visivel.txt")
        nomes = [Path(a.origem).name for a in planear(self.opcoes())]
        self.assertEqual(nomes, ["visivel.txt"])


if __name__ == "__main__":
    unittest.main()
