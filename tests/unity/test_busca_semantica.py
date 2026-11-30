from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services import busca_semantica, processamento_texto


def test_carrega_documentos_e_define_categoria_por_pasta(tmp_path, monkeypatch):
    documento = SimpleNamespace(
        metadata={"source": str(tmp_path / "forca" / "guia.pdf")}
    )
    loader = Mock()
    loader.load.return_value = [documento]
    monkeypatch.setattr(
        processamento_texto, "DirectoryLoader", Mock(return_value=loader)
    )

    splitter = Mock()
    splitter.split_documents.return_value = ["trecho"]
    monkeypatch.setattr(
        processamento_texto,
        "RecursiveCharacterTextSplitter",
        Mock(return_value=splitter),
    )

    resultado = processamento_texto.carregar_e_dividir_textos(str(tmp_path))

    assert documento.metadata["categoria"] == "forca"
    assert resultado == ["trecho"]
    splitter.split_documents.assert_called_once_with([documento])


def test_falha_quando_nao_encontra_documentos(monkeypatch, tmp_path):
    loader = Mock()
    loader.load.return_value = []
    monkeypatch.setattr(
        processamento_texto, "DirectoryLoader", Mock(return_value=loader)
    )

    with pytest.raises(
        FileNotFoundError,
        match="Nenhum documento PDF encontrado",
    ):
        processamento_texto.carregar_e_dividir_textos(str(tmp_path))


def test_busca_contexto_aplica_categoria_e_junta_resultados(monkeypatch):
    embeddings = object()
    vectorstore = Mock()
    vectorstore.similarity_search.return_value = [
        SimpleNamespace(page_content="Primeiro trecho"),
        SimpleNamespace(page_content="Segundo trecho"),
    ]
    chroma = Mock(return_value=vectorstore)
    monkeypatch.setattr(
        busca_semantica,
        "obter_modelo_embeddings",
        lambda: embeddings,
    )
    monkeypatch.setattr(busca_semantica, "Chroma", chroma)

    resultado = busca_semantica.buscar_contexto_exercicios(
        query="agachamento",
        diretorio_banco="banco",
        categoria="hipertrofia",
        top_k=2,
    )

    assert resultado == "Primeiro trecho\n\n---\n\nSegundo trecho"
    chroma.assert_called_once_with(
        persist_directory="banco",
        embedding_function=embeddings,
    )
    vectorstore.similarity_search.assert_called_once_with(
        "agachamento",
        k=2,
        filter={"categoria": "hipertrofia"},
    )


def test_busca_sem_categoria_nao_aplica_filtro(monkeypatch):
    vectorstore = Mock()
    vectorstore.similarity_search.return_value = []
    monkeypatch.setattr(
        busca_semantica,
        "obter_modelo_embeddings",
        lambda: object(),
    )
    monkeypatch.setattr(
        busca_semantica,
        "Chroma",
        Mock(return_value=vectorstore),
    )

    resultado = busca_semantica.buscar_contexto_exercicios(
        query="agachamento",
        diretorio_banco="banco",
    )

    assert resultado == ""
    vectorstore.similarity_search.assert_called_once_with(
        "agachamento",
        k=3,
        filter=None,
    )


def _mock_chroma(monkeypatch, documentos_retornados):
    embeddings = object()
    vectorstore = Mock()
    vectorstore.similarity_search.return_value = documentos_retornados
    chroma = Mock(return_value=vectorstore)

    monkeypatch.setattr(
        busca_semantica,
        "obter_modelo_embeddings",
        lambda: embeddings,
    )
    monkeypatch.setattr(busca_semantica, "Chroma", chroma)
    return chroma, vectorstore, embeddings


