
import pandas as pd
import streamlit as st

from contexto_projeto import cadastrar_indicadores, selecionar_contexto

from leitor_csv import listar_csvs, ler_csv
from importador_json import (
    importar_json,
    verificar_duplicidades,
    preparar_conteudo_sheets,
    validar_conteudos_para_gravacao,
)
from repositorio_sheets import (
    COLUNA_PLANILHA,
    COLUNAS,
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
      h1, h2, h3 {letter-spacing: -0.025em;}
      h1 {color: #17365d; font-weight: 750;}
      [data-testid="stSidebar"] {background: #f1f6fb;}
      [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {color: #17365d;}
      [data-testid="stMetric"] {
        background: #ffffff;
        border: 1px solid #dbe6f1;
        border-radius: 14px;
        padding: 1.1rem 1.25rem;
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
        "Importação JSON",
        "Revisões",
        "Exportação CSV",
    ],
)

if contexto is not None:
    projeto, planilha = contexto
    conteudos = conteudos_da_planilha(conteudos, projeto, planilha)
    if pagina not in ("Início", "Indicadores") and planilha is None:
        st.info("Selecione um projeto e uma planilha em Indicadores.")
        st.stop()
sufixo_contexto = f"_{planilha[COLUNA_PLANILHA]}" if contexto is not None and planilha else ""

if pagina == "Início":
    st.subheader("Visão geral")
    if contexto is not None and projeto is None:
        st.info("Crie ou selecione um projeto na barra lateral.")
    elif contexto is not None and planilha is None:
        st.info("Selecione uma planilha na barra lateral ou cadastre uma em Indicadores.")
    st.write(
        "Acompanhe o andamento dos conteúdos editoriais do projeto, "
        "desde o cadastro até a aprovação."
    )
    st.divider()
    st.markdown("#### Resumo dos conteúdos")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Conteúdos cadastrados",
        len(conteudos),
    )

    col2.metric(
        "Em revisão",
        sum(
            c["status"] == "Em revisão"
            for c in conteudos
        ),
    )

    col3.metric(
        "Aprovados",
        sum(
            c["status"] == "Aprovado"
            for c in conteudos
        ),
    )

    st.markdown("#### Como funciona")
    if contexto is not None:
        st.write("Projeto → Indicadores → Conteúdos → Revisão → Exportação")
        st.caption(
            "Escolha o projeto e a planilha de indicadores. Cadastre ou importe os conteúdos, "
            "revise os textos e exporte os aprovados em CSV."
        )
    else:
        st.write("Cadastre um conteúdo, associe um CSV, revise o texto e exporte os aprovados.")


elif pagina == "Conteúdos":
    st.subheader("Cadastro de conteúdos")

    with st.form(f"cadastro{sufixo_contexto}", clear_on_submit=True):
        id_projeto = st.text_input(
            "ID do projeto",
            value=projeto if contexto is not None else "PRIMEIRA-INFANCIA",
            disabled=contexto is not None,
        )

        id_conteudo = st.text_input(
            "ID do conteúdo",
            placeholder="CONT-003",
        )

        titulo = st.text_input("Título")

        descricao = st.text_area("Descrição")

        texto = st.text_area(
            "Texto analítico",
            height=180,
        )

        status = st.selectbox(
            "Status",
            ["Rascunho", "Em revisão", "Aprovado"],
        )

        opcoes_csv_cadastro = [""] + listar_csvs()
        if contexto is not None:
            opcoes_csv_cadastro = [planilha["referencia_fonte"]]

        csv_associado = st.selectbox(
            "CSV associado (opcional)",
            options=opcoes_csv_cadastro,
            disabled=contexto is not None,
            format_func=lambda nome: (
                "Nenhum CSV associado" if nome == "" else nome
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
                "Preencha os IDs, o título, a descrição "
                "e a origem do texto."
            )
        else:
            try:
                cadastrar_conteudo(dados)

                st.session_state["mensagem_sucesso"] = (
                    "Conteúdo salvo no Google Sheets!"
                )
                st.rerun()

            except Exception as erro:
                st.error(str(erro))

    st.divider()
    st.subheader("Consultar conteúdos")

    if conteudos:
        busca = st.text_input(
            "Buscar por título ou ID"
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

        # Formata a data apenas para exibição.
        df_consulta = pd.DataFrame(filtrados)

        if (
            not df_consulta.empty
            and "atualizado_em" in df_consulta.columns
        ):
            datas = pd.to_datetime(
                df_consulta["atualizado_em"],
                errors="coerce",
                utc=True,
            )

            df_consulta["atualizado_em"] = (
                datas.dt.tz_convert("America/Sao_Paulo")
                .dt.strftime("%d/%m/%Y %H:%M")
                .fillna("")
            )

        st.dataframe(
            df_consulta,
            use_container_width=True,
            hide_index=True,
        )

        st.divider()
        st.subheader("Editar conteúdo")

        opcoes = {
            (
                f"{c['id_projeto']} | "
                f"{c['id_conteudo']} - "
                f"{c['titulo']}"
            ): c
            for c in conteudos
        }

        escolha = st.selectbox(
            "Selecione um conteúdo",
            list(opcoes.keys()),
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
                    "Nenhum CSV associado" if nome == "" else nome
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
                        "Conteúdo atualizado no Google Sheets!"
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
        if referencia in fontes:
            try:
                st.dataframe(ler_csv(referencia), width="stretch", hide_index=True)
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
                "Selecione um arquivo CSV:",
                arquivos,
            )

            dados = ler_csv(arquivo_selecionado)

            st.success(
                f"Arquivo carregado: {arquivo_selecionado}"
            )

            st.write(
                f"Total de registros: {len(dados)}"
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


elif pagina == "Importação JSON":
    st.subheader("Importação de conteúdos por JSON")
    if contexto is not None:
        st.caption(f"ID do projeto no JSON: {projeto}. Planilha de destino: {planilha['nome']}.")

    st.write(
        "Carregue e valide os conteúdos padronizados "
        "antes de importá-los para o sistema."
    )

    arquivo_json = st.file_uploader(
        "Selecione um arquivo JSON",
        type=["json"],
        key=f"arquivo_importacao_json{sufixo_contexto}",
    )

    if arquivo_json is not None:
        import tempfile
        from pathlib import Path

        caminho_temporario = None

        try:
            with tempfile.NamedTemporaryFile(
                suffix=".json",
                delete=False,
            ) as arquivo:
                arquivo.write(arquivo_json.getvalue())
                caminho_temporario = Path(arquivo.name)

            dados = importar_json(caminho_temporario)
            if contexto is not None and dados["projeto"]["id_projeto"].strip() != projeto:
                raise ValueError("O projeto do JSON diverge do projeto selecionado.")

            st.success("JSON validado com sucesso!")

            st.write(
                "Projeto:",
                dados["projeto"]["id_projeto"],
            )

            st.write(
                "Total de conteúdos:",
                len(dados["conteudos"]),
            )

            st.dataframe(
                pd.DataFrame(dados["conteudos"]),
                width="stretch",
                hide_index=True,
            )

            # Compara o JSON com o Google Sheets.
            st.subheader("Verificação de duplicidades")

            novos, existentes = verificar_duplicidades(dados, registros)

            col1, col2 = st.columns(2)

            col1.metric(
                "Conteúdos novos",
                len(novos),
            )

            col2.metric(
                "Já cadastrados",
                len(existentes),
            )

            if novos:
                st.write("Conteúdos novos:")

                st.dataframe(
                    pd.DataFrame(novos),
                    width="stretch",
                    hide_index=True,
                )

            if existentes:
                st.warning(
                    "Estes conteúdos já existem no Google Sheets "
                    "e não devem ser cadastrados novamente."
                )

                st.dataframe(
                    pd.DataFrame(existentes),
                    width="stretch",
                    hide_index=True,
                )

            if not novos:
                st.info(
                    "Não há conteúdos novos para importar."
                )

            else:
                try:
                    validar_conteudos_para_gravacao(
                        dados,
                        novos,
                    )

                except ValueError as erro:
                    st.warning(
                        "Gravação bloqueada: " + str(erro)
                    )

                else:
                    st.write(
                        "A importação adicionará somente os conteúdos "
                        "novos. Os registros existentes serão preservados."
                    )

                    confirmar = st.checkbox(
                        "Confirmo que revisei os conteúdos e autorizo "
                        "a gravação no Google Sheets",
                        key=f"confirmar_importacao_json{sufixo_contexto}",
                    )

                    if st.button(
                        "Importar conteúdos novos",
                        key=f"importar_json{sufixo_contexto}",
                        type="primary",
                        disabled=not confirmar,
                    ):
                        importados = 0
                        try:
                            registros_atuais = listar_conteudos()

                            novos_atuais, _ = verificar_duplicidades(
                                dados,
                                registros_atuais,
                            )

                            if not novos_atuais:
                                st.info(
                                    "Todos os conteúdos já estão "
                                    "cadastrados. Nenhum registro foi criado."
                                )

                            else:
                                validar_conteudos_para_gravacao(
                                    dados,
                                    novos_atuais,
                                )

                                id_projeto = dados[
                                    "projeto"
                                ]["id_projeto"]

                                for conteudo in novos_atuais:
                                    registro = preparar_conteudo_sheets(
                                        id_projeto,
                                        conteudo,
                                    )
                                    if contexto is not None:
                                        registro[COLUNA_PLANILHA] = planilha[COLUNA_PLANILHA]

                                    cadastrar_conteudo(registro)
                                    importados += 1

                                st.session_state[
                                    "mensagem_sucesso"
                                ] = (
                                    f"{importados} conteúdo(s) "
                                    "importado(s) para o Google Sheets!"
                                )

                                st.rerun()

                        except Exception as erro:
                            st.error(
                                "A importação foi interrompida: "
                                f"{erro}. Registros com gravação confirmada: {importados}. "
                                "Confira os registros antes de retomar."
                            )

            st.caption(
                "A pré-visualização não altera a planilha. "
                "A gravação só ocorre após confirmação."
            )

        except (
            ValueError,
            OSError,
            UnicodeError,
        ) as erro:
            st.error(
                f"Erro na importação: {erro}"
            )

        finally:
            if caminho_temporario is not None:
                caminho_temporario.unlink(
                    missing_ok=True
                )


elif pagina == "Revisões":
    st.subheader("Controle de revisões")

    em_revisao = [
        c
        for c in conteudos
        if c["status"] == "Em revisão"
    ]

    if em_revisao:
        st.dataframe(
            pd.DataFrame(em_revisao),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info(
            "Nenhum conteúdo em revisão."
        )


elif pagina == "Exportação CSV":
    st.subheader("Exportação de conteúdos aprovados")

    aprovados = [
        conteudo
        for conteudo in conteudos
        if str(
            conteudo.get("status", "")
        ).strip().casefold() == "aprovado"
    ]

    st.metric(
        "Conteúdos aprovados disponíveis",
        len(aprovados),
    )

    if aprovados:
        df = pd.DataFrame(aprovados)
        if contexto is not None or COLUNA_PLANILHA in df.columns:
            df = df.reindex(columns=COLUNAS)

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True,
        )

        st.download_button(
            "Baixar conteúdos aprovados (CSV)",
            data=df.to_csv(
                index=False
            ).encode("utf-8-sig"),
            file_name="conteudos_aprovados.csv",
            mime="text/csv",
        )

    else:
        st.info(
            "Nenhum conteúdo aprovado disponível para exportação."
        )
