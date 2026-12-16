import json
import logging
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import quote

import pandas as pd
import streamlit as st
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaInMemoryUpload, MediaIoBaseDownload

PREFIXO_CSV_DRIVE = "drive:"
LIMITE_CSV_DRIVE = 5 * 1024 * 1024
_LOG = logging.getLogger(__name__)
_MOTIVOS_LIMITE = {
    "dailyLimitExceeded",
    "rateLimitExceeded",
    "storageQuotaExceeded",
    "userRateLimitExceeded",
    "quotaExceeded",
}


class TokenDriveIndisponivel(RuntimeError):
    """O login atual não disponibiliza um token para o Drive."""


class ErroCSVDrive(ValueError):
    """Falha que pode ser exibida sem mostrar detalhes da API."""


class ReautenticacaoDrive(ErroCSVDrive):
    """A operação exige um novo login Google."""


class _BufferCSV(BytesIO):
    def write(self, dados):
        if self.tell() + len(dados) > LIMITE_CSV_DRIVE:
            raise ErroCSVDrive("O CSV do Drive excede o limite de 5 MiB.")
        return super().write(dados)


def _eh_csv(arquivo):
    mime = arquivo.get("mimeType", "")
    return (
        not arquivo.get("trashed", False)
        and not mime.startswith("application/vnd.google-apps.")
        and (mime in ("text/csv", "application/csv") or arquivo["name"].lower().endswith(".csv"))
    )


def _erro_drive(operacao, erro):
    status = erro.resp.status if isinstance(erro, HttpError) else None
    if isinstance(erro, (TokenDriveIndisponivel, RefreshError)) or status == 401:
        categoria = "autorizacao"
        falha = ReautenticacaoDrive("Entre novamente com o Google para usar o Drive.")
    elif status == 429 or (status == 403 and _limite_drive(erro)):
        categoria = "limite"
        falha = ErroCSVDrive("O Google Drive atingiu um limite de uso ou armazenamento.")
    elif status == 403:
        categoria = "permissao"
        falha = ErroCSVDrive(
            "O Drive negou permissão para esta operação. Confira a conta e as permissões de acesso."
        )
    elif status == 404:
        categoria = "arquivo_indisponivel"
        falha = ErroCSVDrive("O arquivo do Drive não foi encontrado ou está inacessível para esta conta.")
    else:
        categoria = "indisponibilidade" if isinstance(erro, OSError) or (
            status is not None and 500 <= status < 600
        ) else "falha"
        mensagem = "Não foi possível consultar o Google Drive. Tente novamente."
        if operacao == "enviar":
            mensagem = "Não foi possível confirmar o envio. Confira Meu Drive antes de tentar novamente."
        falha = ErroCSVDrive(mensagem)
    _LOG.warning(
        "Falha no Drive: operacao=%s categoria=%s excecao=%s status=%s",
        operacao, categoria, type(erro).__name__, status,
    )
    return falha


def _limite_drive(erro):
    try:
        detalhes = json.loads(erro.content)["error"]["errors"]
        return any(detalhe["reason"] in _MOTIVOS_LIMITE for detalhe in detalhes)
    except (KeyError, TypeError, ValueError):
        return False


def listar_csvs_drive():
    """Retorna referências e rótulos dos CSVs acessíveis à sessão atual."""
    arquivos_csv = {}
    ocorrencias = {}
    pagina = None
    try:
        arquivos = conectar_drive().files()
        while True:
            resposta = arquivos.list(
                q="trashed = false",
                fields="nextPageToken,files(id,name,mimeType,trashed)",
                pageSize=100,
                pageToken=pagina,
            ).execute()
            for arquivo in resposta.get("files", []):
                if _eh_csv(arquivo):
                    referencia = PREFIXO_CSV_DRIVE + arquivo["id"]
                    nome = arquivo["name"]
                    numero = ocorrencias.get(nome, 0) + 1
                    ocorrencias[nome] = numero
                    origem = "Drive" if numero == 1 else f"Drive · arquivo {numero}"
                    arquivos_csv[referencia] = f"{nome} ({origem})"
            pagina = resposta.get("nextPageToken")
            if not pagina:
                return dict(sorted(arquivos_csv.items(), key=lambda item: item[1].casefold()))
    except Exception as erro:
        raise _erro_drive("listar", erro) from None


def ler_csv_drive(referencia):
    """Lê um CSV autorizado pelo ID, sem baixar para disco."""
    prefixo, _, id_arquivo = referencia.partition(":")
    if prefixo + ":" != PREFIXO_CSV_DRIVE or not id_arquivo:
        raise ErroCSVDrive("A referência do CSV do Drive é inválida.")

    try:
        arquivos = conectar_drive().files()
        arquivo = arquivos.get(
            fileId=id_arquivo, fields="name,mimeType,trashed,size,capabilities(canDownload)"
        ).execute()
        if not _eh_csv(arquivo):
            raise ErroCSVDrive("O arquivo não é um CSV disponível no Drive.")
        if not arquivo.get("capabilities", {}).get("canDownload", True):
            raise ErroCSVDrive("Esta conta não tem permissão para baixar o arquivo do Drive.")
        if int(arquivo.get("size", 0)) > LIMITE_CSV_DRIVE:
            raise ErroCSVDrive("O CSV do Drive excede o limite de 5 MiB.")
        with _BufferCSV() as buffer:
            download = MediaIoBaseDownload(
                buffer, arquivos.get_media(fileId=id_arquivo), chunksize=256 * 1024
            )
            concluido = False
            while not concluido:
                _, concluido = download.next_chunk()
            buffer.seek(0)
            dados = pd.read_csv(buffer, encoding="utf-8-sig")
            if dados.empty:
                raise ErroCSVDrive("O CSV do Drive não contém registros.")
    except ErroCSVDrive:
        raise
    except (UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError):
        raise ErroCSVDrive("O arquivo do Drive não é um CSV UTF-8 legível.") from None
    except Exception as erro:
        raise _erro_drive("ler", erro) from None
    return arquivo["name"], dados


def conectar_drive():
    """Estabelece a conexão com o Google Drive do usuário autenticado."""

    token = st.user.tokens.get("access")

    if not token:
        raise TokenDriveIndisponivel(
            "Token de acesso Google indisponível."
        )

    credenciais = Credentials(token=token)

    return build(
        "drive",
        "v3",
        credentials=credenciais,
        cache_discovery=False,
    )


def testar_conexao_drive():
    """Verifica a comunicação com a API do Google Drive."""

    servico = conectar_drive()

    resultado = servico.about().get(
        fields="user(displayName)"
    ).execute()

    return resultado


def enviar_csv_drive(csv: bytes) -> str:
    """Cria um CSV na raiz de Meu Drive e retorna o link do arquivo."""
    try:
        servico = conectar_drive()
        data_hora = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S-%fZ")
        arquivo = servico.files().create(
            body={"name": f"conteudos_aprovados_{data_hora}.csv"},
            media_body=MediaInMemoryUpload(csv, mimetype="text/csv"),
            fields="id,webViewLink",
        ).execute()
        return arquivo.get("webViewLink") or (
            f"https://drive.google.com/open?id={quote(arquivo['id'], safe='')}"
        )
    except Exception as erro:
        raise _erro_drive("enviar", erro) from None
