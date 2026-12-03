import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from services import rag_evaluation_runner


ROOT_DIR = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT_DIR / "data" / "evaluation" / "rag_dataset.json"


def _escrever_dataset(caminho: Path, casos: list[dict]) -> None:
    caminho.write_text(
        json.dumps(
            {
                "dataset_id": "test-dataset",
                "version": 1,
                "cases": casos,
            }
        ),
        encoding="utf-8",
    )


def _caso(case_id: str, query: str, esperados: list[str]) -> dict:
    return {
        "case_id": case_id,
        "query_type": "positive",
        "query": query,
        "expected_document_ids": esperados,
    }


def _resultado(document_id: str, chunk_id: str) -> dict:
    return {
        "document_id": document_id,
        "chunk_id": chunk_id,
    }


def test_executa_dataset_completo_e_preserva_ordem_de_documentos_e_chunks(
    monkeypatch, tmp_path
):
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    recuperacoes_por_consulta = {
        "No treinamento de força, o que o artigo discute sobre ordenar exercícios multiarticulares e uniarticulares e priorizar grupos musculares maiores?": [
            _resultado("doc-forca-001", "chunk-force-1"),
            _resultado("doc-forca-001", "chunk-force-2"),
        ],
        "Quais exercícios e cuidados para quadríceps aparecem no guia, incluindo agachamento, leg press, avanço e extensão de perna?": [
            _resultado("doc-hipertrofia-001", "chunk-hypertrophy-1"),
        ],
        "Estou organizando uma rotina de academia em quatro dias com foco em quadríceps. Quais materiais do catálogo mostram uma divisão de quatro dias e exercícios ou cuidados específicos para quadríceps?": [
            _resultado("doc-condicionamento-001", "chunk-conditioning-1"),
            _resultado("doc-hipertrofia-001", "chunk-hypertrophy-2"),
        ],
        "Ao consultar material terapêutico sobre lombalgia crônica, quais princípios de respiração e alinhamento e quais exemplos de exercícios baseados em Pilates o guia apresenta?": [
            _resultado("doc-recuperacao-001", "chunk-recovery-1"),
        ],
        "Qual protocolo de suplementação de creatina e dose diária recomendada são apresentados nos documentos do catálogo?": [],
    }

    def buscar(*, query, diretorio_banco, top_k):
        assert diretorio_banco == str(diretorio_banco_obj)
        assert top_k == 3
        return {"query": query, "resultados": recuperacoes_por_consulta[query]}

    diretorio_banco_obj = diretorio_banco
    mock_busca = Mock(side_effect=buscar)
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset=DATASET_PATH,
        diretorio_banco=diretorio_banco,
        k=3,
    )

    assert avaliacao["dataset_id"] == "rag-ground-truth-v1"
    assert avaliacao["summary"] == {
        "total_cases": 5,
        "evaluated_cases": 5,
        "infrastructure_failures": 0,
    }
    assert len(avaliacao["results"]) == 5
    assert avaliacao["infrastructure_failures"] == []
    assert [item["case_id"] for item in avaliacao["results"]] == [
        "positive-strength-exercise-order",
        "positive-quadriceps-exercises",
        "contextualized-four-day-quadriceps-plan",
        "contextualized-pilates-chronic-low-back-pain",
        "negative-creatine-supplement-dosage",
    ]
    assert [
        (item["document_id"], item["chunk_id"], item["rank"])
        for item in avaliacao["results"][0]["retrieved_results"]
    ] == [
        ("doc-forca-001", "chunk-force-1", 1),
        ("doc-forca-001", "chunk-force-2", 2),
    ]
    assert avaliacao["results"][-1]["retrieved_results"] == []
    assert avaliacao["results"][-1]["metrics"] == {
        "recall_at_k": 0.0,
        "precision_at_k": 0.0,
        "hit_rate_at_k": 0.0,
        "reciprocal_rank": 0.0,
    }
    assert avaliacao["metrics"] == {
        "recall_at_k": 0.8,
        "precision_at_k": pytest.approx(1 / 3),
        "hit_rate_at_k": 0.8,
        "mean_reciprocal_rank": 0.8,
    }
    json.dumps(avaliacao, ensure_ascii=False)
    assert mock_busca.call_count == 5


