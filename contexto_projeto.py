import pandas as pd
import streamlit as st

from repositorio_sheets import (
    COLUNAS,
    cadastrar_planilha_indicadores,
    cadastrar_projeto,
    listar_planilhas_indicadores,
    listar_projetos,
)


def quantidade(valor):
    return f"{valor:,}".replace(",", ".")


def nome_csv(referencia, arquivos=None):
    if not referencia:
        return "Sem CSV"
    if referencia.startswith("drive:"):
        return (arquivos or {}).get(referencia, "CSV vinculado no Drive")
    return referencia


def tabela_conteudos(dados, arquivos=None):
    """Formatar uma cópia, sem alterar os dados gravados ou exportados."""
    tabela = pd.DataFrame(dados).copy()
    if "atualizado_em" in tabela:
        datas = pd.to_datetime(tabela["atualizado_em"], utc=True, errors="coerce")
        tabela["atualizado_em"] = datas.dt.tz_convert("America/Sao_Paulo").dt.strftime(
            "%d/%m/%Y %H:%M"
        ).fillna("")
    if "csv_associado" in tabela:
        tabela["csv_associado"] = tabela["csv_associado"].fillna("").map(
            lambda refs: " · ".join(nome_csv(r.strip(), arquivos) for r in str(refs).split(";"))
        )
    rotulos = {
        "id_conteudo": "Código", "titulo": "Título", "status": "Situação",
        "descricao": "Descrição", "texto": "Texto analítico", "fonte_texto": "Origem do texto",
        "csv_associado": "CSV associado", "atualizado_em": "Atualizado em",
    }
    st.dataframe(tabela[[c for c in rotulos if c in tabela]], column_config=rotulos,
                 width="stretch", hide_index=True)


def preparar_exportacao(conteudos, sufixo):
    st.subheader("Exportação de conteúdos")
    aprovados = [c for c in conteudos if str(c.get("status", "")).strip().casefold() == "aprovado"]
    if not aprovados:
        st.info("Nenhum conteúdo aprovado disponível para exportação.")
        return None
    st.caption("Escolha os aprovados para o CSV. Use Limpar seleção para começar do zero.")
    chave = f"aprovados{sufixo}"
    opcoes = {(str(c.get("id_projeto", "")), str(c["id_conteudo"])): c for c in aprovados}
    todos, limpar = st.columns(2)
    if todos.button("Selecionar todos os aprovados"):
        st.session_state[chave] = list(opcoes)
    if limpar.button("Limpar seleção"):
        st.session_state[chave] = []
    marcados = st.multiselect(
        "Conteúdos aprovados", list(opcoes), key=chave,
        default=None if chave in st.session_state else list(opcoes),
        format_func=lambda chave: f"{chave[1]} · {opcoes[chave]['titulo']}",
        placeholder="Escolha os conteúdos para exportar",
    )
    st.write(f"Selecionados: **{quantidade(len(marcados))} de {quantidade(len(aprovados))}**")
    if not marcados:
        st.info("Selecione pelo menos um conteúdo para gerar o CSV.")
        return None
    escolhidos = set(marcados)
    df = pd.DataFrame([c for k, c in opcoes.items() if k in escolhidos]).reindex(columns=COLUNAS)
    tabela_conteudos(df)
    csv = df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("Baixar conteúdos aprovados (CSV)", data=csv,
                       file_name="conteudos_aprovados.csv", mime="text/csv")
    return csv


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
    st.sidebar.subheader("Área de trabalho")
    projeto = st.sidebar.selectbox(
        "Projeto", projetos, format_func=projetos.get, index=None, placeholder="Escolha um projeto",
        key="projeto_contexto", on_change=limpar_planilha,
    )
    with st.sidebar.expander("Novo projeto", expanded=not projetos), st.form("novo_projeto"):
        nome = st.text_input("Nome do novo projeto", key="nome_novo_projeto")
        if st.form_submit_button("Criar projeto"):
            try:
                cadastrar_projeto(nome)
                st.session_state["projeto_criado"] = True
            except ValueError as erro:
                st.error(str(erro))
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
        placeholder="Escolha uma planilha" if planilhas else "Cadastre em Indicadores",
        key="planilha_contexto", on_change=limpar_edicao,
    )
    ativa = planilhas.get(selecionada)
    if ativa:
        st.sidebar.caption("Destino ativo")
        st.sidebar.text(f"{projetos[projeto]} › {ativa['nome']}")
        st.text(f"Planilha · {ativa['nome']}")
    else:
        st.sidebar.info("Abra Indicadores para cadastrar uma planilha.")
    return projeto, ativa


def cadastrar_indicadores(projeto, fontes):
    if projeto is None:
        st.info("Selecione ou crie um projeto na barra lateral.")
        return
    if not fontes:
        st.info("Nenhum CSV disponível para cadastrar neste projeto.")
        return

    st.caption("Selecione uma planilha na barra lateral ou cadastre outra com um CSV disponível.")
    with st.form(f"nova_planilha_indicadores_{projeto}"):
        st.markdown("#### Nova planilha")
        nome = st.text_input("Nome da planilha", placeholder="Ex.: População por bairro", key=f"nome_planilha_{projeto}")
        fonte = st.selectbox("Arquivo CSV", fontes, format_func=fontes.get, index=None, placeholder="Escolha um arquivo CSV",
                             key=f"fonte_planilha_{projeto}")
        if st.form_submit_button("Cadastrar planilha"):
            try:
                nova = cadastrar_planilha_indicadores(projeto, nome, fonte or "")
                st.session_state["nova_planilha"] = nova
            except ValueError as erro:
                st.error(str(erro))
            else:
                st.rerun()
