import json
from unittest.mock import Mock

import pytest

from services import rag_evaluation_report


def _resultado(
    case_id="positive-case",
    query_type="positive",
    retrieved_results=None,
    metrics=None,
):
    if retrieved_results is None:
        retrieved_results = [
            {
                "rank": 1,
                "document_id": "doc-a",
                "chunk_id": "doc-a::chunk-0001",
            }
        ]
    if metrics is None:
        metrics = {
            "recall_at_k": 1.0,
            "precision_at_k": 0.5,
            "hit_rate_at_k": 1.0,
            "reciprocal_rank": 1.0,
        }
    return {
        "case_id": case_id,
        "query_type": query_type,
        "query": "Consulta de avaliação.",
        "expected_document_ids": ["doc-a"],
        "retrieved_results": retrieved_results,
        "metrics": metrics,
    }


def _avaliacao(
    results=None,
    infrastructure_failures=None,
    metrics=None,
    total_cases=None,
):
    if results is None:
        results = [_resultado()]
    if infrastructure_failures is None:
        infrastructure_failures = []
    if metrics is None and results:
        metrics = {
            "recall_at_k": 1.0,
            "precision_at_k": 0.5,
            "hit_rate_at_k": 1.0,
            "mean_reciprocal_rank": 1.0,
        }
    if total_cases is None:
        total_cases = len(results) + len(infrastructure_failures)
    return {
        "dataset_id": "test-dataset",
        "dataset_version": 1,
        "k": 2,
        "summary": {
            "total_cases": total_cases,
            "evaluated_cases": len(results),
            "infrastructure_failures": len(infrastructure_failures),
        },
        "metrics": metrics,
        "results": results,
        "infrastructure_failures": infrastructure_failures,
    }