def test_registra_falha_de_recuperacao_separada_de_resultado_negativo(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [
            _caso("infra-error", "consulta com erro", ["doc-a"]),
            _caso("empty-success", "consulta sem resultados", []),
        ],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    mock_busca = Mock(
        side_effect=[
            RuntimeError("Chroma indisponível"),
            {"resultados": []},
        ]
    )
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset, diretorio_banco, k=2
    )

    assert avaliacao["summary"] == {
        "total_cases": 2,
        "evaluated_cases": 1,
        "infrastructure_failures": 1,
    }
    assert [item["case_id"] for item in avaliacao["results"]] == [
        "empty-success"
    ]
    assert avaliacao["results"][0]["metrics"]["hit_rate_at_k"] == 0.0
    assert avaliacao["infrastructure_failures"] == [
        {
            "case_id": "infra-error",
            "query": "consulta com erro",
            "error_type": "RuntimeError",
            "message": "Chroma indisponível",
        }
    ]
    assert avaliacao["metrics"] == {
        "recall_at_k": 0.0,
        "precision_at_k": 0.0,
        "hit_rate_at_k": 0.0,
        "mean_reciprocal_rank": 0.0,
    }


def test_dataset_vazio_nao_chama_recuperacao_e_nao_calcula_metricas(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset-vazio.json"
    _escrever_dataset(caminho_dataset, [])
    mock_busca = Mock()
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset,
        tmp_path / "banco-ausente",
        k=3,
    )

    assert avaliacao["summary"] == {
        "total_cases": 0,
        "evaluated_cases": 0,
        "infrastructure_failures": 0,
    }
    assert avaliacao["metrics"] is None
    assert avaliacao["results"] == []
    assert avaliacao["infrastructure_failures"] == []
    mock_busca.assert_not_called()


def test_dataset_json_malformado_e_rejeitado(tmp_path):
    caminho_dataset = tmp_path / "dataset-invalido.json"
    caminho_dataset.write_text('{"dataset_id":', encoding="utf-8")

    with pytest.raises(ValueError, match="JSON malformado"):
        rag_evaluation_runner.carregar_dataset(caminho_dataset)


def test_dataset_rejeita_case_ids_duplicados(tmp_path):
    caminho_dataset = tmp_path / "dataset.json"
    caso = _caso("duplicado", "consulta", [])
    _escrever_dataset(caminho_dataset, [caso, dict(caso)])

    with pytest.raises(ValueError, match="case_id.*duplicado"):
        rag_evaluation_runner.carregar_dataset(caminho_dataset)


@pytest.mark.parametrize("query", ["", "  ", "\t\n"])
def test_consulta_vazia_ou_com_apenas_espacos_e_rejeitada(
    query, monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("blank-query", query, [])],
    )
    mock_busca = Mock()
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    with pytest.raises(ValueError, match="query.*válida"):
        rag_evaluation_runner.executar_avaliacao(
            caminho_dataset,
            tmp_path / "banco-ausente",
            k=1,
        )

    mock_busca.assert_not_called()


def test_banco_ausente_e_registrado_como_falha_de_infraestrutura(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("missing-db", "consulta", ["doc-a"])],
    )
    mock_busca = Mock()
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset,
        tmp_path / "banco-ausente",
        k=1,
    )

    assert avaliacao["summary"]["infrastructure_failures"] == 1
    assert avaliacao["infrastructure_failures"][0]["error_type"] == (
        "FileNotFoundError"
    )
    assert avaliacao["results"] == []
    assert avaliacao["metrics"] is None
    mock_busca.assert_not_called()


