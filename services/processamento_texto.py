from pathlib import Path
from typing import Any

from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from services.validacao_catalogo import validar_catalogo


def gerar_chunk_id(document_id: str, indice_chunk: int) -> str:
    """Gera um identificador determinístico para um chunk de um documento."""
    if not document_id or not document_id.strip():
        raise ValueError("document_id deve ser uma string não vazia.")
    if isinstance(indice_chunk, bool) or not isinstance(indice_chunk, int) or indice_chunk < 0:
        raise ValueError("indice_chunk deve ser um inteiro maior ou igual a zero.")
    return f"{document_id}::chunk-{indice_chunk:04d}"


def _extrair_pagina(metadata: dict[str, Any]) -> int | None:
    """Extrai o número da página (1-based) preservando a referência do loader."""
    pagina = metadata.get("page")
    if isinstance(pagina, int) and not isinstance(pagina, bool):
        return pagina + 1
    return None


def _associar_metadados_documento(
    paginas: list[Any],
    fonte: dict[str, Any],
    caminho_pdf: Path,
) -> None:
    """Associa metadados bibliográficos do catálogo às páginas extraídas."""
    for doc in paginas:
        metadata = dict(doc.metadata or {})
        metadata.setdefault("source", str(caminho_pdf))
        metadata["pagina"] = _extrair_pagina(metadata)
        metadata["document_id"] = fonte["document_id"]
        metadata["titulo"] = fonte["titulo"]
        metadata["autor"] = fonte.get("autor")
        metadata["ano"] = fonte.get("ano")
        metadata["doi"] = fonte.get("doi")
        metadata["categoria"] = fonte["categoria"]
        metadata["tipo_documento"] = fonte["tipo_documento"]
        metadata["tipo_estudo"] = fonte.get("tipo_estudo")
        doc.metadata = metadata


def processar_documentos_do_catalogo(
    caminho_catalogo: str | Path,
    diretorio_dados: str | Path | None = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> list[Any]:
    """Valida o catálogo, carrega apenas os PDFs registrados e gera chunks rastreáveis."""
    caminho = Path(caminho_catalogo)
    catalogo = validar_catalogo(caminho, diretorio_dados=diretorio_dados)

    raiz_dados = (
        Path(diretorio_dados).resolve()
        if diretorio_dados is not None
        else caminho.resolve().parent
    )

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    todos_chunks: list[Any] = []
    for fonte in catalogo["fontes"]:
        caminho_pdf = (raiz_dados / fonte["arquivo"]).resolve()
        loader = PyPDFLoader(str(caminho_pdf))
        paginas = loader.load()

        if not paginas:
            raise FileNotFoundError(
                f"Nenhum conteúdo extraído do PDF registrado: '{caminho_pdf}'."
            )

        _associar_metadados_documento(paginas, fonte, caminho_pdf)
        chunks_documento = text_splitter.split_documents(paginas)

        for indice_chunk, chunk in enumerate(chunks_documento):
            chunk.metadata = dict(chunk.metadata or {})
            chunk.metadata["chunk_id"] = gerar_chunk_id(
                fonte["document_id"], indice_chunk
            )

        todos_chunks.extend(chunks_documento)

    return todos_chunks


def carregar_e_dividir_textos(diretorio_raiz: str):
    """Carrega PDFs de um diretório e divide em chunks (fluxo legado)."""
    loader = DirectoryLoader(
        diretorio_raiz,
        glob="**/*.pdf",
        loader_cls=PyPDFLoader,
    )
    documentos = loader.load()

    if not documentos:
        raise FileNotFoundError(
            f"Nenhum documento PDF encontrado em: {diretorio_raiz}"
        )

    for doc in documentos:
        origem = doc.metadata.get("source")
        if origem:
            doc.metadata["categoria"] = Path(origem).parent.name

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
    )
    return text_splitter.split_documents(documentos)
