from collections.abc import Sequence
from typing import Any

from services.rag_grounding import is_valid_evidence_id


_REFERENCE_FIELDS = (
    "evidence_id",
    "document_id",
    "chunk_id",
    "titulo",
    "autor",
    "ano",
    "doi",
    "categoria",
    "pagina",
    "source",
)
_REQUIRED_STRING_FIELDS = (
    "document_id",
    "chunk_id",
    "titulo",
    "categoria",
    "source",
)
_OPTIONAL_STRING_FIELDS = ("autor", "doi")
_OPTIONAL_INTEGER_FIELDS = ("ano", "pagina")
_OPTIONAL_DOCUMENT_METADATA_FIELDS = ("tipo_documento", "tipo_estudo")


def _normalizar_sequencia(
    valor: Sequence[Any] | None,
    nome_parametro: str,
) -> list[Any]:
    if valor is None:
        return []
    if isinstance(valor, (str, bytes)) or not isinstance(valor, Sequence):
        raise TypeError(f"'{nome_parametro}' deve ser uma sequência.")
    return list(valor)


def _serializar_identificador(valor: Any) -> Any:
    if valor is None or isinstance(valor, (str, int, float, bool)):
        return valor
    return repr(valor)


def _validar_metadados(
    registro: dict[str, Any],
    indice: int,
    tipo_registro: str,
) -> list[dict[str, Any]]:
    problemas: list[dict[str, Any]] = []

    def adicionar(codigo: str, campo: str, mensagem: str) -> None:
        problemas.append(
            {
                "code": codigo,
                "field": campo,
                "message": mensagem,
            }
        )

    for campo in _REFERENCE_FIELDS:
        if campo not in registro:
            adicionar(
                "missing_metadata",
                campo,
                f"Campo '{campo}' ausente em {tipo_registro}[{indice}].",
            )

    evidence_id = registro.get("evidence_id")
    if not is_valid_evidence_id(evidence_id):
        adicionar(
            "invalid_evidence_id",
            "evidence_id",
            f"Identificador inválido em {tipo_registro}[{indice}].",
        )

    for campo in _REQUIRED_STRING_FIELDS:
        valor = registro.get(campo)
        if not isinstance(valor, str) or not valor.strip():
            adicionar(
                "invalid_metadata",
                campo,
                f"Campo '{campo}' deve ser uma string não vazia.",
            )

    for campo in _OPTIONAL_STRING_FIELDS:
        valor = registro.get(campo)
        if valor is not None and (
            not isinstance(valor, str) or not valor.strip()
        ):
            adicionar(
                "invalid_metadata",
                campo,
                f"Campo '{campo}' deve ser uma string não vazia ou null.",
            )

    for campo in _OPTIONAL_INTEGER_FIELDS:
        valor = registro.get(campo)
        if valor is not None and (
            isinstance(valor, bool) or not isinstance(valor, int) or valor <= 0
        ):
            adicionar(
                "invalid_metadata",
                campo,
                f"Campo '{campo}' deve ser um inteiro positivo ou null.",
            )

    for campo in _OPTIONAL_DOCUMENT_METADATA_FIELDS:
        valor = registro.get(campo)
        if valor is not None and (
            not isinstance(valor, str) or not valor.strip()
        ):
            adicionar(
                "invalid_metadata",
                campo,
                f"Campo '{campo}' deve ser uma string não vazia ou null.",
            )

    document_id = registro.get("document_id")
    chunk_id = registro.get("chunk_id")
    if (
        isinstance(document_id, str)
        and document_id.strip()
        and isinstance(chunk_id, str)
        and chunk_id.strip()
    ):
        prefixo_chunk = f"{document_id}::chunk-"
        sufixo_chunk = chunk_id[len(prefixo_chunk) :]
        if not chunk_id.startswith(prefixo_chunk) or (
            not sufixo_chunk.isdigit() or len(sufixo_chunk) < 4
        ):
            adicionar(
                "chunk_document_mismatch",
                "chunk_id",
                "'chunk_id' não corresponde ao formato do 'document_id'.",
            )

    if tipo_registro == "evidences":
        conteudo = registro.get("conteudo")
        if not isinstance(conteudo, str) or not conteudo.strip():
            adicionar(
                "missing_evidence_content",
                "conteudo",
                "A evidência deve ter conteúdo não vazio.",
            )

    return problemas


