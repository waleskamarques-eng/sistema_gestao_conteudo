import streamlit as st

from repositorio_sheets import (
    cadastrar_planilha_indicadores,
    cadastrar_projeto,
    listar_planilhas_indicadores,
    listar_projetos,
)


def selecionar_contexto():
    """Retorna o projeto e a planilha ativos no ambiente de migração."""
    try:
        habilitado = st.secrets.get("multiprojeto", {}).get("habilitado") is True
    except FileNotFoundError:
        habilitado = False
    if not habilitado:
        return None

    projetos = {str(projeto["id_projeto"]): projeto["nome"] for projeto in listar_projetos()}

    def limpar_edicao():
        st.session_state.pop("revisao_aberta", None)
        chave = st.session_state.pop("registro_selecionado", None)
        if chave is not None:
            st.session_state.pop(f"original_{chave}", None)

    def limpar_planilha():
        st.session_state.pop("planilha_contexto", None)
        limpar_edicao()

    if st.session_state.pop("projeto_criado", False):
        st.session_state.pop("nome_novo_projeto", None)
    projeto = st.sidebar.selectbox(
        "Projeto", projetos, format_func=projetos.get, index=None,
        key="projeto_contexto", on_change=limpar_planilha,
    )
    with st.sidebar.form("novo_projeto"):
        nome = st.text_input("Nome do novo projeto", key="nome_novo_projeto")
        if st.form_submit_button("Criar projeto"):
            try:
                cadastrar_projeto(nome)
                st.session_state["projeto_criado"] = True
            except ValueError as erro:
                st.sidebar.error(str(erro))
            else:
                st.rerun()

    if projeto is None:
        return None, None
    st.text(f"Projeto · {projetos[projeto]}")
    planilhas = {
        str(planilha["id_planilha_indicadores"]): planilha
        for planilha in listar_planilhas_indicadores(projeto)
    }
    nova = st.session_state.pop("nova_planilha", None)
    if nova in planilhas:
        limpar_edicao()
        st.session_state["planilha_contexto"] = nova
        st.session_state.pop(f"nome_planilha_{projeto}", None)
        st.session_state.pop(f"fonte_planilha_{projeto}", None)
    selecionada = st.sidebar.selectbox(
        "Planilha de indicadores", planilhas, index=None,
        format_func=lambda identificador: planilhas[identificador]["nome"],
        key="planilha_contexto", on_change=limpar_edicao,
    )
    return projeto, planilhas.get(selecionada)


def cadastrar_indicadores(projeto, fontes):
    if projeto is None:
        st.info("Selecione ou crie um projeto na barra lateral.")
        return
    if not fontes:
        st.info("Nenhum CSV disponível para cadastrar neste projeto.")
        return

    with st.form(f"nova_planilha_indicadores_{projeto}"):
        nome = st.text_input("Nome da planilha", key=f"nome_planilha_{projeto}")
        fonte = st.selectbox("Arquivo CSV", fontes, format_func=fontes.get, index=None,
                             key=f"fonte_planilha_{projeto}")
        if st.form_submit_button("Cadastrar planilha"):
            try:
                nova = cadastrar_planilha_indicadores(projeto, nome, fonte or "")
                st.session_state["nova_planilha"] = nova
            except ValueError as erro:
                st.error(str(erro))
            else:
                st.rerun()
