from collections.abc import Sequence


def _validar_ids_documentos(
    document_ids: Sequence[str],
    nome_parametro: str,
) -> list[str]:
    """Valida e deduplica IDs, preservando a ordem da primeira ocorrência."""
    if isinstance(document_ids, (str, bytes)) or not isinstance(
        document_ids, Sequence
    ):
        raise TypeError(f"'{nome_parametro}' deve ser uma sequência de IDs.")

    ids_validos: list[str] = []
    ids_vistos: set[str] = set()
    for indice, document_id in enumerate(document_ids):
        if not isinstance(document_id, str):
            raise TypeError(
                f"'{nome_parametro}[{indice}]' deve ser uma string."
            )
        if not document_id.strip():
            raise ValueError(
                f"'{nome_parametro}[{indice}]' não pode ser vazio."
            )
        if document_id not in ids_vistos:
            ids_validos.append(document_id)
            ids_vistos.add(document_id)

    return ids_validos


def _validar_k(k: int) -> None:
    if isinstance(k, bool) or not isinstance(k, int) or k <= 0:
        raise ValueError("'k' deve ser um inteiro positivo.")


def recall_at_k(
    relevant_document_ids: Sequence[str],
    retrieved_document_ids: Sequence[str],
    k: int,
) -> float:
    """Calcula a proporção dos documentos relevantes recuperada no top K."""
    _validar_k(k)
    relevantes = set(
        _validar_ids_documentos(relevant_document_ids, "relevant_document_ids")
    )
    recuperados = _validar_ids_documentos(
        retrieved_document_ids, "retrieved_document_ids"
    )
    if not relevantes:
        return 0.0

    return len(relevantes.intersection(recuperados[:k])) / len(relevantes)


def precision_at_k(
    relevant_document_ids: Sequence[str],
    retrieved_document_ids: Sequence[str],
    k: int,
) -> float:
    """Calcula a proporção de posições relevantes entre as K primeiras."""
    _validar_k(k)
    relevantes = set(
        _validar_ids_documentos(relevant_document_ids, "relevant_document_ids")
    )
    recuperados = _validar_ids_documentos(
        retrieved_document_ids, "retrieved_document_ids"
    )

    return len(relevantes.intersection(recuperados[:k])) / k


def hit_rate_at_k(
    relevant_document_ids: Sequence[str],
    retrieved_document_ids: Sequence[str],
    k: int,
) -> float:
    """Retorna 1.0 se algum documento relevante estiver no top K; caso contrário, 0.0."""
    _validar_k(k)
    relevantes = set(
        _validar_ids_documentos(relevant_document_ids, "relevant_document_ids")
    )
    recuperados = _validar_ids_documentos(
        retrieved_document_ids, "retrieved_document_ids"
    )

    return float(bool(relevantes.intersection(recuperados[:k])))


def _validar_listas_por_consulta(
    document_ids_por_consulta: Sequence[Sequence[str]],
    nome_parametro: str,
) -> list[list[str]]:
    if isinstance(document_ids_por_consulta, (str, bytes)) or not isinstance(
        document_ids_por_consulta, Sequence
    ):
        raise TypeError(
            f"'{nome_parametro}' deve ser uma sequência de sequências de IDs."
        )

    return [
        _validar_ids_documentos(document_ids, f"{nome_parametro}[{indice}]")
        for indice, document_ids in enumerate(document_ids_por_consulta)
    ]


def mean_reciprocal_rank(
    relevant_document_ids_by_query: Sequence[Sequence[str]],
    retrieved_document_ids_by_query: Sequence[Sequence[str]],
) -> float:
    """Calcula a média do inverso do rank do primeiro documento relevante."""
    relevantes_por_consulta = _validar_listas_por_consulta(
        relevant_document_ids_by_query, "relevant_document_ids_by_query"
    )
    recuperados_por_consulta = _validar_listas_por_consulta(
        retrieved_document_ids_by_query, "retrieved_document_ids_by_query"
    )

    if not relevantes_por_consulta:
        raise ValueError("É necessário fornecer ao menos uma consulta.")
    if len(relevantes_por_consulta) != len(recuperados_por_consulta):
        raise ValueError(
            "As sequências de relevância e resultados devem ter o mesmo tamanho."
        )

    reciprocal_ranks: list[float] = []
    for relevantes, recuperados in zip(
        relevantes_por_consulta, recuperados_por_consulta
    ):
        relevantes_set = set(relevantes)
        reciprocal_rank = 0.0
        for rank, document_id in enumerate(recuperados, start=1):
            if document_id in relevantes_set:
                reciprocal_rank = 1.0 / rank
                break
        reciprocal_ranks.append(reciprocal_rank)

    return sum(reciprocal_ranks) / len(reciprocal_ranks)