def _codigo_inconsistencia_metadado(campo: str) -> str:
    codigos_por_campo = {
        "document_id": "source_document_mismatch",
        "chunk_id": "source_chunk_mismatch",
        "source": "source_path_mismatch",
    }
    return codigos_por_campo.get(campo, "metadata_mismatch")


def avaliar_integridade_citacoes(
    referencias: Sequence[dict[str, Any]] | None,
    evidencias: Sequence[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Compara fontes citadas com as evidências e seus metadados recuperados."""
    lista_referencias = _normalizar_sequencia(referencias, "referencias")
    lista_evidencias = _normalizar_sequencia(evidencias, "evidencias")

    evidencias_por_id: dict[str, list[dict[str, Any]]] = {}
    evidencias_issues: list[dict[str, Any]] = []
    chunks_vistos: dict[tuple[str, str], int] = {}

    for indice, evidencia in enumerate(lista_evidencias):
        if not isinstance(evidencia, dict):
            evidencias_issues.append(
                {
                    "evidence_index": indice,
                    "code": "invalid_evidence_structure",
                    "message": "A evidência deve ser um objeto.",
                }
            )
            continue

        evidence_id = evidencia.get("evidence_id")
        problemas = _validar_metadados(evidencia, indice, "evidences")
        for problema in problemas:
            evidencias_issues.append(
                {
                    "evidence_index": indice,
                    "evidence_id": _serializar_identificador(evidence_id),
                    **problema,
                }
            )

        if isinstance(evidence_id, str) and is_valid_evidence_id(evidence_id):
            evidencias_por_id.setdefault(evidence_id, []).append(
                {
                    "index": indice,
                    "record": evidencia,
                    "issues": problemas,
                }
            )

        document_id = evidencia.get("document_id")
        chunk_id = evidencia.get("chunk_id")
        if (
            isinstance(document_id, str)
            and document_id.strip()
            and isinstance(chunk_id, str)
            and chunk_id.strip()
        ):
            chave_chunk = (document_id, chunk_id)
            if chave_chunk in chunks_vistos:
                evidencias_issues.append(
                    {
                        "evidence_index": indice,
                        "evidence_id": _serializar_identificador(evidence_id),
                        "code": "duplicate_source_chunk",
                        "field": "chunk_id",
                        "duplicate_of_evidence_index": chunks_vistos[chave_chunk],
                        "message": "O mesmo chunk de origem aparece mais de uma vez.",
                    }
                )
            else:
                chunks_vistos[chave_chunk] = indice

    resultados_referencias: list[dict[str, Any]] = []
    referencias_duplicadas: list[dict[str, Any]] = []
    evidence_id_vistos: dict[str, int] = {}
    chunk_citado_visto: dict[tuple[str, str], int] = {}

    for indice, referencia in enumerate(lista_referencias):
        problemas: list[dict[str, Any]] = []
        if not isinstance(referencia, dict):
            referencia = {}
            problemas.append(
                {
                    "code": "invalid_reference_structure",
                    "field": None,
                    "message": "A referência deve ser um objeto.",
                }
            )

        problemas.extend(
            _validar_metadados(referencia, indice, "references")
        )
        evidence_id = referencia.get("evidence_id")

        if isinstance(evidence_id, str):
            if evidence_id in evidence_id_vistos:
                duplicata = {
                    "reference_index": indice,
                    "duplicate_of_reference_index": evidence_id_vistos[
                        evidence_id
                    ],
                    "duplicate_by": ["evidence_id"],
                    "evidence_id": evidence_id,
                }
                referencias_duplicadas.append(duplicata)
                problemas.append(
                    {
                        "code": "duplicate_reference",
                        "field": "evidence_id",
                        "message": "O evidence_id já foi citado anteriormente.",
                    }
                )
            else:
                evidence_id_vistos[evidence_id] = indice

        document_id = referencia.get("document_id")
        chunk_id = referencia.get("chunk_id")
        if (
            isinstance(document_id, str)
            and document_id.strip()
            and isinstance(chunk_id, str)
            and chunk_id.strip()
        ):
            chave_chunk = (document_id, chunk_id)
            if chave_chunk in chunk_citado_visto:
                referencia_duplicada = next(
                    (
                        item
                        for item in referencias_duplicadas
                        if item["reference_index"] == indice
                    ),
                    None,
                )
                if referencia_duplicada is None:
                    referencia_duplicada = {
                        "reference_index": indice,
                        "duplicate_of_reference_index": chunk_citado_visto[
                            chave_chunk
                        ],
                        "duplicate_by": [],
                        "evidence_id": _serializar_identificador(evidence_id),
                    }
                    referencias_duplicadas.append(referencia_duplicada)
                referencia_duplicada["duplicate_by"].append("source_chunk")
                if not any(
                    problema["code"] == "duplicate_reference"
                    for problema in problemas
                ):
                    problemas.append(
                        {
                            "code": "duplicate_reference",
                            "field": "chunk_id",
                            "message": "O mesmo chunk de origem já foi citado.",
                        }
                    )
            else:
                chunk_citado_visto[chave_chunk] = indice

        if is_valid_evidence_id(evidence_id):
            evidencias_correspondentes = evidencias_por_id.get(evidence_id, [])
            if not evidencias_correspondentes:
                problemas.append(
                    {
                        "code": "evidence_not_found",
                        "field": "evidence_id",
                        "message": "O evidence_id citado não existe nas evidências.",
                    }
                )
            elif len(evidencias_correspondentes) > 1:
                problemas.append(
                    {
                        "code": "ambiguous_evidence_id",
                        "field": "evidence_id",
                        "message": "O evidence_id corresponde a mais de uma evidência.",
                    }
                )
            else:
                evidencia_origem = evidencias_correspondentes[0]
                if evidencia_origem["issues"]:
                    problemas.append(
                        {
                            "code": "invalid_source_evidence",
                            "field": "evidence_id",
                            "message": "A evidência de origem possui problemas de integridade.",
                        }
                    )
                registro_origem = evidencia_origem["record"]
                for campo in _REFERENCE_FIELDS:
                    if (
                        campo == "evidence_id"
                        or campo not in referencia
                        or campo not in registro_origem
                    ):
                        continue
                    if referencia[campo] != registro_origem[campo]:
                        problemas.append(
                            {
                                "code": _codigo_inconsistencia_metadado(campo),
                                "field": campo,
                                "message": (
                                    f"O campo '{campo}' não corresponde "
                                    "à evidência de origem."
                                ),
                            }
                        )
                for campo in _OPTIONAL_DOCUMENT_METADATA_FIELDS:
                    if (
                        campo in referencia
                        and campo in registro_origem
                        and referencia[campo] != registro_origem[campo]
                    ):
                        problemas.append(
                            {
                                "code": "metadata_mismatch",
                                "field": campo,
                                "message": (
                                    f"O campo '{campo}' não corresponde "
                                    "à evidência de origem."
                                ),
                            }
                        )

        resultados_referencias.append(
            {
                "reference_index": indice,
                "evidence_id": _serializar_identificador(evidence_id),
                "status": "invalid" if problemas else "valid",
                "issues": problemas,
            }
        )

    validas = sum(
        resultado["status"] == "valid"
        for resultado in resultados_referencias
    )
    invalidas = len(resultados_referencias) - validas
    possui_problemas = bool(evidencias_issues or invalidas)

    if possui_problemas:
        status = "invalid"
    elif not resultados_referencias:
        status = "no_references"
    else:
        status = "valid"

    return {
        "status": status,
        "summary": {
            "evidence_count": len(lista_evidencias),
            "reference_count": len(resultados_referencias),
            "valid_reference_count": validas,
            "invalid_reference_count": invalidas,
            "duplicate_reference_count": len(referencias_duplicadas),
            "evidence_issue_count": len(evidencias_issues),
        },
        "references": resultados_referencias,
        "duplicate_references": referencias_duplicadas,
        "evidence_issues": evidencias_issues,
    }