def test_relatorio_completo_apresenta_metricas_categorias_e_casos():
    resultados = [
        _resultado(),
        _resultado(
            case_id="negative-case",
            query_type="negative",
            retrieved_results=[],
            metrics={
                "recall_at_k": 0.0,
                "precision_at_k": 0.0,
                "hit_rate_at_k": 0.0,
                "reciprocal_rank": 0.0,
            },
        ),
    ]
    avaliacao = _avaliacao(
        results=resultados,
        metrics={
            "recall_at_k": 0.5,
            "precision_at_k": 0.25,
            "hit_rate_at_k": 0.5,
            "mean_reciprocal_rank": 0.5,
        },
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "Recall@K | 0.5000" in relatorio
    assert "Precision@K | 0.2500" in relatorio
    assert "Hit Rate@K | 0.5000" in relatorio
    assert "MRR | 0.5000" in relatorio
    assert "| positive | 1 | 0 |" in relatorio
    assert "| negative | 1 | 1 |" in relatorio
    assert "positive-case" in relatorio
    assert "negative-case" in relatorio
    assert "Não classificado" in relatorio
    assert "não estão presentes no artefato" in relatorio


def test_dataset_vazio_distingue_metricas_ausentes_de_zero():
    avaliacao = _avaliacao(
        results=[],
        metrics=None,
        total_cases=0,
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "Métricas não calculadas" in relatorio
    assert "não equivale a uma métrica igual a zero" in relatorio
    assert "0.0000" not in relatorio
    assert "Não avaliado" in relatorio


def test_falhas_de_infraestrutura_sao_listadas_e_nao_sao_reprovacoes():
    avaliacao = _avaliacao(
        results=[],
        infrastructure_failures=[
            {
                "case_id": "infra-case",
                "query": "Consulta que falhou.",
                "error_type": "RuntimeError",
                "message": "Chroma indisponível.",
            }
        ],
        metrics=None,
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "Falhas de infraestrutura | 1" in relatorio
    assert "RuntimeError" in relatorio
    assert "Chroma indisponível." in relatorio
    assert "não são consideradas reprovações" in relatorio
    assert "Métricas não calculadas" in relatorio


def test_resultados_parciais_calculam_metricas_sobre_casos_concluidos():
    avaliacao = _avaliacao(
        results=[_resultado()],
        infrastructure_failures=[
            {
                "case_id": "failed-case",
                "query": "Consulta com falha.",
                "error_type": "OSError",
                "message": "Falha temporária.",
            }
        ],
        metrics={
            "recall_at_k": 1.0,
            "precision_at_k": 0.5,
            "hit_rate_at_k": 1.0,
            "mean_reciprocal_rank": 1.0,
        },
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "Consultas executadas com sucesso | 1" in relatorio
    assert "Falhas de infraestrutura | 1" in relatorio
    assert "Hit Rate@K | 1.0000" in relatorio
    assert "failed-case" in relatorio


def test_valores_null_sao_apresentados_como_indisponiveis():
    resultado = _resultado(
        metrics={
            "recall_at_k": None,
            "precision_at_k": 0.0,
            "hit_rate_at_k": None,
            "reciprocal_rank": 0.0,
        }
    )
    avaliacao = _avaliacao(
        results=[resultado],
        metrics={
            "recall_at_k": None,
            "precision_at_k": 0.0,
            "hit_rate_at_k": None,
            "mean_reciprocal_rank": 0.0,
        },
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "N/D (null)" in relatorio
    assert "| Precision@K | 0.0000 |" in relatorio


def test_versao_null_e_exibida_como_indisponivel():
    avaliacao = _avaliacao()
    avaliacao["dataset_version"] = None

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert "Versão do dataset: `N/D (null)`" in relatorio


def test_salva_json_integral_com_resultados_individuais(tmp_path):
    avaliacao = _avaliacao()
    caminho_json = tmp_path / "subdir" / "run.json"
    caminho_markdown = tmp_path / "subdir" / "run.md"

    caminhos = rag_evaluation_report.salvar_relatorio(
        avaliacao,
        caminho_json=caminho_json,
        caminho_markdown=caminho_markdown,
    )

    assert caminhos == (caminho_json, caminho_markdown)
    assert json.loads(caminho_json.read_text(encoding="utf-8")) == avaliacao
    assert json.loads(caminho_json.read_text(encoding="utf-8"))["results"] == (
        avaliacao["results"]
    )
    assert caminho_markdown.read_text(encoding="utf-8").startswith(
        "# Relatório de avaliação do RAG"
    )


def test_execucao_usa_runner_uma_vez_e_salva_os_dois_artefatos(
    monkeypatch, tmp_path
):
    avaliacao = _avaliacao()
    mock_runner = Mock(return_value=avaliacao)
    monkeypatch.setattr(
        rag_evaluation_report,
        "executar_avaliacao",
        mock_runner,
    )
    caminho_json = tmp_path / "run.json"
    caminho_markdown = tmp_path / "run.md"

    resultado, json_salvo, markdown_salvo = (
        rag_evaluation_report.executar_e_gerar_relatorio(
            caminho_dataset=tmp_path / "dataset.json",
            diretorio_banco=tmp_path / "chroma",
            k=5,
            caminho_json=caminho_json,
            caminho_markdown=caminho_markdown,
        )
    )

    assert resultado is avaliacao
    mock_runner.assert_called_once_with(
        caminho_dataset=tmp_path / "dataset.json",
        diretorio_banco=tmp_path / "chroma",
        k=5,
    )
    assert json_salvo == caminho_json
    assert markdown_salvo == caminho_markdown
    assert json.loads(caminho_json.read_text(encoding="utf-8")) == avaliacao
    assert caminho_markdown.exists()


def test_media_por_categoria_fica_indisponivel_com_metricas_parciais():
    resultados = [
        _resultado(),
        _resultado(
            case_id="positive-null",
            metrics={
                "recall_at_k": None,
                "precision_at_k": None,
                "hit_rate_at_k": None,
                "reciprocal_rank": None,
            },
        ),
    ]
    avaliacao = _avaliacao(
        results=resultados,
        metrics=None,
    )

    relatorio = rag_evaluation_report.renderizar_relatorio_markdown(avaliacao)

    assert (
        "| positive | 2 | 0 | N/D (null) | N/D (null) | "
        "N/D (null) | N/D (null) |"
    ) in relatorio


def test_rejeita_caminhos_de_saida_iguais(tmp_path):
    caminho = tmp_path / "resultado.txt"

    with pytest.raises(ValueError, match="devem ser diferentes"):
        rag_evaluation_report.salvar_relatorio(
            _avaliacao(),
            caminho_json=caminho,
            caminho_markdown=caminho,
        )
