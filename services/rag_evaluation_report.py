import argparse
import json
import math
from pathlib import Path
from typing import Any, Sequence

from services.rag_evaluation_runner import (
    DEFAULT_DATABASE_DIR,
    DEFAULT_DATASET_PATH,
    executar_avaliacao,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_JSON_OUTPUT_PATH = (
    PROJECT_ROOT / "reports" / "rag" / "evaluation.json"
)
DEFAULT_MARKDOWN_OUTPUT_PATH = (
    PROJECT_ROOT / "reports" / "rag" / "evaluation.md"
)

_METRICAS = (
    ("recall_at_k", "Recall@K"),
    ("precision_at_k", "Precision@K"),
    ("hit_rate_at_k", "Hit Rate@K"),
    ("mean_reciprocal_rank", "MRR"),
)
_METRICAS_POR_CASO = {
    "recall_at_k": "recall_at_k",
    "precision_at_k": "precision_at_k",
    "hit_rate_at_k": "hit_rate_at_k",
    "mean_reciprocal_rank": "reciprocal_rank",
}


def _validar_avaliacao(avaliacao: Any) -> dict[str, Any]:
    if not isinstance(avaliacao, dict):
        raise TypeError("'avaliacao' deve ser um objeto.")

    for campo in ("dataset_id", "k", "summary", "results", "infrastructure_failures"):
        if campo not in avaliacao:
            raise ValueError(f"O resultado da avaliação não contém '{campo}'.")

    if not isinstance(avaliacao["summary"], dict):
        raise ValueError("'summary' deve ser um objeto.")
    if not isinstance(avaliacao["results"], list):
        raise ValueError("'results' deve ser uma lista.")
    if not isinstance(avaliacao["infrastructure_failures"], list):
        raise ValueError("'infrastructure_failures' deve ser uma lista.")
    if avaliacao.get("metrics") is not None and not isinstance(
        avaliacao["metrics"], dict
    ):
        raise ValueError("'metrics' deve ser um objeto ou null.")

    for indice, resultado in enumerate(avaliacao["results"]):
        if not isinstance(resultado, dict):
            raise ValueError(f"'results[{indice}]' deve ser um objeto.")
        if not isinstance(resultado.get("retrieved_results"), list):
            raise ValueError(
                f"'results[{indice}].retrieved_results' deve ser uma lista."
            )
        metricas = resultado.get("metrics")
        if metricas is not None and not isinstance(metricas, dict):
            raise ValueError(
                f"'results[{indice}].metrics' deve ser um objeto ou null."
            )

    for indice, falha in enumerate(avaliacao["infrastructure_failures"]):
        if not isinstance(falha, dict):
            raise ValueError(
                f"'infrastructure_failures[{indice}]' deve ser um objeto."
            )

    return avaliacao


def _validar_valor_metrica(valor: Any) -> int | float | None:
    if valor is None:
        return None
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("Valores de métricas devem ser numéricos ou null.")
    if not math.isfinite(valor):
        raise ValueError("Valores de métricas devem ser finitos.")
    return valor


def _formatar_valor(valor: Any) -> str:
    valor_validado = _validar_valor_metrica(valor)
    if valor_validado is None:
        return "N/D (null)"
    return f"{valor_validado:.4f}"


def _escapar_tabela(valor: Any) -> str:
    if valor is None:
        return "N/D (null)"
    texto = str(valor)
    return texto.replace("|", r"\|").replace("\r", " ").replace("\n", " ")


def _metricas_por_categoria(
    resultados: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    grupos: dict[str, list[dict[str, Any]]] = {}
    for resultado in resultados:
        categoria = resultado.get("query_type")
        if not isinstance(categoria, str) or not categoria.strip():
            categoria = "não informada"
        grupos.setdefault(categoria, []).append(resultado)

    metricas_por_categoria: dict[str, dict[str, Any]] = {}
    for categoria, casos in grupos.items():
        medias: dict[str, Any] = {}
        for metrica_agregada, metrica_caso in _METRICAS_POR_CASO.items():
            valores = [
                _validar_valor_metrica(caso.get("metrics", {}).get(metrica_caso))
                if isinstance(caso.get("metrics"), dict)
                else None
                for caso in casos
            ]
            if not valores or any(valor is None for valor in valores):
                medias[metrica_agregada] = None
            else:
                medias[metrica_agregada] = sum(valores) / len(valores)
        metricas_por_categoria[categoria] = {
            "evaluated_cases": len(casos),
            "empty_retrievals": sum(
                not caso["retrieved_results"] for caso in casos
            ),
            "metrics": medias,
        }

    return metricas_por_categoria


def renderizar_relatorio_markdown(avaliacao: dict[str, Any]) -> str:
    """Renderiza o resultado do runner sem recalcular ou inferir métricas."""
    dados = _validar_avaliacao(avaliacao)
    resultados = dados["results"]
    falhas = dados["infrastructure_failures"]
    metricas = dados.get("metrics")
    resumo = dados["summary"]
    k = dados["k"]
    recuperacoes_vazias = sum(
        not resultado["retrieved_results"] for resultado in resultados
    )
    metricas_por_categoria = _metricas_por_categoria(resultados)

    linhas = [
        "# Relatório de avaliação do RAG",
        "",
        "## Identificação da execução",
        "",
        f"- Dataset: `{_escapar_tabela(dados['dataset_id'])}`",
        f"- Versão do dataset: `{_escapar_tabela(dados.get('dataset_version'))}`",
        f"- K: `{_escapar_tabela(k)}`",
        "- Métricas: médias das consultas concluídas; falhas de infraestrutura "
        "são excluídas.",
        "",
        "## Resumo",
        "",
        "| Item | Quantidade |",
        "| --- | ---: |",
        f"| Casos no dataset | {_escapar_tabela(resumo.get('total_cases'))} |",
        f"| Consultas executadas com sucesso | {len(resultados)} |",
        f"| Consultas com recuperação vazia | {recuperacoes_vazias} |",
        f"| Falhas de infraestrutura | {len(falhas)} |",
        "",
        "Uma recuperação vazia é uma consulta executada com sucesso, mas sem "
        "documentos retornados. Ela não é uma falha de infraestrutura.",
        "",
        "## Métricas agregadas",
        "",
    ]

    if metricas is None:
        linhas.extend(
            [
                "Métricas não calculadas: nenhum caso foi avaliado com sucesso. "
                "Isso não equivale a uma métrica igual a zero.",
                "",
            ]
        )
    else:
        linhas.extend(
            [
                "| Métrica | Valor |",
                "| --- | ---: |",
            ]
        )
        for chave, rotulo in _METRICAS:
            valor = metricas.get(chave)
            linhas.append(f"| {rotulo} | {_formatar_valor(valor)} |")
        linhas.append("")

    linhas.extend(
        [
            "## Resultados por categoria",
            "",
            "As categorias abaixo correspondem ao campo `query_type` do dataset. "
            "Somente casos avaliados são incluídos nas médias.",
            "",
        ]
    )
    if not metricas_por_categoria:
        linhas.extend(
            [
                "Não disponível: nenhum caso foi avaliado.",
                "",
            ]
        )
    else:
        linhas.extend(
            [
                "| Categoria | Casos avaliados | Recuperações vazias | Recall@K | "
                "Precision@K | Hit Rate@K | MRR |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for categoria, dados_categoria in metricas_por_categoria.items():
            valores = dados_categoria["metrics"]
            linhas.append(
                "| "
                + " | ".join(
                    [
                        _escapar_tabela(categoria),
                        str(dados_categoria["evaluated_cases"]),
                        str(dados_categoria["empty_retrievals"]),
                        *(
                            _formatar_valor(valores[chave])
                            for chave, _ in _METRICAS
                        ),
                    ]
                )
                + " |"
            )
        linhas.append("")

    linhas.extend(
        [
            "## Resultados individuais",
            "",
            "| case_id | Categoria | Consulta | Esperados | Recuperados (ordem) | "
            "Recall@K | Precision@K | Hit Rate@K | MRR | Classificação |",
            "| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
        ]
    )
    for resultado in resultados:
        metricas_caso = resultado.get("metrics")
        recuperados = [
            f"{item.get('rank')}: {item.get('document_id')} "
            f"({item.get('chunk_id')})"
            for item in resultado["retrieved_results"]
        ]
        valores_caso = [
            (
                metricas_caso.get(chave)
                if isinstance(metricas_caso, dict)
                else None
            )
            for chave in _METRICAS_POR_CASO.values()
        ]
        linhas.append(
            "| "
            + " | ".join(
                [
                    _escapar_tabela(resultado.get("case_id", "N/D")),
                    _escapar_tabela(resultado.get("query_type", "N/D")),
                    _escapar_tabela(resultado.get("query", "N/D")),
                    _escapar_tabela(
                        ", ".join(resultado.get("expected_document_ids", []))
                    ),
                    _escapar_tabela(", ".join(recuperados) or "Nenhum"),
                    *(_formatar_valor(valor) for valor in valores_caso),
                    "Não classificado",
                ]
            )
            + " |"
        )
    if not resultados:
        linhas.append(
            "| — | — | — | — | — | N/D | N/D | N/D | N/D | Não avaliado |"
        )
    linhas.append("")

    linhas.extend(
        [
            "## Aprovação e reprovação",
            "",
            "Não há limiares objetivos de aprovação/reprovação definidos para "
            "estas métricas nos critérios atuais do dataset ou do runner. "
            "Portanto, casos avaliados permanecem **não classificados**; "
            "falhas de infraestrutura não são consideradas reprovações.",
            "",
            f"- Casos avaliados sem classificação: {len(resultados)}.",
            f"- Casos com falha de infraestrutura (não avaliados): {len(falhas)}.",
            "",
            "## Falhas e limitações",
            "",
        ]
    )
    if falhas:
        linhas.extend(
            [
                "Falhas de infraestrutura registradas:",
                "",
                "| case_id | Tipo | Mensagem | Consulta |",
                "| --- | --- | --- | --- |",
            ]
        )
        for falha in falhas:
            linhas.append(
                "| "
                + " | ".join(
                    _escapar_tabela(falha.get(campo, "N/D"))
                    for campo in ("case_id", "error_type", "message", "query")
                )
                + " |"
            )
        linhas.append("")
    else:
        linhas.extend(["Nenhuma falha de infraestrutura foi registrada.", ""])

    linhas.extend(
        [
            "- O ground truth rotula documentos; não rotula chunks.",
            "- As categorias são os tipos de consulta declarados no dataset.",
            "- Não há critério de aprovação/reprovação; métricas não são "
            "convertidas em julgamentos.",
            "- Resultados de grounding e integridade de citações não estão "
            "presentes no artefato do Evaluation Runner e não foram inferidos "
            "nem executados por este relatório.",
            "",
        ]
    )
    return "\n".join(linhas)


def salvar_relatorio(
    avaliacao: dict[str, Any],
    caminho_json: str | Path = DEFAULT_JSON_OUTPUT_PATH,
    caminho_markdown: str | Path = DEFAULT_MARKDOWN_OUTPUT_PATH,
) -> tuple[Path, Path]:
    dados = _validar_avaliacao(avaliacao)
    caminho_json = Path(caminho_json)
    caminho_markdown = Path(caminho_markdown)
    if caminho_json.resolve() == caminho_markdown.resolve():
        raise ValueError("Os caminhos JSON e Markdown devem ser diferentes.")

    caminho_json.parent.mkdir(parents=True, exist_ok=True)
    caminho_markdown.parent.mkdir(parents=True, exist_ok=True)
    caminho_json.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    caminho_markdown.write_text(
        renderizar_relatorio_markdown(dados),
        encoding="utf-8",
    )
    return caminho_json, caminho_markdown


def executar_e_gerar_relatorio(
    caminho_dataset: str | Path = DEFAULT_DATASET_PATH,
    diretorio_banco: str | Path = DEFAULT_DATABASE_DIR,
    k: int = 3,
    caminho_json: str | Path = DEFAULT_JSON_OUTPUT_PATH,
    caminho_markdown: str | Path = DEFAULT_MARKDOWN_OUTPUT_PATH,
) -> tuple[dict[str, Any], Path, Path]:
    avaliacao = executar_avaliacao(
        caminho_dataset=caminho_dataset,
        diretorio_banco=diretorio_banco,
        k=k,
    )
    caminho_json, caminho_markdown = salvar_relatorio(
        avaliacao,
        caminho_json=caminho_json,
        caminho_markdown=caminho_markdown,
    )
    return avaliacao, caminho_json, caminho_markdown


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Executa a avaliação RAG e grava JSON e relatório Markdown."
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE_DIR)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument(
        "--json-output",
        type=Path,
        default=DEFAULT_JSON_OUTPUT_PATH,
    )
    parser.add_argument(
        "--markdown-output",
        type=Path,
        default=DEFAULT_MARKDOWN_OUTPUT_PATH,
    )
    argumentos = parser.parse_args(argv)

    avaliacao, caminho_json, caminho_markdown = executar_e_gerar_relatorio(
        caminho_dataset=argumentos.dataset,
        diretorio_banco=argumentos.database,
        k=argumentos.k,
        caminho_json=argumentos.json_output,
        caminho_markdown=argumentos.markdown_output,
    )
    print(f"JSON: {caminho_json}")
    print(f"Markdown: {caminho_markdown}")
    return int(bool(avaliacao["infrastructure_failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
