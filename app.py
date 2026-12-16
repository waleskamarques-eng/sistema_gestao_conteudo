
import pandas as pd
import streamlit as st

from contexto_projeto import cadastrar_indicadores, selecionar_contexto
from revisao_editorial import mostrar_revisoes

from conexao_drive import (
    PREFIXO_CSV_DRIVE,
    ErroCSVDrive,
    ReautenticacaoDrive,
    enviar_csv_drive,
    ler_csv_drive,
    listar_csvs_drive,
)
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
    listar_conteudos,
    conteudos_da_planilha,
    referencias_csv_por_projeto,
    cadastrar_conteudo,
    atualizar_conteudo,
)

st.set_page_config(
    page_title="Sistema de Gestão de Conteúdo",
    page_icon="📊",
    layout="wide",
)


# Autenticação Google e controle de acesso
USUARIOS_AUTORIZADOS = {
    "waleskapmarques@gmail.com",
    "leonardoaucar@gmail.com",
}

def _email_dev_local():
    """Retorna o e-mail de desenvolvimento se o bypass local estiver ativo.

    Ativado apenas com [dev] bypass_login = true no secrets.toml local.
    Nunca configure isso nos Secrets do Streamlit Cloud.
    """
    try:
        dev = st.secrets.get("dev", {})
    except Exception:
        return None
    if dev.get("bypass_login") is True:
        return str(dev.get("email", "")).strip().lower() or None
    return None


email_dev = _email_dev_local()

if email_dev:
    email_usuario = email_dev
    st.sidebar.warning(f"Modo dev local: login ignorado ({email_usuario})")
else:
    if not st.user.is_logged_in:
        st.title("Sistema de Gestão de Conteúdo")
        st.caption("Instituto Pereira Passos (IPP)")
        st.info("Entre com sua conta Google para acessar o sistema.")

        if st.button("Entrar com Google", type="primary"):
            st.login("google")

        st.stop()

    email_usuario = st.user.get("email", "").strip().lower()

def _acesso_temporario_hml(email):
    """Autoriza somente a conta definida nos Secrets da HML."""
    if email_dev or not email:
        return False

    try:
        hml = st.secrets.get("hml", {})
    except FileNotFoundError:
        return False
    email_temporario = hml.get("email_temporario", "")
    return isinstance(email_temporario, str) and email == email_temporario.strip().lower()


if email_usuario not in USUARIOS_AUTORIZADOS and not _acesso_temporario_hml(email_usuario):
    st.error("Sua conta Google não está autorizada a acessar este sistema.")

    if st.button("Sair da conta Google"):
        st.logout()

    st.stop()


# Vale apenas nesta execução. Uma nova interação permite consultar de novo.
falha_drive = None


def _mostrar_falha_drive(erro, exibir):
    global falha_drive
    if falha_drive is not None:
        return
    falha_drive = erro
    exibir(str(erro))


def _opcoes_csv_drive():
    if email_dev:
        return {}
    try:
        return listar_csvs_drive()
    except ErroCSVDrive as erro:
        _mostrar_falha_drive(erro, st.warning)
        return {}


def _mostrar_csv_drive(referencia):
    if falha_drive is not None:
        return
    if email_dev:
        st.info("Entre com o Google para visualizar o CSV do Drive.")
        return
    try:
        nome, dados = ler_csv_drive(referencia)
    except ErroCSVDrive as erro:
        _mostrar_falha_drive(erro, st.warning)
        return
    st.text(f"CSV do Drive: {nome}")
    st.write(f"Total de registros: {len(dados)}")
    st.dataframe(dados.head(10), width="stretch", hide_index=True)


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
if not email_dev and st.sidebar.button("Sair", key="sair_google"):
    st.logout()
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

