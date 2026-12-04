import unittest
from unittest.mock import Mock, patch

from monitor import construir_url_busca, extrair_resultados, main


def resposta_com_total(total):
    resposta = Mock()
    resposta.text = (
        f'<span class="sw_qtde_resultados">{total}</span>'
    )
    resposta.raise_for_status.return_value = None
    return resposta


class ExtrairResultadosTests(unittest.TestCase):
    def test_extrai_total_edicao_e_link_da_publicacao(self):
        conteudo = """
        <span class="sw_qtde_resultados">3</span>
        <div class="dof_publicacao_diario sw_item_listagem">
          <a href="/portal/diario-oficial/ver/1883/DENIS%20DE%20PAULA">
            <img alt="Diário Oficial - Edição nº 2652">
          </a>
        </div>
        """

        total, publicacoes = extrair_resultados(conteudo)

        self.assertEqual(total, 3)
        self.assertEqual(publicacoes[0]["edicao"], "2652")
        self.assertEqual(
            publicacoes[0]["url"],
            "https://www.valinhos.sp.gov.br/portal/diario-oficial/"
            "ver/1883/DENIS%20DE%20PAULA",
        )

    def test_falha_se_a_pagina_nao_contem_o_total(self):
        with self.assertRaisesRegex(ValueError, "não contém o total"):
            extrair_resultados("<html><body>Busca indisponível</body></html>")

    def test_url_codifica_nome_do_candidato(self):
        self.assertIn(
            "/DENIS%20DE%20PAULA/0/",
            construir_url_busca(),
        )

    @patch("monitor.enviar_email")
    @patch("monitor.requests.get")
    def test_alerta_se_total_ultrapassa_dois(
        self, get, enviar_email_mock
    ):
        get.return_value = resposta_com_total(3)

        main()

        enviar_email_mock.assert_called_once()
        self.assertIn("Possível convocação", enviar_email_mock.call_args.args[0])
        self.assertIn("3", enviar_email_mock.call_args.args[1])

    @patch("monitor.enviar_email")
    @patch("monitor.requests.get")
    def test_nao_alerta_se_total_e_dois(self, get, enviar_email_mock):
        get.return_value = resposta_com_total(2)

        main()

        enviar_email_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
