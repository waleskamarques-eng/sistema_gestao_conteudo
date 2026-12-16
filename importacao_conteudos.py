"""Prévia e confirmação de lotes, compartilhadas pela aplicação e pela demo."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import streamlit as st

from contexto_projeto import nome_csv, quantidade, tabela_conteudos
from importador_json import (
    CAMPOS_OBRIGATORIOS, preparar_conteudo_sheets, validar_conteudos_para_gravacao,
    validar_estrutura, validar_item, verificar_duplicidades,
)
from repositorio_sheets import COLUNA_PLANILHA, cadastrar_conteudo, listar_conteudos


def modelo_lote(projeto, planilha):
    modelo = json.loads(Path(__file__).with_name("modelo_conteudo.json").read_text(encoding="utf-8"))
    exemplo = modelo["conteudos"][0]
    if planilha:
        modelo["projeto"] = {"id_projeto": projeto, COLUNA_PLANILHA: planilha[COLUNA_PLANILHA]}
        exemplo["arquivos_dados"] = [planilha["referencia_fonte"]]
    return json.dumps(modelo, ensure_ascii=False, indent=2).encode("utf-8")


def _conferir_destino(objeto, projeto, planilha):
    if "id_projeto" in objeto and str(objeto["id_projeto"]).strip() != projeto:
        raise ValueError("O projeto do JSON diverge do projeto selecionado.")
    if COLUNA_PLANILHA in objeto and (
        not planilha or objeto[COLUNA_PLANILHA] != planilha[COLUNA_PLANILHA]
    ):
        raise ValueError("A planilha do JSON diverge da planilha selecionada.")


def analisar_lote(dados, projeto, planilha, registros):
    validar_estrutura(dados)
    projeto = projeto or dados["projeto"]["id_projeto"].strip()
    _conferir_destino(dados, projeto, planilha)
    _conferir_destino(dados["projeto"], projeto, planilha)
    itens = dados["conteudos"]
    if not itens:
        raise ValueError("A lista conteudos está vazia.")
    frequencias = Counter(
        item["id_conteudo"].strip() for item in itens
        if isinstance(item, dict) and isinstance(item.get("id_conteudo"), str)
    )
    validos, problemas = {}, []
    candidatos = []
    for numero, item in enumerate(itens, 1):
        codigo = item.get("id_conteudo") if isinstance(item, dict) else None
        codigo = codigo.strip() if isinstance(codigo, str) else ""
        try:
            validar_item(item, numero)
            validar_conteudos_para_gravacao(dados, [item])
            _conferir_destino(item, projeto, planilha)
            if not item["descricao"].strip():
                raise ValueError("Preencha descricao.")
            if planilha and item["arquivos_dados"] not in ([], [planilha["referencia_fonte"]]):
                raise ValueError("arquivos_dados diverge do CSV da planilha.")
        except ValueError as erro:
            problemas.append({"Item": numero, "Código": codigo, "Tipo": "Inválido", "Motivo": str(erro)})
        else:
            candidatos.append((numero, codigo, item))
    _, existentes = verificar_duplicidades(
        {**dados, "conteudos": [item for _, _, item in candidatos]}, registros
    )
    cadastrados = {item["id_conteudo"].strip() for item in existentes}
    for numero, codigo, item in candidatos:
        if codigo in cadastrados or frequencias[codigo] > 1:
            motivo = "Já cadastrado no projeto" if codigo in cadastrados else "Código repetido no lote"
            problemas.append({"Item": numero, "Código": codigo, "Tipo": "Duplicado", "Motivo": motivo})
        else:
            validos[codigo] = item
    return validos, problemas


def _gravar(dados, selecionados, planilha, status):
    confirmados = []
    try:
        atuais = listar_conteudos(planilha is not None)
        novos, existentes = verificar_duplicidades({**dados, "conteudos": selecionados}, atuais)
        if novos:
            validar_conteudos_para_gravacao(dados, novos)
        for item in novos:
            registro = preparar_conteudo_sheets(dados["projeto"]["id_projeto"], item)
            registro["status"] = status
            if planilha:
                registro[COLUNA_PLANILHA] = planilha[COLUNA_PLANILHA]
                registro["csv_associado"] = planilha["referencia_fonte"]
            cadastrar_conteudo(registro)
            confirmados.append(registro["id_conteudo"])
    except Exception:
        return False, confirmados, "Importação interrompida. Confira a base e confirme novamente os pendentes."
    return True, confirmados, f"Importação concluída. Já cadastrados durante a confirmação: {quantidade(len(existentes))}."


def mostrar_importacao(contexto, registros, arquivos=None):
    projeto, planilha = contexto or (None, None)
    st.subheader("Importação de conteúdos")
    if planilha:
        st.text(f"CSV de destino · {nome_csv(planilha['referencia_fonte'], arquivos)}")
    else:
        st.info("O projeto e os arquivos de destino são definidos no JSON.")
    st.markdown("#### 1. Preparar o lote")
    st.write("Baixe o modelo, substitua o exemplo e use um código único para cada conteúdo.")
    st.download_button("Baixar modelo JSON", modelo_lote(projeto, planilha),
                       file_name="modelo_conteudos.json", mime="application/json")
    with st.expander("Campos obrigatórios e regras do modelo"):
        st.write("Mantenha os dados do projeto. Inclua um objeto por conteúdo na lista conteudos.")
        st.code(", ".join(sorted(CAMPOS_OBRIGATORIOS)), language=None)
        st.write("Informe código, título, descrição e origem do texto. O texto analítico pode ficar vazio. "
                 "Use Rascunho, Em revisão ou Aprovado no arquivo. A situação escolhida na prévia "
                 "será aplicada a todo o lote.")
        if planilha:
            st.write("Em arquivos_dados, mantenha a lista do modelo ou use [] para herdar o CSV ativo.")
    st.markdown("#### 2. Carregar e validar")
    destino = (projeto, planilha[COLUNA_PLANILHA], planilha["referencia_fonte"]) if planilha else ()
    modo = st.radio("Origem do JSON", ["Arquivo", "Colar JSON"], horizontal=True)
    if modo == "Arquivo":
        arquivo = st.file_uploader("Arraste o arquivo JSON ou clique para procurar", type=["json"], key=f"arquivo_lote_{destino}")
        entrada = arquivo.getvalue() if arquivo else b""
    else:
        entrada = st.text_area("Cole o JSON", placeholder="Cole aqui o conteúdo do arquivo JSON", height=200, key=f"texto_lote_{destino}").encode()
    if not entrada:
        return
    lote = sha256(entrada).hexdigest()
    resultado = st.session_state.pop("resultado_lote", None)
    if resultado and resultado[:2] == (destino, lote):
        st.session_state.pop(resultado[-1], None)
        sucesso, ids, mensagem = resultado[2:5]
        aviso = st.success if sucesso else st.error
        aviso(f"{mensagem} Gravações confirmadas: {quantidade(len(ids))}.")
        if ids:
            st.text("Códigos importados: " + ", ".join(ids))
    try:
        dados = json.loads(entrada.decode("utf-8-sig"))
        validos, problemas = analisar_lote(dados, projeto, planilha, registros)
    except json.JSONDecodeError as erro:
        st.error(f"JSON inválido na linha {erro.lineno}, coluna {erro.colno}.")
        return
    except (UnicodeError, RecursionError):
        st.error("Confira a codificação UTF-8 e o nível de aninhamento do JSON.")
        return
    except ValueError as erro:
        st.error(str(erro))
        return
    if not planilha:
        st.text(f"Projeto de destino · {dados['projeto']['id_projeto']}")
    duplicados = sum(p["Tipo"] == "Duplicado" for p in problemas)
    a, b, c = st.columns(3)
    a.metric("Válidos", quantidade(len(validos)))
    b.metric("Inválidos", quantidade(len(problemas) - duplicados))
    c.metric("Duplicados", quantidade(duplicados))
    if problemas:
        st.dataframe(problemas, hide_index=True, width="stretch")
    if not validos:
        return
    st.markdown("#### 3. Conferir e importar")
    st.caption("Somente os válidos entram na seleção. A situação abaixo substitui a do arquivo.")
    status = st.selectbox("Situação inicial", ["Rascunho", "Em revisão"])
    chave = f"selecao_lote_{destino}_{lote}"
    todos, limpar = st.columns(2)
    if todos.button("Selecionar todos os válidos"):
        st.session_state[chave] = list(validos)
    if limpar.button("Limpar seleção"):
        st.session_state[chave] = []
    ids = st.multiselect("Conteúdos a importar", list(validos),
                         default=None if chave in st.session_state else list(validos), key=chave,
                         placeholder="Escolha os conteúdos", format_func=lambda codigo: f"{codigo} · {validos[codigo]['titulo']}")
    if not ids:
        st.info("Selecione pelo menos um conteúdo válido.")
        return
    selecionados = [validos[codigo] for codigo in ids]
    st.write(f"Selecionados: **{quantidade(len(ids))} de {quantidade(len(validos))}**")
    tabela_conteudos([
        {**preparar_conteudo_sheets(dados["projeto"]["id_projeto"], item), "status": status,
         **({"csv_associado": planilha["referencia_fonte"]} if planilha else {})}
        for item in selecionados
    ], arquivos)
    assinatura = sha256(repr((destino, lote, ids, status)).encode()).hexdigest()
    confirmar = st.checkbox("Revisei a prévia e autorizo a gravação dos selecionados",
                            key=f"confirmar_{assinatura}")
    if st.button("Importar conteúdos novos", disabled=not confirmar, type="primary",
                 key=f"gravar_{assinatura}") and confirmar:
        resultado = _gravar(dados, selecionados, planilha, status)
        st.session_state["resultado_lote"] = (destino, lote, *resultado, f"confirmar_{assinatura}")
        st.rerun()
