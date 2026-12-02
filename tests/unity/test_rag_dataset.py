import json
from pathlib import Path

from pypdf import PdfReader


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DATASET_PATH = DATA_DIR / "evaluation" / "rag_dataset.json"
CATALOG_PATH = DATA_DIR / "catalogo_fontes.json"
QUERY_TYPES = {"positive", "contextualized", "negative"}


def _carregar_json(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def test_dataset_tem_metadados_e_casos_identificaveis():
    dataset = _carregar_json(DATASET_PATH)
    casos = dataset["cases"]

    assert dataset["dataset_id"] == "rag-ground-truth-v1"
    assert dataset["version"] == 1
    assert dataset["labeling_unit"] == "document"
    assert isinstance(casos, list) and casos

    case_ids = [caso["case_id"] for caso in casos]
    assert all(isinstance(case_id, str) and case_id.strip() for case_id in case_ids)
    assert len(case_ids) == len(set(case_ids))
    assert {caso["query_type"] for caso in casos} == QUERY_TYPES


def test_rotulos_apontam_para_documentos_do_catalogo():
    dataset = _carregar_json(DATASET_PATH)
    catalogo = _carregar_json(CATALOG_PATH)
    fontes = {
        fonte["document_id"]: fonte
        for fonte in catalogo["fontes"]
    }

    for caso in dataset["cases"]:
        assert isinstance(caso["query"], str) and caso["query"].strip()
        assert isinstance(caso["label_rationale"], str)
        assert caso["query_type"] in QUERY_TYPES

        esperados = caso["expected_document_ids"]
        assert isinstance(esperados, list)
        assert len(esperados) == len(set(esperados))
        assert set(esperados).issubset(fontes)
        if caso["query_type"] == "negative":
            assert esperados == []
        else:
            assert esperados

        fontes_base = {
            referencia["document_id"]
            for referencia in caso["evidence_basis"]
        }
        assert set(esperados).issubset(fontes_base)


def test_referencias_de_evidencia_usam_paginas_existentes_sem_rotulos_de_chunk():
    dataset = _carregar_json(DATASET_PATH)
    catalogo = _carregar_json(CATALOG_PATH)
    fontes = {
        fonte["document_id"]: fonte
        for fonte in catalogo["fontes"]
    }
    quantidades_paginas = {
        document_id: len(
            PdfReader(str(DATA_DIR / fonte["arquivo"])).pages
        )
        for document_id, fonte in fontes.items()
    }

    for caso in dataset["cases"]:
        assert "expected_chunk_ids" not in caso
        for referencia in caso["evidence_basis"]:
            document_id = referencia["document_id"]
            assert document_id in fontes
            paginas = referencia["pdf_pages"]
            assert isinstance(paginas, list) and paginas
            assert all(
                isinstance(pagina, int)
                and not isinstance(pagina, bool)
                and 1 <= pagina <= quantidades_paginas[document_id]
                for pagina in paginas
            )
            assert isinstance(referencia["note"], str) and referencia["note"].strip()