def test_busca_evidencias_sem_filtros_retorna_estrutura_e_metadados(
    monkeypatch,
):
    doc_1 = SimpleNamespace(
        page_content="Primeiro trecho sobre agachamento.",
        metadata={
            "document_id": "doc-hipertrofia-001",
            "chunk_id": "doc-hipertrofia-001::chunk-0000",
            "titulo": "Guia dos Movimentos de Musculação",
            "autor": "Delavier",
            "ano": 2020,
            "doi": "10.1000/abc",
            "categoria": "hipertrofia",
            "tipo_documento": "guia",
            "tipo_estudo": "manual técnico",
            "pagina": 12,
            "source": "documentos/hipertrofia/Guia.pdf",
        },
    )
    doc_2 = SimpleNamespace(
        page_content="Segundo trecho sobre agachamento.",
        metadata={
            "document_id": "doc-forca-001",
            "chunk_id": "doc-forca-001::chunk-0003",
            "titulo": "Exercícios no Treinamento",
            "categoria": "forca",
            "tipo_documento": "guia",
            "pagina": 5,
            "source": "documentos/forca/Exercicios.pdf",
        },
    )
    _, vectorstore, _ = _mock_chroma(monkeypatch, [doc_1, doc_2])

    resposta = busca_semantica.buscar_evidencias_exercicios(
        query="Qual a postura correta para o agachamento livre?",
        diretorio_banco="chroma_db_treinai",
        top_k=5,
    )

    vectorstore.similarity_search.assert_called_once_with(
        "Qual a postura correta para o agachamento livre?",
        k=5,
        filter=None,
    )
    assert resposta["query"] == "Qual a postura correta para o agachamento livre?"
    assert len(resposta["resultados"]) == 2

    evidencia_1, evidencia_2 = resposta["resultados"]
    assert evidencia_1 == {
        "document_id": "doc-hipertrofia-001",
        "chunk_id": "doc-hipertrofia-001::chunk-0000",
        "titulo": "Guia dos Movimentos de Musculação",
        "autor": "Delavier",
        "ano": 2020,
        "doi": "10.1000/abc",
        "categoria": "hipertrofia",
        "tipo_documento": "guia",
        "tipo_estudo": "manual técnico",
        "pagina": 12,
        "source": "documentos/hipertrofia/Guia.pdf",
        "conteudo": "Primeiro trecho sobre agachamento.",
    }
    assert evidencia_2["autor"] is None
    assert evidencia_2["ano"] is None
    assert evidencia_2["doi"] is None
    assert evidencia_2["tipo_estudo"] is None
    assert evidencia_2["conteudo"] == "Segundo trecho sobre agachamento."


@pytest.mark.parametrize(
    ("kwargs_filtro", "filtro_esperado"),
    [
        ({"categoria": "forca"}, {"categoria": "forca"}),
        ({"document_id": "doc-forca-001"}, {"document_id": "doc-forca-001"}),
        ({"tipo_documento": "artigo"}, {"tipo_documento": "artigo"}),
        (
            {
                "categoria": "hipertrofia",
                "document_id": "doc-hipertrofia-001",
                "tipo_documento": "guia",
            },
            {
                "$and": [
                    {"categoria": "hipertrofia"},
                    {"document_id": "doc-hipertrofia-001"},
                    {"tipo_documento": "guia"},
                ]
            },
        ),
    ],
)
def test_busca_evidencias_aplica_filtros_no_chromadb(
    monkeypatch, kwargs_filtro, filtro_esperado
):
    _, vectorstore, _ = _mock_chroma(monkeypatch, [])

    resposta = busca_semantica.buscar_evidencias_exercicios(
        query="desenvolvimento de força",
        diretorio_banco="chroma_db_treinai",
        top_k=4,
        **kwargs_filtro,
    )

    assert resposta == {
        "query": "desenvolvimento de força",
        "resultados": [],
    }
    vectorstore.similarity_search.assert_called_once_with(
        "desenvolvimento de força",
        k=4,
        filter=filtro_esperado,
    )


def test_busca_evidencias_trata_metadados_ausentes_sem_alterar_documento(
    monkeypatch,
):
    metadata_original = {"categoria": "recuperacao"}
    doc = SimpleNamespace(
        page_content="Trecho de pilates.",
        metadata=metadata_original,
    )
    _mock_chroma(monkeypatch, [doc])

    resposta = busca_semantica.buscar_evidencias_exercicios(
        query="mobilidade de coluna",
        diretorio_banco="chroma_db_treinai",
    )

    evidencia = resposta["resultados"][0]
    assert evidencia["categoria"] == "recuperacao"
    assert evidencia["document_id"] is None
    assert evidencia["chunk_id"] is None
    assert evidencia["titulo"] is None
    assert evidencia["pagina"] is None
    assert evidencia["source"] is None
    assert evidencia["conteudo"] == "Trecho de pilates."
    assert metadata_original == {"categoria": "recuperacao"}


@pytest.mark.parametrize(
    ("query", "diretorio_banco", "top_k"),
    [
        ("", "banco", 3),
        ("   ", "banco", 3),
        ("agachamento", "", 3),
        ("agachamento", "banco", 0),
        ("agachamento", "banco", -1),
        ("agachamento", "banco", True),
    ],
)
def test_busca_evidencias_rejeita_parametros_invalidos(
    query, diretorio_banco, top_k
):
    with pytest.raises(ValueError):
        busca_semantica.buscar_evidencias_exercicios(
            query=query,
            diretorio_banco=diretorio_banco,
            top_k=top_k,
        )


def test_busca_evidencias_propaga_erro_de_consulta_chromadb(monkeypatch):
    vectorstore = Mock()
    vectorstore.similarity_search.side_effect = RuntimeError("Falha no Chroma")
    monkeypatch.setattr(
        busca_semantica,
        "obter_modelo_embeddings",
        lambda: object(),
    )
    monkeypatch.setattr(
        busca_semantica,
        "Chroma",
        Mock(return_value=vectorstore),
    )

    with pytest.raises(RuntimeError, match="Falha no Chroma"):
        busca_semantica.buscar_evidencias_exercicios(
            query="agachamento",
            diretorio_banco="chroma_db_treinai",
        )
