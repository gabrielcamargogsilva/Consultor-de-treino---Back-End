import pytest

from services.rag_metrics import (
    hit_rate_at_k,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)


def test_metricas_at_k_calculam_resultados_positivos():
    relevantes = ["doc-a", "doc-b"]
    recuperados = ["doc-x", "doc-a", "doc-b"]

    assert recall_at_k(relevantes, recuperados, 2) == 0.5
    assert precision_at_k(relevantes, recuperados, 2) == 0.5
    assert hit_rate_at_k(relevantes, recuperados, 2) == 1.0


def test_metricas_at_k_suportam_consultas_sem_documentos_relevantes():
    recuperados = ["doc-a", "doc-b"]

    assert recall_at_k([], recuperados, 2) == 0.0
    assert precision_at_k([], recuperados, 2) == 0.0
    assert hit_rate_at_k([], recuperados, 2) == 0.0


def test_metricas_at_k_suportam_rankings_vazios():
    assert recall_at_k(["doc-a"], [], 3) == 0.0
    assert precision_at_k(["doc-a"], [], 3) == 0.0
    assert hit_rate_at_k(["doc-a"], [], 3) == 0.0
    assert recall_at_k([], [], 3) == 0.0
    assert precision_at_k([], [], 3) == 0.0
    assert hit_rate_at_k([], [], 3) == 0.0


def test_precision_at_k_considera_posicoes_nao_retornadas_na_conta():
    assert precision_at_k(["doc-a"], ["doc-a"], 3) == pytest.approx(1 / 3)


def test_metricas_nao_duplicam_documentos_repetidos_no_ranking():
    assert recall_at_k(["doc-a", "doc-a", "doc-b"], ["doc-a", "doc-a"], 2) == 0.5
    assert precision_at_k(["doc-a"], ["doc-a", "doc-a", "doc-b"], 3) == pytest.approx(
        1 / 3
    )


def test_mrr_calcula_media_incluindo_consultas_sem_hit():
    relevantes = [["doc-a"], ["doc-b"], ["doc-c"], []]
    recuperados = [
        ["doc-a", "doc-x"],
        ["doc-x", "doc-b"],
        ["doc-x", "doc-y"],
        ["doc-z"],
    ]

    assert mean_reciprocal_rank(relevantes, recuperados) == pytest.approx(3 / 8)


def test_mrr_suporta_rankings_vazios():
    assert mean_reciprocal_rank(
        [["doc-a"], []],
        [[], []],
    ) == 0.0


def test_mrr_rejeita_lote_sem_consultas():
    with pytest.raises(ValueError, match="ao menos uma consulta"):
        mean_reciprocal_rank([], [])


@pytest.mark.parametrize("k", [0, -1, True, 1.5, "2", None])
def test_metricas_at_k_rejeitam_k_invalido(k):
    with pytest.raises(ValueError, match="inteiro positivo"):
        recall_at_k(["doc-a"], ["doc-a"], k)


def test_metricas_rejeitam_entradas_e_ids_invalidos():
    with pytest.raises(TypeError, match="sequência de IDs"):
        recall_at_k("doc-a", ["doc-a"], 1)

    with pytest.raises(TypeError, match="deve ser uma string"):
        precision_at_k(["doc-a"], [1], 1)

    with pytest.raises(ValueError, match="não pode ser vazio"):
        hit_rate_at_k(["doc-a"], [" "], 1)

    with pytest.raises(TypeError, match="sequência de sequências"):
        mean_reciprocal_rank("doc-a", [["doc-a"]])

    with pytest.raises(TypeError, match="sequência de IDs"):
        mean_reciprocal_rank(["doc-a"], [["doc-a"]])


def test_mrr_rejeita_quantidades_diferentes_de_consultas():
    with pytest.raises(ValueError, match="mesmo tamanho"):
        mean_reciprocal_rank([["doc-a"]], [])
