import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from langchain_core.documents import Document

from services import ingestao_documentos, processamento_texto
from services.processamento_texto import (
    gerar_chunk_id,
    processar_documentos_do_catalogo,
)


def _criar_pdf_ficticio(diretorio_dados: Path, caminho_relativo: str) -> Path:
    destino = diretorio_dados / caminho_relativo
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b"%PDF-1.4\n%ficticio\n")
    return destino


def _escrever_catalogo(caminho_catalogo: Path, fontes: list[dict]) -> None:
    caminho_catalogo.write_text(
        json.dumps({"fontes": fontes}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _fonte_base(
    document_id: str = "doc-forca-001",
    categoria: str = "forca",
    arquivo: str = "documentos/forca/guia.pdf",
    titulo: str = "Guia de Força",
    tipo_documento: str = "guia",
    **extras,
) -> dict:
    fonte = {
        "document_id": document_id,
        "categoria": categoria,
        "arquivo": arquivo,
        "titulo": titulo,
        "autor": None,
        "ano": None,
        "doi": None,
        "tipo_documento": tipo_documento,
        "tipo_estudo": None,
    }
    fonte.update(extras)
    return fonte


def _mock_pypdf_por_caminho(monkeypatch, mapa_paginas: dict[Path, list[Document]]):
    caminhos_carregados: list[Path] = []

    class FakeLoader:
        def __init__(self, caminho: str):
            self.caminho = Path(caminho).resolve()
            caminhos_carregados.append(self.caminho)

        def load(self):
            return [
                Document(
                    page_content=doc.page_content,
                    metadata=dict(doc.metadata),
                )
                for doc in mapa_paginas.get(self.caminho, [])
            ]

    monkeypatch.setattr(processamento_texto, "PyPDFLoader", FakeLoader)
    return caminhos_carregados


def test_carrega_apenas_documentos_registrados_no_catalogo(tmp_path, monkeypatch):
    pdf_registrado = _criar_pdf_ficticio(tmp_path, "documentos/forca/registrado.pdf")
    pdf_nao_registrado = _criar_pdf_ficticio(
        tmp_path, "documentos/forca/nao_registrado.pdf"
    )

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [_fonte_base(arquivo="documentos/forca/registrado.pdf")],
    )

    caminhos_carregados = _mock_pypdf_por_caminho(
        monkeypatch,
        {
            pdf_registrado.resolve(): [
                Document(
                    page_content="Conteúdo sobre força.",
                    metadata={"source": str(pdf_registrado), "page": 0},
                )
            ],
            pdf_nao_registrado.resolve(): [
                Document(
                    page_content="Não deve ser carregado.",
                    metadata={"source": str(pdf_nao_registrado), "page": 0},
                )
            ],
        },
    )

    chunks = processar_documentos_do_catalogo(
        caminho_catalogo, diretorio_dados=tmp_path
    )

    assert caminhos_carregados == [pdf_registrado.resolve()]
    assert len(chunks) == 1
    assert chunks[0].page_content == "Conteúdo sobre força."


def test_associa_metadados_bibliograficos_e_pagina_preservada(
    tmp_path, monkeypatch
):
    pdf_path = _criar_pdf_ficticio(tmp_path, "documentos/hipertrofia/artigo.pdf")
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [
            _fonte_base(
                document_id="doc-hipertrofia-001",
                categoria="hipertrofia",
                arquivo="documentos/hipertrofia/artigo.pdf",
                titulo="Hipertrofia Baseada em Evidências",
                autor="Schoenfeld et al.",
                ano=2021,
                doi="10.1234/hiper.2021",
                tipo_documento="artigo",
                tipo_estudo="revisão sistemática",
            )
        ],
    )

    _mock_pypdf_por_caminho(
        monkeypatch,
        {
            pdf_path.resolve(): [
                Document(
                    page_content="Texto da página 3.",
                    metadata={
                        "source": str(pdf_path),
                        "page": 2,
                        "page_label": "3",
                    },
                )
            ]
        },
    )

    chunks = processar_documentos_do_catalogo(
        caminho_catalogo, diretorio_dados=tmp_path
    )

    assert len(chunks) == 1
    meta = chunks[0].metadata
    assert meta["document_id"] == "doc-hipertrofia-001"
    assert meta["titulo"] == "Hipertrofia Baseada em Evidências"
    assert meta["autor"] == "Schoenfeld et al."
    assert meta["ano"] == 2021
    assert meta["doi"] == "10.1234/hiper.2021"
    assert meta["categoria"] == "hipertrofia"
    assert meta["tipo_documento"] == "artigo"
    assert meta["tipo_estudo"] == "revisão sistemática"
    assert meta["source"] == str(pdf_path)
    assert meta["page"] == 2
    assert meta["page_label"] == "3"
    assert meta["pagina"] == 3