if pagina != "Revisões":
    st.session_state.pop("revisao_aberta", None)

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
    csvs_drive = _opcoes_csv_drive()

    # Upload fora do formulário para mostrar a prévia imediatamente.
    arquivo_csv_upload = st.file_uploader(
        "Enviar CSV para teste (opcional)",
        type=["csv"],
        help="O arquivo fica disponível apenas nesta sessão; não é armazenado na nuvem.",
        key=f"upload_csv_cadastro{sufixo_contexto}",
        disabled=contexto is not None,
    )

    nome_csv_upload = ""
    if arquivo_csv_upload is not None:
        try:
            arquivo_csv_upload.seek(0)
            df_upload = pd.read_csv(arquivo_csv_upload)
            if df_upload.empty:
                st.warning("O CSV não contém registros e não será associado.")
            else:
                nome_csv_upload = arquivo_csv_upload.name
                st.success(f"CSV carregado: {nome_csv_upload}")
                st.write(f"Total de registros: {len(df_upload)}")
                st.dataframe(df_upload.head(10), hide_index=True)
                st.warning(
                    "Teste: ao salvar, apenas o nome do CSV será registrado no "
                    "Google Sheets. O arquivo não ficará armazenado no Streamlit Cloud."
                )
        except (ValueError, UnicodeError, pd.errors.ParserError, OSError) as erro:
            st.error(f"Erro ao ler CSV: {erro}")

    versao_cadastro = st.session_state.get("versao_cadastro", 0)
    chave_cadastro = f"cadastro_{email_usuario}_{versao_cadastro}{sufixo_contexto}"
    with st.form(chave_cadastro):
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
        if nome_csv_upload and nome_csv_upload not in opcoes_csv_cadastro:
            opcoes_csv_cadastro.append(nome_csv_upload)
        opcoes_csv_cadastro.extend(csvs_drive)
        if contexto is not None:
            opcoes_csv_cadastro = [planilha["referencia_fonte"]]

        csv_associado = st.selectbox(
            "CSV associado (opcional)",
            options=opcoes_csv_cadastro,
            index=(
                opcoes_csv_cadastro.index(nome_csv_upload)
                if nome_csv_upload else 0
            ),
            format_func=lambda nome: (
                "Nenhum CSV associado" if nome == "" else csvs_drive.get(nome, nome)
            ),
            key=f"csv_{chave_cadastro}",
            disabled=contexto is not None,
        )

        fonte_texto = st.text_area(
            "Origem do texto",
            placeholder="Informe a fonte ou a procedência do conteúdo",
            help="Registre a origem das informações utilizadas no texto.",
        )

        salvar = st.form_submit_button("Salvar conteúdo")
        previa_cadastro = bool(csvs_drive) and st.form_submit_button("Ver prévia do Drive")

    if previa_cadastro:
        if csv_associado in csvs_drive:
            _mostrar_csv_drive(csv_associado)
        else:
            st.info("Selecione um CSV do Drive para ver a prévia.")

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
                if csv_associado in csvs_drive:
                    ler_csv_drive(csv_associado)
                cadastrar_conteudo(dados)
                st.session_state["versao_cadastro"] = versao_cadastro + 1

                st.session_state["mensagem_sucesso"] = (
                    "Conteúdo salvo no Google Sheets!"
                )
                st.rerun()

            except ErroCSVDrive as erro:
                _mostrar_falha_drive(erro, st.error)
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
            width="stretch",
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

        csv_atual = str(registro_original.get("csv_associado", "") or "")
        if csv_atual.startswith(PREFIXO_CSV_DRIVE) and st.button(
            "Visualizar CSV associado", key=f"consultar_csv_{email_usuario}_{chave_registro}"
        ):
            _mostrar_csv_drive(csv_atual)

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

            opcoes_csv = [""] + listar_csvs() + list(csvs_drive)

            if csv_atual and csv_atual not in opcoes_csv:
                opcoes_csv.append(csv_atual)

            novo_csv = st.selectbox(
                "Editar CSV associado",
                options=opcoes_csv,
                index=opcoes_csv.index(csv_atual),
                format_func=lambda nome: (
                    "Nenhum CSV associado" if nome == "" else csvs_drive.get(nome, nome)
                ),
                key=f"csv_edicao_{email_usuario}_{chave_registro}",
                disabled=contexto is not None,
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
            previa_edicao = bool(csvs_drive) and st.form_submit_button("Ver prévia do Drive")

        if previa_edicao:
            if novo_csv in csvs_drive:
                _mostrar_csv_drive(novo_csv)
            else:
                st.info("Selecione um CSV do Drive para ver a prévia.")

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
                    "csv_associado": novo_csv,
                    "fonte_texto": nova_fonte_texto.strip(),
                }
                if contexto is not None:
                    dados_atualizados[COLUNA_PLANILHA] = planilha[COLUNA_PLANILHA]

                try:
                    if novo_csv != csv_atual and novo_csv in csvs_drive:
                        ler_csv_drive(novo_csv)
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

                except ErroCSVDrive as erro:
                    _mostrar_falha_drive(erro, st.error)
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
    if projeto is not None:
        fontes.update(_opcoes_csv_drive())
    if fontes or falha_drive is None:
        cadastrar_indicadores(projeto, fontes)
    if planilha is not None:
        referencia = planilha["referencia_fonte"]
        if referencia.startswith(PREFIXO_CSV_DRIVE):
            _mostrar_csv_drive(referencia)
        elif referencia in fontes:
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
        csvs_drive = _opcoes_csv_drive()
        arquivos = list(dict.fromkeys([*arquivos, *csvs_drive]))
        referencias = referencias_csv_por_projeto(conteudos)
        projeto = st.selectbox(
            "Projeto (opcional)", sorted(referencias), index=None,
            placeholder="Todos os arquivos",
            key=f"projeto_indicadores_{email_usuario}",
        )
        if projeto is not None:
            arquivos = [arquivo for arquivo in arquivos if arquivo in referencias[projeto]]
        if arquivos:
            arquivo_selecionado = st.selectbox(
                "Selecione um arquivo CSV:",
                arquivos,
                format_func=lambda nome: csvs_drive.get(nome, nome),
                key=f"csv_indicadores_{email_usuario}",
            )

            if arquivo_selecionado in csvs_drive:
                _mostrar_csv_drive(arquivo_selecionado)
            else:
                dados = ler_csv(arquivo_selecionado)
                st.success(f"Arquivo carregado: {arquivo_selecionado}")
                st.write(f"Total de registros: {len(dados)}")
                st.dataframe(dados, width="stretch", hide_index=True)
        elif falha_drive is None:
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
    mostrar_revisoes(conteudos, email_usuario, _mostrar_csv_drive)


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
            width="stretch",
            hide_index=True,
        )

        csv = df.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "Baixar conteúdos aprovados (CSV)",
            data=csv,
            file_name="conteudos_aprovados.csv",
            mime="text/csv",
        )

        if email_dev:
            st.info("Entre com o Google e autorize o acesso ao Drive para enviar o CSV.")
        elif not st.user.tokens.get("access"):
            _mostrar_falha_drive(ReautenticacaoDrive("Entre novamente com o Google para usar o Drive."), st.warning)
        else:
            botao_drive = st.empty()
            chave_resultado = f"resultado_envio_drive{sufixo_contexto}"
            if botao_drive.button("Enviar ao Google Drive", key=f"enviar_csv_drive{sufixo_contexto}"):
                botao_drive.button("Enviando ao Google Drive…", disabled=True)
                try:
                    link = enviar_csv_drive(csv)
                    st.session_state[chave_resultado] = ("sucesso", link)
                except ErroCSVDrive as erro:
                    tipo = "autorizacao" if isinstance(erro, ReautenticacaoDrive) else "erro"
                    st.session_state[chave_resultado] = (tipo, str(erro))
                st.rerun()

            resultado = st.session_state.pop(chave_resultado, None)
            if resultado:
                tipo, valor = resultado
                if tipo == "sucesso":
                    st.success("CSV salvo em Meu Drive.")
                    st.link_button("Abrir no Google Drive", valor)
                elif tipo == "autorizacao":
                    _mostrar_falha_drive(ReautenticacaoDrive(valor), st.error)
                else:
                    st.error(valor)

    else:
        st.info(
            "Nenhum conteúdo aprovado disponível para exportação."
        )

if not email_dev and isinstance(falha_drive, ReautenticacaoDrive):
    st.sidebar.caption("Salve suas alterações antes de sair. Depois, escolha Entrar com Google.")
    st.sidebar.button(
        "Reconectar ao Drive", key="reautenticar_google_drive", on_click=st.logout
    )
