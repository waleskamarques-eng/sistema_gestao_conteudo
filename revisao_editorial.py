"""Revisão dos conteúdos já filtrados pelo contexto da página."""
from collections import Counter

import streamlit as st

from contexto_projeto import nome_csv, quantidade
from leitor_csv import ler_csv
import repositorio_sheets
from repositorio_sheets import COLUNA_PLANILHA


def _consultar_csv(nome, mostrar_drive):
    if nome.startswith("drive:"):
        if mostrar_drive is None:
            st.info("Abra o aplicativo com login Google para consultar o Drive.")
        else:
            mostrar_drive(nome)
        return
    try:
        dados = ler_csv(nome)
    except (OSError, ValueError):
        st.warning("CSV local indisponível ou inválido. O vínculo será preservado.")
        return
    st.dataframe(dados.head(10), width="stretch", hide_index=True)


def mostrar_revisoes(conteudos, conta, mostrar_drive):
    st.subheader("Revisão editorial")
    totais = Counter(c["status"] for c in conteudos)
    for coluna, status in zip(st.columns(3), ("Rascunho", "Em revisão", "Aprovado")):
        coluna.metric(status, quantidade(totais[status]))

    pendentes = [c for c in conteudos if c["status"] == "Em revisão"]
    if not pendentes:
        st.session_state.pop("revisao_aberta", None)
        st.info("Nenhum conteúdo em revisão.")
        return

    contexto = (conta, st.session_state.get("projeto_contexto"),
                st.session_state.get("planilha_contexto"))
    busca = st.text_input("Pesquisar por código, título, descrição ou texto",
                          placeholder="Digite uma palavra ou o código do conteúdo",
                          key=f"busca_{contexto}").strip().casefold()
    encontrados = {
        (str(c["id_projeto"]), str(c["id_conteudo"])): c for c in pendentes
        if any(busca in str(c.get(campo, "")).casefold()
               for campo in ("id_conteudo", "titulo", "descricao", "texto"))
    }
    if not encontrados:
        st.session_state.pop("revisao_aberta", None)
        st.info("Nenhum resultado. Altere a pesquisa.")
        return

    aberta = st.session_state.get("revisao_aberta")
    selecionado = aberta[0][2:] if aberta and aberta[0][:2] == (conta, contexto[2]) else None
    if busca and len(encontrados) == 1:
        selecionado = next(iter(encontrados))
    else:
        st.caption("Abra o conteúdo desejado. Salve as alterações antes de trocar de item.")
        for ids, item in encontrados.items():
            if st.button(f"Abrir · {ids[1]} · {item['titulo']}", key=f"abrir_{contexto}_{ids}",
                         width="stretch"):
                selecionado = ids
    if selecionado not in encontrados:
        st.session_state.pop("revisao_aberta", None)
        return

    atual = encontrados[selecionado]
    chave = (conta, atual.get(COLUNA_PLANILHA), *selecionado)
    if aberta is None or aberta[0] != chave:
        st.session_state["revisao_aberta"] = (chave, atual.copy())
    original = st.session_state["revisao_aberta"][1]
    notas = st.session_state.setdefault("notas_revisao", {})
    arquivos = [a.strip() for a in str(original.get("csv_associado") or "").split(";") if a.strip()]
    st.divider()
    st.text(f"Em revisão · {selecionado[1]} · {original['titulo']}")
    with st.form(f"revisar_{chave}", enter_to_submit=False):
        titulo = st.text_input("Título", str(original["titulo"]))
        descricao = st.text_area("Descrição", str(original["descricao"]))
        texto = st.text_area("Texto analítico", str(original["texto"]), height=220)
        nota = st.text_area("Observações desta sessão", notas.get(chave, ""))
        st.caption("Ao salvar, as observações ficam apenas nesta sessão. Não são compartilhadas nem exportadas.")
        previa = False
        if arquivos:
            arquivo = st.selectbox("CSV associado", arquivos, format_func=nome_csv)
            previa = st.form_submit_button("Consultar CSV")
        else:
            st.caption("Sem CSV associado.")
        st.divider()
        st.markdown("#### Decisão editorial")
        salvar, aprovar, devolver = st.columns([3, 2, 4])
        manter = salvar.form_submit_button("Salvar em revisão", width="stretch")
        aprovado = aprovar.form_submit_button("Aprovar", type="primary", width="stretch")
        rascunho = devolver.form_submit_button("Voltar para Rascunho", width="stretch")

    if previa:
        _consultar_csv(arquivo, mostrar_drive)
    if not (manter or aprovado or rascunho):
        return
    if not titulo.strip() or not descricao.strip():
        st.error("Título e descrição são obrigatórios.")
        return
    status = "Aprovado" if aprovado else "Rascunho" if rascunho else "Em revisão"
    dados = dict(original, titulo=titulo.strip(), descricao=descricao.strip(), texto=texto, status=status)
    try:
        repositorio_sheets.atualizar_conteudo(dados, original)
    except ValueError as erro:
        st.error(str(erro))
        return
    except Exception:
        st.error("Não foi possível confirmar a gravação. Confira o conteúdo antes de tentar novamente.")
        return
    notas[chave] = nota
    st.session_state.pop("revisao_aberta", None)
    st.session_state["mensagem_sucesso"] = f"Conteúdo atualizado · {status}"
    st.rerun()
