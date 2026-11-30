from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from services.geracao_embeddings import obter_modelo_embeddings


def _validar_parametros_busca(
    query: str,
    diretorio_banco: str,
    top_k: int,
) -> None:
    """Valida os parâmetros básicos da consulta semântica."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("A consulta 'query' deve ser uma string não vazia.")
    if not isinstance(diretorio_banco, str) or not diretorio_banco.strip():
        raise ValueError(
            "O parâmetro 'diretorio_banco' deve ser uma string não vazia."
        )
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("O parâmetro 'top_k' deve ser um inteiro positivo.")


def _construir_filtro(
    categoria: str | None = None,
    document_id: str | None = None,
    tipo_documento: str | None = None,
) -> dict[str, Any] | None:
    """Monta o filtro compatível com a sintaxe `where` do ChromaDB."""
    campos = (
        ("categoria", categoria),
        ("document_id", document_id),
        ("tipo_documento", tipo_documento),
    )

    condicoes: list[dict[str, str]] = []
    for nome, valor in campos:
        if valor is None:
            continue
        if not isinstance(valor, str):
            raise ValueError(
                f"O filtro '{nome}' deve ser uma string ou None."
            )
        valor_limpo = valor.strip()
        if valor_limpo:
            condicoes.append({nome: valor_limpo})

    if not condicoes:
        return None
    if len(condicoes) == 1:
        return condicoes[0]
    return {"$and": condicoes}


def _converter_documento_em_evidencia(doc: Any) -> dict[str, Any]:
    """Converte um documento retornado pelo ChromaDB em evidência estruturada."""
    metadata = dict(getattr(doc, "metadata", {}) or {})
    conteudo = getattr(doc, "page_content", "")

    return {
        "document_id": metadata.get("document_id"),
        "chunk_id": metadata.get("chunk_id"),
        "titulo": metadata.get("titulo"),
        "autor": metadata.get("autor"),
        "ano": metadata.get("ano"),
        "doi": metadata.get("doi"),
        "categoria": metadata.get("categoria"),
        "tipo_documento": metadata.get("tipo_documento"),
        "tipo_estudo": metadata.get("tipo_estudo"),
        "pagina": metadata.get("pagina"),
        "source": metadata.get("source"),
        "conteudo": conteudo,
    }


def buscar_evidencias_exercicios(
    query: str,
    diretorio_banco: str,
    categoria: str | None = None,
    document_id: str | None = None,
    tipo_documento: str | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    """Busca evidências no ChromaDB preservando metadados bibliográficos."""
    _validar_parametros_busca(query, diretorio_banco, top_k)
    filtro = _construir_filtro(
        categoria=categoria,
        document_id=document_id,
        tipo_documento=tipo_documento,
    )

    embeddings = obter_modelo_embeddings()
    vectorstore = Chroma(
        persist_directory=diretorio_banco,
        embedding_function=embeddings,
    )

    resultados = vectorstore.similarity_search(query, k=top_k, filter=filtro)
    evidencias = [
        _converter_documento_em_evidencia(doc) for doc in resultados
    ]

    return {
        "query": query,
        "resultados": evidencias,
    }


def buscar_contexto_exercicios(
    query: str,
    diretorio_banco: str,
    categoria: str | None = None,
    top_k: int = 3,
) -> str:
    """Função legada que retorna os trechos recuperados concatenados."""
    resposta = buscar_evidencias_exercicios(
        query=query,
        diretorio_banco=diretorio_banco,
        categoria=categoria,
        top_k=top_k,
    )
    textos_recuperados = [item["conteudo"] for item in resposta["resultados"]]
    return "\n\n---\n\n".join(textos_recuperados)


if __name__ == "__main__":
    raiz_projeto = Path(__file__).resolve().parents[1]
    contexto = buscar_contexto_exercicios(
        query="Qual a postura correta para o agachamento livre?",
        diretorio_banco=str(raiz_projeto / "chroma_db_treinai"),
        categoria="hipertrofia",
    )
    print(contexto)
