
from datetime import datetime, timezone
from uuid import uuid4

from conexao_sheets import conectar_planilha


COLUNAS = [
    "id_projeto",
    "id_conteudo",
    "titulo",
    "descricao",
    "texto",
    "status",
    "csv_associado",
    "atualizado_em",
    "fonte_texto",
]

COLUNAS_PROJETOS = ("id_projeto", "nome")
COLUNAS_PLANILHAS = ("id_planilha_indicadores", "id_projeto", "nome", "referencia_fonte")
COLUNA_PLANILHA = "id_planilha_indicadores"


def listar_projetos():
    return conectar_planilha("PROJETOS", COLUNAS_PROJETOS).get_all_records()


def cadastrar_projeto(nome):
    nome = nome.strip()
    if not nome:
        raise ValueError("Informe o nome do projeto.")
    conectar_planilha("PROJETOS", COLUNAS_PROJETOS).append_row(
        [f"projeto-{uuid4().hex}", nome], value_input_option="RAW"
    )


def listar_planilhas_indicadores(id_projeto):
    aba = conectar_planilha("PLANILHAS_INDICADORES", COLUNAS_PLANILHAS)
    return [
        planilha for planilha in aba.get_all_records()
        if str(planilha["id_projeto"]) == id_projeto
    ]


def cadastrar_planilha_indicadores(id_projeto, nome, referencia_fonte):
    nome = nome.strip()
    referencia_fonte = referencia_fonte.strip()
    if not nome or not referencia_fonte:
        raise ValueError("Informe o nome da planilha e selecione um CSV.")
    if not any(str(projeto["id_projeto"]) == id_projeto for projeto in listar_projetos()):
        raise ValueError("O projeto selecionado não está disponível.")
    identificador = f"planilha-{uuid4().hex}"
    conectar_planilha("PLANILHAS_INDICADORES", COLUNAS_PLANILHAS).append_row(
        [identificador, id_projeto, nome, referencia_fonte], value_input_option="RAW"
    )
    return identificador


def referencias_csv_por_projeto(conteudos):
    """Agrupa referências por projeto sem modificar os registros."""
    referencias_por_projeto = {}
    for conteudo in conteudos:
        id_projeto = conteudo.get("id_projeto")
        projeto = "" if id_projeto is None else str(id_projeto).strip()
        if projeto:
            referencias = referencias_por_projeto.setdefault(projeto, set())
            valor = str(conteudo.get("csv_associado") or "")
            referencias.update(nome.strip() for nome in valor.split(";") if nome.strip())
    return referencias_por_projeto


def listar_conteudos(multiprojeto=False):
    """Consulta os conteúdos cadastrados no Google Sheets."""
    aba = (
        conectar_planilha("CONTEUDOS", [*COLUNAS, COLUNA_PLANILHA])
        if multiprojeto else conectar_planilha()
    )
    return aba.get_all_records()


def conteudos_da_planilha(conteudos, id_projeto, planilha):
    if planilha is None:
        return []
    identificador = str(planilha[COLUNA_PLANILHA])
    return [
        conteudo for conteudo in conteudos
        if str(conteudo.get("id_projeto")) == id_projeto
        and str(conteudo.get(COLUNA_PLANILHA)) == identificador
    ]


def _abrir_conteudos_para_gravacao(dados):
    id_planilha = dados.get(COLUNA_PLANILHA)
    if not id_planilha:
        return conectar_planilha(), COLUNAS, "I", None
    planilhas = listar_planilhas_indicadores(str(dados["id_projeto"]))
    planilha = next(
        (item for item in planilhas if str(item[COLUNA_PLANILHA]) == str(id_planilha)),
        None,
    )
    if planilha is None:
        raise ValueError("A planilha selecionada não pertence ao projeto.")
    colunas = [*COLUNAS, COLUNA_PLANILHA]
    aba = conectar_planilha("CONTEUDOS", colunas)
    if aba.row_values(1) != colunas:
        raise ValueError("O cabeçalho de conteúdos ainda precisa da migração multiprojeto.")
    return aba, colunas, "J", planilha


def cadastrar_conteudo(dados):
    """Cadastra um conteúdo sem duplicar seus identificadores."""
    aba, colunas, _, planilha = _abrir_conteudos_para_gravacao(dados)
    registros = aba.get_all_records()

    for registro in registros:
        if (
            str(registro["id_projeto"]) == str(dados["id_projeto"])
            and str(registro["id_conteudo"]) == str(dados["id_conteudo"])
        ):
            raise ValueError(
                "Já existe um conteúdo com esses IDs."
            )

    novo_registro = dados.copy()
    if planilha is not None:
        novo_registro["csv_associado"] = planilha["referencia_fonte"]

    novo_registro["fonte_texto"] = novo_registro.get(
        "fonte_texto", ""
    )

    novo_registro["atualizado_em"] = (
        datetime.now(timezone.utc).isoformat()
    )

    aba.append_row(
        [novo_registro.get(coluna, "") for coluna in colunas],
        value_input_option="RAW",
    )


def atualizar_conteudo(dados, registro_original):
    """Atualiza o conteúdo, verificando alterações anteriores."""
    if any(
        str(dados[campo]) != str(registro_original.get(campo, ""))
        for campo in ("id_projeto", "id_conteudo")
    ):
        raise ValueError("Os identificadores do conteúdo não podem ser alterados pela edição.")
    if str(dados.get(COLUNA_PLANILHA, "")) != str(registro_original.get(COLUNA_PLANILHA, "")):
        raise ValueError("A planilha do conteúdo não pode ser alterada pela edição.")
    aba, colunas, ultima_coluna, planilha = _abrir_conteudos_para_gravacao(dados)
    registros = aba.get_all_records()

    campos_monitorados = [
        "titulo",
        "descricao",
        "texto",
        "status",
        "csv_associado",
        "atualizado_em",
        "fonte_texto",
        COLUNA_PLANILHA,
    ]

    for numero_linha, registro in enumerate(registros, start=2):
        if (
            str(registro["id_projeto"]) == str(dados["id_projeto"])
            and str(registro["id_conteudo"]) == str(dados["id_conteudo"])
        ):
            alteracoes = [
                campo
                for campo in campos_monitorados
                if str(registro.get(campo, ""))
                != str(registro_original.get(campo, ""))
            ]

            if alteracoes:
                raise ValueError(
                    "Este conteúdo foi alterado desde que "
                    "você abriu o formulário. Atualize a "
                    "página antes de salvar novamente. "
                    "Campos alterados: "
                    + ", ".join(alteracoes)
                )

            novo_registro = dados.copy()
            if planilha is not None:
                novo_registro["csv_associado"] = registro.get("csv_associado", "")

            # Preserva a fonte existente quando não informada.
            if "fonte_texto" not in novo_registro:
                novo_registro["fonte_texto"] = registro.get(
                    "fonte_texto", ""
                )

            novo_registro["atualizado_em"] = (
                datetime.now(timezone.utc).isoformat()
            )

            aba.update(
                range_name=f"A{numero_linha}:{ultima_coluna}{numero_linha}",
                values=[
                    [
                        novo_registro.get(coluna, "")
                        for coluna in colunas
                    ]
                ],
                value_input_option="RAW",
            )

            return

    raise ValueError(
        "Conteúdo não encontrado na planilha."
    )
