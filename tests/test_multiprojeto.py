import csv
import json
from io import BytesIO
from pathlib import Path
from re import subn
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from repositorio_sheets import (
    COLUNA_PLANILHA,
    COLUNAS,
    atualizar_conteudo,
    cadastrar_conteudo,
    cadastrar_planilha_indicadores,
    cadastrar_projeto,
    conteudos_da_planilha,
    listar_conteudos,
    listar_planilhas_indicadores,
    listar_projetos,
)

DEMO = Path(__file__).resolve().parents[1] / "app_visual_demo.py"


class TesteMultiprojeto(TestCase):
    def setUp(self):
        pasta = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(st, "secrets", {
            "dev": {"armazenamento": "csv", "arquivo_csv": str(Path(pasta) / "conteudos.csv")},
            "multiprojeto": {"habilitado": True},
        }))

    def test_repositorio_isola_vinculos_e_preserva_a_chave_composta(self):
        for nome in ("Primeiro", "Segundo"):
            cadastrar_projeto(nome)
        primeiro, segundo = [item["id_projeto"] for item in listar_projetos()]
        with self.assertRaisesRegex(ValueError, "projeto selecionado"):
            cadastrar_planilha_indicadores("inexistente", "Teste", "local.csv")
        cadastrar_planilha_indicadores(primeiro, "A", "drive:arquivo")
        cadastrar_planilha_indicadores(primeiro, "B", "local.csv")
        cadastrar_planilha_indicadores(segundo, "C", "drive:arquivo")
        planilha_a, planilha_b = listar_planilhas_indicadores(primeiro)
        planilha_c, = listar_planilhas_indicadores(segundo)
        dados = {
            "id_projeto": primeiro,
            "id_conteudo": "c1",
            COLUNA_PLANILHA: planilha_a[COLUNA_PLANILHA],
        }
        cadastrar_conteudo(dados)
        with self.assertRaisesRegex(ValueError, "Já existe"):
            cadastrar_conteudo(dict(dados, id_planilha_indicadores=planilha_b[COLUNA_PLANILHA]))
        with self.assertRaisesRegex(ValueError, "não pertence"):
            cadastrar_conteudo(dict(dados, id_planilha_indicadores=planilha_c[COLUNA_PLANILHA]))
        cadastrar_conteudo(dict(
            dados, id_projeto=segundo, id_planilha_indicadores=planilha_c[COLUNA_PLANILHA]
        ))
        registros = listar_conteudos(multiprojeto=True)
        original, = conteudos_da_planilha(registros, primeiro, planilha_a)
        self.assertEqual(original["csv_associado"], "drive:arquivo")
        self.assertFalse(conteudos_da_planilha(registros, primeiro, planilha_b))
        atualizar_conteudo(dict(original, titulo="Título revisado", csv_associado="outro.csv"), original)
        with self.assertRaisesRegex(ValueError, "alterado"):
            atualizar_conteudo(dict(original, titulo="Alteração antiga"), original)
        atualizado, = conteudos_da_planilha(listar_conteudos(), primeiro, planilha_a)
        self.assertEqual(atualizado["titulo"], "Título revisado")
        self.assertEqual(atualizado["csv_associado"], "drive:arquivo")

    def test_identidade_e_navegacao_multiprojeto(self):
        usuario = Mock(is_logged_in=True)
        usuario.get.return_value = "beta@example.com"
        self.enterContext(patch.object(st, "user", usuario))
        codigo, quantidade = subn(
            r"(?ms)^USUARIOS_AUTORIZADOS = \{.*?^\}",
            'USUARIOS_AUTORIZADOS = {"beta@example.com"}',
            DEMO.with_name("app.py").read_text(encoding="utf-8"),
        )
        self.assertEqual(quantidade, 1)
        for nome in ("Mobilidade", "Habitação"):
            cadastrar_projeto(nome)
        for app in (AppTest.from_string(codigo), AppTest.from_file(str(DEMO))):
            app.run(timeout=15)
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value, "Sistema de Gestão de Conteúdo")
            self.assertIn("Instituto Pereira Passos", [c.value for c in app.sidebar.caption])
            fluxo = "Projeto → Indicadores → Conteúdos → Revisão → Exportação"
            self.assertIn(fluxo, [m.value for m in app.markdown])
            rotulos = [getattr(item, "label", None) for item in app.sidebar]
            for controle in ("Projeto", "Criar projeto"):
                self.assertLess(rotulos.index(controle), rotulos.index("Navegação"))
            for projeto in listar_projetos():
                app.sidebar.selectbox(key="projeto_contexto").select(projeto["id_projeto"]).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.text[0].value, f"Projeto · {projeto['nome']}")

    def test_interface_cria_catalogos_e_limpa_planilha_ao_trocar_projeto(self):
        self.enterContext(patch("leitor_csv.listar_csvs", return_value=["local.csv"]))
        self.enterContext(patch("leitor_csv.ler_csv", return_value=pd.DataFrame({"dado": [42]})))
        app = AppTest.from_file(str(DEMO), default_timeout=15).run()
        self.assertFalse(app.exception)
        self.assertLess(app.radio[0].options.index("Indicadores"), app.radio[0].options.index("Conteúdos"))
        for nome in ("Primeiro", "Segundo"):
            next(campo for campo in app.text_input if campo.label == "Nome do novo projeto").set_value(nome)
            next(botao for botao in app.button if botao.label == "Criar projeto").click().run()
            self.assertFalse(app.exception)

        primeiro, segundo = [item["id_projeto"] for item in listar_projetos()]
        app.sidebar.selectbox(key="projeto_contexto").select(primeiro).run()
        app.radio[0].set_value("Indicadores").run()
        next(campo for campo in app.text_input if campo.label == "Nome da planilha").set_value("A")
        next(campo for campo in app.selectbox if campo.label == "Arquivo CSV").select("local.csv")
        next(botao for botao in app.button if botao.label == "Cadastrar planilha").click().run()
        self.assertFalse(app.exception)
        planilha, = listar_planilhas_indicadores(primeiro)
        app.sidebar.selectbox(key="planilha_contexto").select(planilha[COLUNA_PLANILHA]).run()
        app.radio[0].set_value("Conteúdos").run()
        for rotulo, valor in (
            ("ID do conteúdo", "c1"), ("Título", "Título"),
            ("Descrição", "Descrição"), ("Origem do texto", "Fonte"),
        ):
            next(campo for campo in [*app.text_input, *app.text_area] if campo.label == rotulo).set_value(valor)
        next(botao for botao in app.button if botao.label == "Salvar conteúdo").click().run()
        self.assertFalse(app.exception)
        registro, = listar_conteudos()
        self.assertEqual(registro[COLUNA_PLANILHA], planilha[COLUNA_PLANILHA])
        self.assertEqual(registro["id_projeto"], primeiro)

        app.sidebar.selectbox(key="projeto_contexto").select(segundo).run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.sidebar.selectbox(key="planilha_contexto").value)
        self.assertFalse(any(botao.label == "Salvar conteúdo" for botao in app.button))

    def test_exportacao_do_contexto_preserva_filtro_e_nove_colunas(self):
        cadastrar_projeto("Primeiro")
        projeto, = listar_projetos()
        identificador = projeto["id_projeto"]
        for nome in ("A", "B"):
            cadastrar_planilha_indicadores(identificador, nome, "local.csv")
        planilha_a, planilha_b = listar_planilhas_indicadores(identificador)
        for titulo, status, planilha in (
            ("Aprovado da planilha A", "Aprovado", planilha_a),
            ("Rascunho da planilha A", "Rascunho", planilha_a),
            ("Aprovado da planilha B", "Aprovado", planilha_b),
        ):
            cadastrar_conteudo({
                "id_projeto": identificador,
                "id_conteudo": titulo,
                "titulo": titulo,
                "status": status,
                COLUNA_PLANILHA: planilha[COLUNA_PLANILHA],
            })
        download = self.enterContext(patch.object(st, "download_button"))
        usuario = Mock(is_logged_in=True, tokens={"access": "ficticio"})
        usuario.get.return_value = "beta@example.com"
        self.enterContext(patch.object(st, "user", usuario))
        envio = self.enterContext(patch(
            "conexao_drive.enviar_csv_drive", return_value="https://drive.google.com/open?id=teste"
        ))
        codigo, substituicoes = subn(
            r"(?ms)^USUARIOS_AUTORIZADOS = \{.*?^\}",
            'USUARIOS_AUTORIZADOS = {"beta@example.com"}',
            DEMO.with_name("app.py").read_text(encoding="utf-8"),
        )
        self.assertEqual(substituicoes, 1)
        app = AppTest.from_string(codigo, default_timeout=15).run()
        app.sidebar.selectbox(key="projeto_contexto").select(identificador).run()
        app.sidebar.selectbox(key="planilha_contexto").select(planilha_a[COLUNA_PLANILHA]).run()
        app.radio[0].set_value("Exportação CSV").run()
        self.assertFalse(app.exception)
        csv = download.call_args.kwargs["data"].decode("utf-8-sig")
        self.assertEqual(len(csv.splitlines()), 2)
        self.assertEqual(len(csv.splitlines()[0].split(",")), 9)
        self.assertIn("Aprovado da planilha A", csv)
        self.assertNotIn(COLUNA_PLANILHA, csv)
        envio.assert_not_called()
        next(botao for botao in app.button if botao.label == "Enviar ao Google Drive").click().run()
        self.assertFalse(app.exception)
        envio.assert_called_once_with(csv.encode("utf-8-sig"))

    def test_gravacao_contextual_recusa_cabecalho_legado_sem_alterar_dados(self):
        cadastrar_conteudo({"id_projeto": "legado", "id_conteudo": "1", "csv_associado": "a.csv;b.csv"})
        antes = listar_conteudos()
        cadastrar_projeto("Projeto teste")
        projeto, = listar_projetos()
        cadastrar_planilha_indicadores(projeto["id_projeto"], "A", "local.csv")
        planilha, = listar_planilhas_indicadores(projeto["id_projeto"])
        with self.assertRaisesRegex(ValueError, "cabeçalho"):
            cadastrar_conteudo({
                "id_projeto": projeto["id_projeto"],
                "id_conteudo": "2",
                COLUNA_PLANILHA: planilha[COLUNA_PLANILHA],
            })
        self.assertEqual(listar_conteudos(), antes)

    def test_importacao_json_e_revisao_respeitam_o_contexto(self):
        cadastrar_projeto("Primeiro")
        cadastrar_projeto("Segundo")
        primeiro, segundo = [item["id_projeto"] for item in listar_projetos()]
        cadastrar_planilha_indicadores(primeiro, "A", "local.csv")
        cadastrar_planilha_indicadores(segundo, "B", "outro.csv")
        planilha, = listar_planilhas_indicadores(primeiro)
        outra, = listar_planilhas_indicadores(segundo)
        dados = {
            "projeto": {"id_projeto": segundo, "nome": "Teste"},
            "conteudos": [{
                "id_conteudo": "json-1", "titulo": "Importado", "descricao": "Descrição",
                "texto": "Análise", "status": "Em revisão", "fonte_texto": "Fonte fictícia",
                "arquivos_dados": ["local.csv"],
            }],
        }
        self.enterContext(patch.object(
            st, "file_uploader", side_effect=lambda *args, **kwargs: BytesIO(json.dumps(dados).encode())
        ))
        app = AppTest.from_file(str(DEMO), default_timeout=15).run()
        app.sidebar.selectbox(key="projeto_contexto").select(primeiro).run()
        app.sidebar.selectbox(key="planilha_contexto").select(planilha[COLUNA_PLANILHA]).run()
        app.radio[0].set_value("Importação JSON").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("diverge" in erro.value for erro in app.error))
        self.assertEqual(listar_conteudos(), [])
        dados["projeto"]["id_projeto"] = primeiro
        app.run()
        self.assertEqual(listar_conteudos(), [])
        app.checkbox[0].check().run()
        next(botao for botao in app.button if botao.label == "Importar conteúdos novos").click().run()
        self.assertFalse(app.exception)
        registro, = listar_conteudos()
        self.assertEqual(registro[COLUNA_PLANILHA], planilha[COLUNA_PLANILHA])
        app.radio[0].set_value("Revisões").run()
        self.assertEqual(app.dataframe[0].value["titulo"].tolist(), ["Importado"])
        app.sidebar.selectbox(key="projeto_contexto").select(segundo).run()
        app.sidebar.selectbox(key="planilha_contexto").select(outra[COLUNA_PLANILHA]).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.dataframe)
        app.sidebar.selectbox(key="projeto_contexto").select(primeiro).run()
        app.sidebar.selectbox(key="planilha_contexto").select(planilha[COLUNA_PLANILHA]).run()
        app.radio[0].set_value("Conteúdos").run()
        next(campo for campo in app.selectbox if campo.label == "Editar status").select("Aprovado")
        next(botao for botao in app.button if botao.label == "Atualizar conteúdo").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(listar_conteudos()[0]["status"], "Aprovado")
        app.radio[0].set_value("Exportação CSV").run()
        self.assertEqual(app.dataframe[0].value["titulo"].tolist(), ["Importado"])

    def test_ensaio_de_migracao_preserva_a_i_e_permite_retorno(self):
        referencias = ("", "a.csv;b.csv", "drive:disponivel", "drive:indisponivel")
        for numero, referencia in enumerate(referencias):
            cadastrar_conteudo({
                "id_projeto": "historico", "id_conteudo": str(numero),
                "titulo": f"Conteúdo {numero}", "csv_associado": referencia,
                "status": "Aprovado",
            })
        caminho = Path(st.secrets["dev"]["arquivo_csv"])
        copia_original = caminho.read_bytes()
        registros_originais = listar_conteudos()
        # O catálogo do ensaio conserva o ID histórico, conforme o mapa aprovado de teste.
        caminho.with_name("conteudos.projetos.csv").write_text(
            "id_projeto,nome\nhistorico,Catálogo fictício\n", encoding="utf-8"
        )
        for referencia in referencias[2:]:
            cadastrar_planilha_indicadores("historico", referencia, referencia)
        plano = {
            ("historico", str(numero)): planilha[COLUNA_PLANILHA]
            for numero, planilha in enumerate(listar_planilhas_indicadores("historico"), start=2)
        }

        def aplicar_mapa():
            with caminho.open(newline="", encoding="utf-8") as arquivo:
                linhas = list(csv.reader(arquivo))
            pendentes = [(linha[0], linha[1]) for linha in linhas[1:] if tuple(linha[:2]) not in plano]
            if pendentes:
                return pendentes
            with caminho.open("w", newline="", encoding="utf-8") as arquivo:
                csv.writer(arquivo).writerows([
                    [*COLUNAS, COLUNA_PLANILHA],
                    *([*linha[:9], plano[tuple(linha[:2])]] for linha in linhas[1:]),
                ])
            return []

        self.assertEqual(aplicar_mapa(), [("historico", "0"), ("historico", "1")])
        self.assertEqual(caminho.read_bytes(), copia_original)
        for numero, fonte_aprovada in enumerate(("definido.csv", "a.csv")):
            cadastrar_planilha_indicadores("historico", f"Destino explícito {numero}", fonte_aprovada)
            plano["historico", str(numero)] = listar_planilhas_indicadores("historico")[-1][COLUNA_PLANILHA]
        self.assertEqual(aplicar_mapa(), [])
        migrado = caminho.read_bytes()
        self.assertEqual(aplicar_mapa(), [])
        self.assertEqual(caminho.read_bytes(), migrado)
        registros = listar_conteudos()
        self.assertEqual([{campo: item[campo] for campo in COLUNAS} for item in registros], registros_originais)
        self.assertEqual({item[COLUNA_PLANILHA] for item in registros}, set(plano.values()))
        caminho.write_bytes(copia_original)
        self.assertEqual(listar_conteudos(), registros_originais)
