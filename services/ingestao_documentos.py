from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_core.documents import Document

from services.geracao_embeddings import obter_modelo_embeddings
from services.processamento_texto import processar_documentos_do_catalogo


def _sanitizar_metadados_chroma(metadata: dict[str, Any]) -> dict[str, Any]:
    """Remove campos nulos dos metadados para compatibilidade com o ChromaDB."""
    return {
        chave: valor
        for chave, valor in metadata.items()
        if valor is not None
    }


def preparar_chunks_para_indexacao(chunks: list[Any]) -> tuple[list[Document], list[str]]:
    """Prepara cópias dos chunks com metadados sanitizados e extrai os chunk_ids."""
    documentos_indexaveis: list[Document] = []
    ids: list[str] = []

    for chunk in chunks:
        metadata_original = dict(getattr(chunk, "metadata", {}) or {})
        chunk_id = metadata_original.get("chunk_id")
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("Todo chunk indexado deve possuir um 'chunk_id' válido.")

        documentos_indexaveis.append(
            Document(
                page_content=chunk.page_content,
                metadata=_sanitizar_metadados_chroma(metadata_original),
            )
        )
        ids.append(chunk_id)

    return documentos_indexaveis, ids


def popular_banco_vetorial(
    caminho_catalogo: str,
    diretorio_banco: str,
    diretorio_dados: str | None = None,
):
    """Orquestra a ingestão de documentos registrados no catálogo para o ChromaDB."""
    chunks = processar_documentos_do_catalogo(
        caminho_catalogo=caminho_catalogo,
        diretorio_dados=diretorio_dados,
    )
    documentos_indexaveis, ids = preparar_chunks_para_indexacao(chunks)
    embeddings = obter_modelo_embeddings()

    vectorstore = Chroma.from_documents(
        documents=documentos_indexaveis,
        embedding=embeddings,
        ids=ids,
        persist_directory=diretorio_banco,
    )
    return vectorstore


if __name__ == "__main__":
    raiz_projeto = Path(__file__).resolve().parents[1]
    caminho_catalogo = raiz_projeto / "data" / "catalogo_fontes.json"
    diretorio_dados = raiz_projeto / "data"
    diretorio_banco = raiz_projeto / "chroma_db_treinai"
    popular_banco_vetorial(
        caminho_catalogo=str(caminho_catalogo),
        diretorio_banco=str(diretorio_banco),
        diretorio_dados=str(diretorio_dados),
    )