def test_preserva_metadados_durante_chunking_e_gera_ids_deterministicos(
    tmp_path, monkeypatch
):
    pdf_path = _criar_pdf_ficticio(tmp_path, "documentos/forca/longo.pdf")
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [_fonte_base(arquivo="documentos/forca/longo.pdf")],
    )

    texto_longo = ("Treinamento de força máxima com carga progressiva. " * 25).strip()
    _mock_pypdf_por_caminho(
        monkeypatch,
        {
            pdf_path.resolve(): [
                Document(
                    page_content=texto_longo,
                    metadata={"source": str(pdf_path), "page": 0},
                )
            ]
        },
    )

    chunks_exec_1 = processar_documentos_do_catalogo(
        caminho_catalogo,
        diretorio_dados=tmp_path,
        chunk_size=150,
        chunk_overlap=20,
    )
    chunks_exec_2 = processar_documentos_do_catalogo(
        caminho_catalogo,
        diretorio_dados=tmp_path,
        chunk_size=150,
        chunk_overlap=20,
    )

    assert len(chunks_exec_1) > 1
    ids_1 = [c.metadata["chunk_id"] for c in chunks_exec_1]
    ids_2 = [c.metadata["chunk_id"] for c in chunks_exec_2]

    assert ids_1 == ids_2
    assert ids_1 == [
        gerar_chunk_id("doc-forca-001", i) for i in range(len(chunks_exec_1))
    ]
    for chunk in chunks_exec_1:
        assert chunk.metadata["document_id"] == "doc-forca-001"
        assert chunk.metadata["categoria"] == "forca"
        assert chunk.metadata["pagina"] == 1
        assert chunk.metadata["source"] == str(pdf_path)


def test_documentos_distintos_geram_chunk_ids_distintos(tmp_path, monkeypatch):
    pdf_1 = _criar_pdf_ficticio(tmp_path, "documentos/forca/doc1.pdf")
    pdf_2 = _criar_pdf_ficticio(tmp_path, "documentos/recuperacao/doc2.pdf")
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [
            _fonte_base(
                document_id="doc-forca-001",
                categoria="forca",
                arquivo="documentos/forca/doc1.pdf",
                titulo="Doc Força",
            ),
            _fonte_base(
                document_id="doc-recuperacao-001",
                categoria="recuperacao",
                arquivo="documentos/recuperacao/doc2.pdf",
                titulo="Doc Recuperação",
            ),
        ],
    )

    _mock_pypdf_por_caminho(
        monkeypatch,
        {
            pdf_1.resolve(): [
                Document(
                    page_content="Texto idêntico.",
                    metadata={"source": str(pdf_1), "page": 0},
                )
            ],
            pdf_2.resolve(): [
                Document(
                    page_content="Texto idêntico.",
                    metadata={"source": str(pdf_2), "page": 0},
                )
            ],
        },
    )

    chunks = processar_documentos_do_catalogo(
        caminho_catalogo, diretorio_dados=tmp_path
    )

    ids = [c.metadata["chunk_id"] for c in chunks]
    assert len(ids) == 2
    assert len(set(ids)) == 2
    assert ids[0].startswith("doc-forca-001::")
    assert ids[1].startswith("doc-recuperacao-001::")


def test_campos_bibliograficos_nulos_e_sanitizacao_para_indexacao(
    tmp_path, monkeypatch
):
    pdf_path = _criar_pdf_ficticio(tmp_path, "documentos/condicionamento/guia.pdf")
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [
            _fonte_base(
                document_id="doc-cond-001",
                categoria="condicionamento",
                arquivo="documentos/condicionamento/guia.pdf",
                titulo="Guia de Condicionamento",
            )
        ],
    )

    _mock_pypdf_por_caminho(
        monkeypatch,
        {
            pdf_path.resolve(): [
                Document(
                    page_content="Trecho de condicionamento.",
                    metadata={"source": str(pdf_path), "page": 0},
                )
            ]
        },
    )

    chunks = processar_documentos_do_catalogo(
        caminho_catalogo, diretorio_dados=tmp_path
    )

    assert chunks[0].metadata["autor"] is None
    assert chunks[0].metadata["ano"] is None
    assert chunks[0].metadata["doi"] is None
    assert chunks[0].metadata["tipo_estudo"] is None

    chroma_mock = Mock()
    embeddings_fake = object()
    monkeypatch.setattr(
        ingestao_documentos, "obter_modelo_embeddings", lambda: embeddings_fake
    )
    monkeypatch.setattr(ingestao_documentos, "Chroma", chroma_mock)

    ingestao_documentos.popular_banco_vetorial(
        caminho_catalogo=str(caminho_catalogo),
        diretorio_banco=str(tmp_path / "chroma_fake"),
        diretorio_dados=str(tmp_path),
    )

    _, kwargs = chroma_mock.from_documents.call_args
    docs_indexados = kwargs["documents"]
    ids_indexados = kwargs["ids"]

    assert ids_indexados == ["doc-cond-001::chunk-0000"]
    assert "autor" not in docs_indexados[0].metadata
    assert "ano" not in docs_indexados[0].metadata
    assert "doi" not in docs_indexados[0].metadata
    assert "tipo_estudo" not in docs_indexados[0].metadata
    assert docs_indexados[0].metadata["document_id"] == "doc-cond-001"
    assert chunks[0].metadata["autor"] is None


def test_catalogo_invalido_impede_processamento(tmp_path, monkeypatch):
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [_fonte_base(categoria="categoria_inexistente")],
    )

    loader_chamado = Mock()
    monkeypatch.setattr(processamento_texto, "PyPDFLoader", loader_chamado)

    with pytest.raises(ValueError, match="categoria inválida"):
        processar_documentos_do_catalogo(
            caminho_catalogo, diretorio_dados=tmp_path
        )

    loader_chamado.assert_not_called()


def test_pdf_ou_diretorio_ausente_lanca_erro(tmp_path):
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(
        caminho_catalogo,
        [_fonte_base(arquivo="documentos/forca/inexistente.pdf")],
    )

    with pytest.raises(FileNotFoundError, match="não encontrado"):
        processar_documentos_do_catalogo(
            caminho_catalogo, diretorio_dados=tmp_path
        )
