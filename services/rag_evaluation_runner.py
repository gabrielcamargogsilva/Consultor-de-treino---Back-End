import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from services.busca_semantica import buscar_evidencias_exercicios
from services.rag_metrics import (
    hit_rate_at_k,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET_PATH = PROJECT_ROOT / "data" / "evaluation" / "rag_dataset.json"
DEFAULT_DATABASE_DIR = PROJECT_ROOT / "chroma_db_treinai"


def _validar_k(k: int) -> None:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("'k' deve ser um inteiro positivo.")


def _resolver_caminho(valor: str | Path, nome_parametro: str) -> Path:
    if not isinstance(valor, (str, Path)):
        raise TypeError(f"'{nome_parametro}' deve ser um caminho.")
    if isinstance(valor, str) and not valor.strip():
        raise ValueError(f"'{nome_parametro}' não pode ser vazio.")
    return Path(valor)


def _validar_dataset(dataset: Any) -> dict[str, Any]:
    if not isinstance(dataset, dict):
        raise ValueError("A raiz do dataset deve ser um objeto JSON.")

    dataset_id = dataset.get("dataset_id")
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise ValueError("'dataset_id' deve ser uma string não vazia.")

    casos = dataset.get("cases")
    if not isinstance(casos, list):
        raise ValueError("'cases' deve ser uma lista.")

    case_ids: set[str] = set()
    for indice, caso in enumerate(casos):
        if not isinstance(caso, dict):
            raise ValueError(f"O caso no índice {indice} deve ser um objeto.")

        case_id = caso.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(
                f"O caso no índice {indice} deve ter um 'case_id' válido."
            )
        if case_id in case_ids:
            raise ValueError(f"'case_id' duplicado no dataset: '{case_id}'.")
        case_ids.add(case_id)

        query = caso.get("query")
        if not isinstance(query, str) or not query.strip():
            raise ValueError(f"O caso '{case_id}' deve ter uma 'query' válida.")

        query_type = caso.get("query_type")
        if not isinstance(query_type, str) or not query_type.strip():
            raise ValueError(
                f"O caso '{case_id}' deve ter um 'query_type' válido."
            )

        expected_document_ids = caso.get("expected_document_ids")
        if not isinstance(expected_document_ids, list):
            raise ValueError(
                f"'expected_document_ids' deve ser uma lista no caso '{case_id}'."
            )
        if any(
            not isinstance(document_id, str) or not document_id.strip()
            for document_id in expected_document_ids
        ):
            raise ValueError(
                f"O caso '{case_id}' contém um ID de documento inválido."
            )
        if len(expected_document_ids) != len(set(expected_document_ids)):
            raise ValueError(
                f"O caso '{case_id}' contém IDs de documento duplicados."
            )

    return dataset


def carregar_dataset(caminho_dataset: str | Path) -> dict[str, Any]:
    """Carrega e valida os campos do dataset necessários à avaliação."""
    caminho = _resolver_caminho(caminho_dataset, "caminho_dataset")
    try:
        dataset = json.loads(caminho.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Dataset JSON malformado em '{caminho}': {exc.msg}."
        ) from exc

    return _validar_dataset(dataset)


def _normalizar_resultados_busca(
    resposta: Any,
    case_id: str,
) -> list[dict[str, Any]]:
    if not isinstance(resposta, dict):
        raise ValueError(
            f"A busca do caso '{case_id}' deve retornar um objeto."
        )

    resultados = resposta.get("resultados")
    if not isinstance(resultados, list):
        raise ValueError(
            f"A busca do caso '{case_id}' deve retornar uma lista 'resultados'."
        )

    resultados_normalizados: list[dict[str, Any]] = []
    for rank, resultado in enumerate(resultados, start=1):
        if not isinstance(resultado, dict):
            raise ValueError(
                f"O resultado {rank} do caso '{case_id}' deve ser um objeto."
            )

        document_id = resultado.get("document_id")
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError(
                f"O resultado {rank} do caso '{case_id}' não possui "
                "um 'document_id' válido."
            )

        chunk_id = resultado.get("chunk_id")
        if chunk_id is not None and (
            not isinstance(chunk_id, str) or not chunk_id.strip()
        ):
            raise ValueError(
                f"O resultado {rank} do caso '{case_id}' possui "
                "um 'chunk_id' inválido."
            )

        resultados_normalizados.append(
            {
                "rank": rank,
                "document_id": document_id,
                "chunk_id": chunk_id,
            }
        )

    return resultados_normalizados


def _calcular_metricas_caso(
    expected_document_ids: list[str],
    retrieved_document_ids: list[str],
    k: int,
) -> dict[str, float]:
    return {
        "recall_at_k": recall_at_k(
            expected_document_ids, retrieved_document_ids, k
        ),
        "precision_at_k": precision_at_k(
            expected_document_ids, retrieved_document_ids, k
        ),
        "hit_rate_at_k": hit_rate_at_k(
            expected_document_ids, retrieved_document_ids, k
        ),
        "reciprocal_rank": mean_reciprocal_rank(
            [expected_document_ids], [retrieved_document_ids]
        ),
    }


def _calcular_metricas_agregadas(
    resultados: list[dict[str, Any]],
) -> dict[str, float] | None:
    if not resultados:
        return None

    metricas_por_caso = [resultado["metrics"] for resultado in resultados]
    relevant_by_query = [
        resultado["expected_document_ids"] for resultado in resultados
    ]
    retrieved_by_query = [
        [
            item["document_id"]
            for item in resultado["retrieved_results"]
        ]
        for resultado in resultados
    ]

    return {
        "recall_at_k": sum(
            metricas["recall_at_k"] for metricas in metricas_por_caso
        )
        / len(metricas_por_caso),
        "precision_at_k": sum(
            metricas["precision_at_k"] for metricas in metricas_por_caso
        )
        / len(metricas_por_caso),
        "hit_rate_at_k": sum(
            metricas["hit_rate_at_k"] for metricas in metricas_por_caso
        )
        / len(metricas_por_caso),
        "mean_reciprocal_rank": mean_reciprocal_rank(
            relevant_by_query, retrieved_by_query
        ),
    }


def executar_avaliacao(
    caminho_dataset: str | Path = DEFAULT_DATASET_PATH,
    diretorio_banco: str | Path = DEFAULT_DATABASE_DIR,
    k: int = 3,
) -> dict[str, Any]:
    """Executa cada caso usando a busca semântica existente e agrega métricas."""
    _validar_k(k)
    caminho_banco = _resolver_caminho(diretorio_banco, "diretorio_banco")
    dataset = carregar_dataset(caminho_dataset)

    resultados: list[dict[str, Any]] = []
    falhas_infraestrutura: list[dict[str, str]] = []

    for caso in dataset["cases"]:
        case_id = caso["case_id"]
        query = caso["query"]

        try:
            if not caminho_banco.is_dir():
                raise FileNotFoundError(
                    f"Diretório do banco vetorial não encontrado: "
                    f"'{caminho_banco}'."
                )
            resposta = buscar_evidencias_exercicios(
                query=query,
                diretorio_banco=str(caminho_banco),
                top_k=k,
            )
        except Exception as exc:
            falhas_infraestrutura.append(
                {
                    "case_id": case_id,
                    "query": query,
                    "error_type": type(exc).__name__,
                    "message": str(exc),
                }
            )
            continue

        resultados_recuperados = _normalizar_resultados_busca(
            resposta, case_id
        )
        document_ids_recuperados = [
            resultado["document_id"]
            for resultado in resultados_recuperados
        ]
        expected_document_ids = caso["expected_document_ids"]

        resultado_avaliado: dict[str, Any] = {
            "case_id": case_id,
            "query_type": caso.get("query_type"),
            "query": query,
            "expected_document_ids": expected_document_ids,
            "retrieved_results": resultados_recuperados,
            "metrics": _calcular_metricas_caso(
                expected_document_ids,
                document_ids_recuperados,
                k,
            ),
        }
        resultados.append(resultado_avaliado)

    return {
        "dataset_id": dataset["dataset_id"],
        "dataset_version": dataset.get("version"),
        "k": k,
        "summary": {
            "total_cases": len(dataset["cases"]),
            "evaluated_cases": len(resultados),
            "infrastructure_failures": len(falhas_infraestrutura),
        },
        "metrics": _calcular_metricas_agregadas(resultados),
        "results": resultados,
        "infrastructure_failures": falhas_infraestrutura,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Executa a avaliação documental do RAG."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_DATASET_PATH,
        help="Caminho do dataset JSON de ground truth.",
    )
    parser.add_argument(
        "--database",
        type=Path,
        default=DEFAULT_DATABASE_DIR,
        help="Diretório do banco vetorial persistido.",
    )
    parser.add_argument(
        "--k",
        type=int,
        default=3,
        help="Quantidade de resultados solicitada à busca e usada nas métricas.",
    )
    argumentos = parser.parse_args(argv)

    avaliacao = executar_avaliacao(
        caminho_dataset=argumentos.dataset,
        diretorio_banco=argumentos.database,
        k=argumentos.k,
    )
    print(json.dumps(avaliacao, ensure_ascii=False, indent=2))
    return int(bool(avaliacao["infrastructure_failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