def test_rejeita_resultado_de_busca_sem_document_id(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("malformed", "consulta", ["doc-a"])],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    monkeypatch.setattr(
        rag_evaluation_runner,
        "buscar_evidencias_exercicios",
        Mock(return_value={"resultados": [{"chunk_id": "chunk-a"}]}),
    )

    with pytest.raises(ValueError, match="document_id"):
        rag_evaluation_runner.executar_avaliacao(
            caminho_dataset, diretorio_banco, k=1
        )


def test_resultados_null_nao_sao_tratados_como_lista_vazia(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("null-results", "consulta", [])],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    monkeypatch.setattr(
        rag_evaluation_runner,
        "buscar_evidencias_exercicios",
        Mock(return_value={"resultados": None}),
    )

    with pytest.raises(ValueError, match="lista 'resultados'"):
        rag_evaluation_runner.executar_avaliacao(
            caminho_dataset, diretorio_banco, k=1
        )


def test_recuperacao_com_ids_repetidos_preserva_resultados_e_ordem(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("duplicate-results", "consulta", ["doc-a"])],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    monkeypatch.setattr(
        rag_evaluation_runner,
        "buscar_evidencias_exercicios",
        Mock(
            return_value={
                "resultados": [
                    _resultado("doc-a", "chunk-a-1"),
                    _resultado("doc-a", "chunk-a-2"),
                ]
            }
        ),
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset, diretorio_banco, k=2
    )

    assert [
        (resultado["document_id"], resultado["chunk_id"], resultado["rank"])
        for resultado in avaliacao["results"][0]["retrieved_results"]
    ] == [
        ("doc-a", "chunk-a-1", 1),
        ("doc-a", "chunk-a-2", 2),
    ]
    assert avaliacao["results"][0]["metrics"] == {
        "recall_at_k": 1.0,
        "precision_at_k": 0.5,
        "hit_rate_at_k": 1.0,
        "reciprocal_rank": 1.0,
    }


def test_metricas_parciais_excluem_casos_com_falha_de_infraestrutura(
    monkeypatch, tmp_path
):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [
            _caso("successful", "consulta com recuperação", ["doc-a"]),
            _caso("failed", "consulta com falha", ["doc-b"]),
        ],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    mock_busca = Mock(
        side_effect=[
            {"resultados": [_resultado("doc-a", "chunk-a")]},
            RuntimeError("armazenamento vetorial indisponível"),
        ]
    )
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    avaliacao = rag_evaluation_runner.executar_avaliacao(
        caminho_dataset, diretorio_banco, k=1
    )

    assert avaliacao["summary"] == {
        "total_cases": 2,
        "evaluated_cases": 1,
        "infrastructure_failures": 1,
    }
    assert [resultado["case_id"] for resultado in avaliacao["results"]] == [
        "successful"
    ]
    assert avaliacao["results"][0]["metrics"]["hit_rate_at_k"] == 1.0
    assert avaliacao["metrics"]["hit_rate_at_k"] == 1.0
    assert avaliacao["infrastructure_failures"][0]["case_id"] == "failed"


def test_recuperacao_recebe_consulta_diretorio_e_k(monkeypatch, tmp_path):
    caminho_dataset = tmp_path / "dataset.json"
    _escrever_dataset(
        caminho_dataset,
        [_caso("case-a", "consulta A", ["doc-a"])],
    )
    diretorio_banco = tmp_path / "chroma"
    diretorio_banco.mkdir()
    mock_busca = Mock(return_value={"resultados": []})
    monkeypatch.setattr(
        rag_evaluation_runner, "buscar_evidencias_exercicios", mock_busca
    )

    rag_evaluation_runner.executar_avaliacao(
        caminho_dataset, diretorio_banco, k=4
    )

    mock_busca.assert_called_once_with(
        query="consulta A",
        diretorio_banco=str(diretorio_banco),
        top_k=4,
    )
