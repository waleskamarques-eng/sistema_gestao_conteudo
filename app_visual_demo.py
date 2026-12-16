
import pandas as pd
import streamlit as st

from contexto_projeto import (
    cadastrar_indicadores, selecionar_contexto, nome_csv, preparar_exportacao,
    quantidade, tabela_conteudos,
)
from revisao_editorial import mostrar_revisoes

from leitor_csv import listar_csvs, ler_csv
from importacao_conteudos import mostrar_importacao
from repositorio_sheets import (
    COLUNA_PLANILHA,
    conteudos_da_planilha,
    listar_conteudos,
    referencias_csv_por_projeto,
    cadastrar_conteudo,
    atualizar_conteudo,
)


st.set_page_config(
    page_title="Sistema de Gestão de Conteúdo",
    page_icon="📚",
    layout="wide",
)

# Identidade visual do protótipo. Não altera a lógica de dados.
st.markdown(
    """
    <style>
      .block-container {padding-top: 1.8rem; padding-bottom: 2.5rem; max-width: 1250px;}
      h1, h2, h3, h4 {letter-spacing: -0.015em; overflow-wrap: anywhere;}
      button {white-space: normal; overflow-wrap: anywhere;}
      h1 {color: #17365d; font-weight: 750;}
      [data-testid="stSidebar"] {background: #f1f6fb;}
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {color: #17365d;}
      [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #dbe6f1;
        border-radius: 14px;
        padding: 0.85rem 1rem;
        box-shadow: 0 3px 12px rgba(22, 54, 93, 0.05);
      }
      [data-testid="stMetricLabel"] {color: #4e647c;}
      [data-testid="stMetricValue"] {color: #17365d;}
      div.stButton > button[kind="primary"],
      div.stFormSubmitButton > button[kind="primary"] {border-radius: 9px;}
      [data-testid="stDataFrame"] {border-radius: 10px; overflow: hidden;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown("### IPP")
st.sidebar.caption("Instituto Pereira Passos")
st.sidebar.divider()

st.title("Sistema de Gestão de Conteúdo")

# Exibe uma notificação após recarregar a página.
if "mensagem_sucesso" in st.session_state:
    mensagem = st.session_state.pop("mensagem_sucesso")
    st.toast(mensagem, icon="✅")

try:
    contexto = selecionar_contexto()
    registros = listar_conteudos(contexto is not None)
    conteudos = registros
except Exception as erro:
    st.error(
        f"Não foi possível acessar o Google Sheets: {erro}"
    )
    st.stop()

if contexto is not None:
    st.sidebar.divider()
pagina = st.sidebar.radio(
    "Navegação",
    [
        "Início",
        "Indicadores",
        "Conteúdos",
        "Importação de conteúdos",
        "Revisões",
        "Exportação de conteúdos",
    ],
)

if pagina != "Revisões":
    st.session_state.pop("revisao_aberta", None)

if contexto is not None:
    projeto, planilha = contexto
    conteudos = conteudos_da_planilha(conteudos, projeto, planilha)
    if pagina not in ("Início", "Indicadores") and planilha is None:
        st.info("Escolha um projeto e uma planilha na barra lateral. Para cadastrar uma planilha, abra Indicadores.")
        st.stop()
sufixo_contexto = f"_{planilha[COLUNA_PLANILHA]}" if contexto is not None and planilha else ""

if pagina == "Início":
    st.subheader("Visão geral")
    if contexto is not None and projeto is None:
        st.info("Crie ou selecione um projeto na barra lateral.")
    elif contexto is not None and planilha is None:
        st.info("Selecione uma planilha na barra lateral ou cadastre uma em Indicadores.")
    elif not conteudos:
        st.info("Comece em Conteúdos para cadastrar um texto ou em Importação de conteúdos para carregar um lote.")
    elif any(c["status"] == "Em revisão" for c in conteudos):
        st.info("Há textos aguardando sua análise. Abra Revisões para continuar.")
    elif any(c["status"] == "Rascunho" for c in conteudos):
        st.info("Abra Conteúdos, revise os rascunhos e altere a situação para Em revisão.")
    else:
        st.info("Abra Exportação de conteúdos para escolher os aprovados e gerar o CSV.")
    st.divider()
    st.markdown("#### Resumo dos conteúdos")

    for coluna, situacao in zip(st.columns(3), ("Rascunho", "Em revisão", "Aprovado")):
        coluna.metric(situacao, quantidade(sum(c["status"] == situacao for c in conteudos)))

    st.markdown("#### Como funciona")
    if contexto is not None:
        st.write("Projeto → Indicadores → Conteúdos → Revisão → Exportação")
        st.markdown(
            "1. Escolha o **projeto** na barra lateral e vincule um CSV em **Indicadores**.\n"
            "2. Cadastre um texto em **Conteúdos** ou envie um lote em **Importação de conteúdos**.\n"
            "3. Marque os textos como **Em revisão** e abra **Revisões** para aprovar ou devolver.\n"
            "4. Em **Exportação de conteúdos**, selecione os aprovados e baixe o CSV."
        )
    else:
        st.write("Cadastre um conteúdo, associe um CSV, revise o texto e exporte os aprovados.")


elif pagina == "Conteúdos":
    st.subheader("Conteúdos")
    st.markdown("#### 1. Cadastrar conteúdo")
    st.caption("Use um código único no projeto. Para consultar ou editar, avance até a busca abaixo.")

    with st.form(f"cadastro{sufixo_contexto}", clear_on_submit=True):
        id_projeto = projeto if contexto is not None else st.text_input(
            "ID do projeto", value="PRIMEIRA-INFANCIA"
        )
        id_conteudo = st.text_input(
            "Código do conteúdo",
            placeholder="CONT-003",
        )

        titulo = st.text_input("Título")

        descricao = st.text_area("Descrição")

        texto = st.text_area(
            "Texto analítico",
            height=180,
        )

        status = st.selectbox(
            "Situação",
            ["Rascunho", "Em revisão", "Aprovado"],
        )

        opcoes_csv_cadastro = [""] + listar_csvs()
        if contexto is not None:
            opcoes_csv_cadastro = [planilha["referencia_fonte"]]

        csv_associado = st.selectbox(
            "CSV da planilha" if contexto is not None else "CSV associado (opcional)",
            options=opcoes_csv_cadastro,
            disabled=contexto is not None,
            format_func=lambda nome: (
                "Nenhum CSV associado" if nome == "" else nome_csv(nome)
            ),
        )

        fonte_texto = st.text_area(
            "Origem do texto",
            placeholder="Informe a fonte ou a procedência do conteúdo",
            help="Registre a origem das informações utilizadas no texto.",
        )

        salvar = st.form_submit_button("Salvar conteúdo")

    if salvar:
        dados = {
            "id_projeto": id_projeto.strip(),
            "id_conteudo": id_conteudo.strip(),
            "titulo": titulo.strip(),
            "descricao": descricao.strip(),
            "texto": texto,
            "status": status,
            "csv_associado": csv_associado.strip(),
            "fonte_texto": fonte_texto.strip(),
        }
        if contexto is not None:
            dados["id_projeto"] = projeto
            dados[COLUNA_PLANILHA] = planilha[COLUNA_PLANILHA]

        if not all(
            [
                dados["id_projeto"],
                dados["id_conteudo"],
                dados["titulo"],
                dados["descricao"],
                dados["fonte_texto"],
            ]
        ):
            st.error(
                "Preencha os códigos, o título, a descrição "
                "e a origem do texto."
            )
        else:
            try:
                cadastrar_conteudo(dados)

                st.session_state["mensagem_sucesso"] = (
                    "Conteúdo cadastrado."
                )
                st.rerun()

            except Exception as erro:
                st.error(str(erro))

    st.divider()
    st.markdown("#### 2. Consultar conteúdos")

    if conteudos:
        busca = st.text_input(
            "Buscar por título ou código", placeholder="Digite parte do título ou do código"
        )

        filtrados = [
            c
            for c in conteudos
            if busca.lower()
            in (
                str(c["titulo"])
                + " "
                + str(c["id_conteudo"])
            ).lower()
        ]

        if not filtrados:
            st.info("Nenhum resultado. Confira o código ou tente outro título.")
            st.stop()
        tabela_conteudos(filtrados, None)
        st.divider()
        st.markdown("#### 3. Editar conteúdo")
        opcoes = {(str(c["id_projeto"]), str(c["id_conteudo"])): c for c in filtrados}
        escolha = st.selectbox(
            "Selecione um conteúdo", list(opcoes),
            format_func=lambda ids: f"{ids[1]} · {opcoes[ids]['titulo']}",
        )
        atual = opcoes[escolha]

        # Guarda a versão original ao abrir a edição.
        chave_registro = (
            f"{atual['id_projeto']}|"
            f"{atual['id_conteudo']}"
        )

        chave_original = (
            f"original_{chave_registro}"
        )

        if (
            st.session_state.get("registro_selecionado")
            != chave_registro
        ):
            st.session_state["registro_selecionado"] = (
                chave_registro
            )
            st.session_state[chave_original] = atual.copy()

        registro_original = (
            st.session_state[chave_original]
        )

        with st.form(f"edicao_{chave_registro}"):
            novo_titulo = st.text_input(
                "Editar título",
                value=registro_original["titulo"],
            )

            nova_descricao = st.text_area(
                "Editar descrição",
                value=registro_original["descricao"],
            )

            novo_texto = st.text_area(
                "Editar texto",
                value=registro_original["texto"],
                height=180,
            )

            status_opcoes = [
                "Rascunho",
                "Em revisão",
                "Aprovado",
            ]

            status_atual = str(
                registro_original["status"]
            )

            if status_atual not in status_opcoes:
                status_atual = "Rascunho"

            novo_status = st.selectbox(
                "Editar status",
                status_opcoes,
                index=status_opcoes.index(status_atual),
            )

            csv_atual = str(
                registro_original.get("csv_associado", "") or ""
            ).strip()

            opcoes_csv = [""] + listar_csvs()

            if csv_atual and csv_atual not in opcoes_csv:
                opcoes_csv.append(csv_atual)

            novo_csv = st.selectbox(
                "Editar CSV associado",
                options=opcoes_csv,
                index=opcoes_csv.index(csv_atual),
                disabled=contexto is not None,
                format_func=lambda nome: (
                    "Nenhum CSV associado" if nome == "" else nome_csv(nome)
                ),
            )

            nova_fonte_texto = st.text_area(
                "Editar origem do texto",
                value=str(
                    registro_original.get("fonte_texto", "")
                ),
                help=(
                    "Informe a origem das informações "
                    "utilizadas no texto."
                ),
            )

            atualizar = st.form_submit_button(
                "Atualizar conteúdo"
            )

        if atualizar:
            if (
                not novo_titulo.strip()
                or not nova_descricao.strip()
            ):
                st.error(
                    "Título e descrição são obrigatórios."
                )

            elif (
                str(
                    registro_original.get("fonte_texto", "")
                ).strip()
                and not nova_fonte_texto.strip()
            ):
                st.error(
                    "A origem do texto já cadastrada "
                    "não pode ficar vazia."
                )

            else:
                dados_atualizados = {
                    "id_projeto": atual["id_projeto"],
                    "id_conteudo": atual["id_conteudo"],
                    "titulo": novo_titulo.strip(),
                    "descricao": nova_descricao.strip(),
                    "texto": novo_texto,
                    "status": novo_status,
                    "csv_associado": novo_csv.strip(),
                    "fonte_texto": nova_fonte_texto.strip(),
                }
                if contexto is not None:
                    dados_atualizados[COLUNA_PLANILHA] = planilha[COLUNA_PLANILHA]

                try:
                    atualizar_conteudo(
                        dados_atualizados,
                        registro_original,
                    )

                    st.session_state.pop(
                        chave_original,
                        None,
                    )
                    st.session_state.pop(
                        "registro_selecionado",
                        None,
                    )

                    st.session_state["mensagem_sucesso"] = (
                        "Conteúdo atualizado."
                    )

                    st.rerun()

                except ValueError as erro:
                    st.error(str(erro))

                except Exception as erro:
                    st.error(
                        f"Erro ao atualizar: {erro}"
                    )

    else:
        st.info("Nenhum conteúdo encontrado.")


elif pagina == "Indicadores" and contexto is not None:
    st.subheader("Indicadores")
    fontes = {nome: nome for nome in listar_csvs()} if projeto is not None else {}
    cadastrar_indicadores(projeto, fontes)
    if planilha is not None:
        referencia = planilha["referencia_fonte"]
        st.divider()
        st.markdown("#### Prévia da planilha ativa")
        st.text(nome_csv(referencia, fontes))
        if referencia in fontes:
            try:
                dados = ler_csv(referencia)
                st.caption(f"{quantidade(len(dados))} registros · {quantidade(len(dados.columns))} colunas")
                st.dataframe(dados, width="stretch", hide_index=True)
            except (ValueError, OSError):
                st.warning("Não foi possível ler o CSV da planilha.")
        else:
            st.info("O CSV cadastrado está indisponível.")


elif pagina == "Indicadores":
    st.subheader("Indicadores")

    st.write(
        "Consulte os arquivos CSV disponíveis para o projeto."
    )

    try:
        arquivos = listar_csvs()
        referencias = referencias_csv_por_projeto(conteudos)
        projeto = st.selectbox(
            "Projeto (opcional)", sorted(referencias), index=None,
            placeholder="Todos os arquivos",
        )
        if projeto is not None:
            arquivos = [arquivo for arquivo in arquivos if arquivo in referencias[projeto]]

        if arquivos:
            arquivo_selecionado = st.selectbox(
                "Escolha um arquivo CSV",
                arquivos,
            )

            dados = ler_csv(arquivo_selecionado)

            st.success(
                f"Arquivo carregado: {arquivo_selecionado}"
            )

            st.write(
                f"Total de registros: {quantidade(len(dados))}"
            )

            st.dataframe(
                dados,
                width="stretch",
                hide_index=True,
            )
        else:
            st.info("Nenhum CSV encontrado.")

    except (
        FileNotFoundError,
        ValueError,
        OSError,
        UnicodeError,
        pd.errors.ParserError,
    ) as erro:
        st.error(
            f"Não foi possível carregar os CSVs: {erro}"
        )


elif pagina == "Importação de conteúdos":
    mostrar_importacao(contexto, registros)


elif pagina == "Revisões":
    mostrar_revisoes(conteudos, "demo", None)


elif pagina == "Exportação de conteúdos":
    preparar_exportacao(conteudos, sufixo_contexto)
