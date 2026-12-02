import re
from collections.abc import Sequence
from typing import Any


_EVIDENCE_ID_PATTERN = re.compile(r"E[1-9][0-9]*\Z")
_INLINE_EVIDENCE_PATTERN = re.compile(r"(?<![A-Za-z0-9_])E[0-9]+\b")
_SENTENCE_BOUNDARY_PATTERN = re.compile(
    r"(?<=[.!?])\s+(?!\[?E[0-9]+\]?(?:\s|$))"
)
_GROUNDING_CLAIM_PATTERNS = (
    re.compile(r"\bcom base (?:nas|nos|em) evid[eê]ncias?\b", re.IGNORECASE),
    re.compile(
        r"\b(?:fundamentad[oa]s?|comprovad[oa]s?)\s+"
        r"(?:em|por)\s+(?:evid[eê]ncias?|estudos?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:as?\s+evid[eê]ncias?|estudos?)\s+"
        r"(?:mostram|indicam|comprovam)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\bsegundo\s+(?:as?\s+evid[eê]ncias?|os documentos|"
        r"a literatura(?: cient[ií]fica)?|os estudos)\b",
        re.IGNORECASE,
    ),
)
_ASSESSMENTS = {"supported", "unsupported", "uncertain"}


def is_valid_evidence_id(evidence_id: Any) -> bool:
    """Retorna se o identificador segue o formato emitido pelo fluxo RAG."""
    return (
        isinstance(evidence_id, str)
        and _EVIDENCE_ID_PATTERN.fullmatch(evidence_id) is not None
    )


def _validar_evidencias(evidencias: Sequence[dict[str, Any]] | None) -> list[str]:
    if evidencias is None:
        return []
    if isinstance(evidencias, (str, bytes)) or not isinstance(
        evidencias, Sequence
    ):
        raise TypeError("'evidencias' deve ser uma sequência de objetos.")

    evidence_ids: list[str] = []
    ids_vistos: set[str] = set()
    for indice, evidencia in enumerate(evidencias):
        if not isinstance(evidencia, dict):
            raise TypeError(f"'evidencias[{indice}]' deve ser um objeto.")

        evidence_id = evidencia.get("evidence_id")
        if not is_valid_evidence_id(evidence_id):
            raise ValueError(
                f"'evidencias[{indice}]' deve ter um 'evidence_id' no formato E1."
            )
        if evidence_id in ids_vistos:
            raise ValueError(f"'evidence_id' duplicado: '{evidence_id}'.")

        conteudo = evidencia.get("conteudo")
        if not isinstance(conteudo, str) or not conteudo.strip():
            raise ValueError(
                f"'evidencias[{indice}]' deve ter 'conteudo' não vazio."
            )

        ids_vistos.add(evidence_id)
        evidence_ids.append(evidence_id)

    return evidence_ids


def _extrair_textos_resposta(
    resposta: dict[str, Any],
) -> list[tuple[str, str]]:
    textos: list[tuple[str, str]] = []
    for campo in ("plano_markdown", "sugestoes_adicionais"):
        valor = resposta.get(campo, "")
        if not isinstance(valor, str):
            raise ValueError(f"'{campo}' deve ser uma string.")
        if valor.strip():
            textos.append((campo, valor))

    avisos = resposta.get("avisos_importantes", [])
    if not isinstance(avisos, list) or not all(
        isinstance(aviso, str) for aviso in avisos
    ):
        raise ValueError("'avisos_importantes' deve ser uma lista de strings.")
    textos.extend(
        (f"avisos_importantes[{indice}]", aviso)
        for indice, aviso in enumerate(avisos)
        if aviso.strip()
    )
    return textos


def _extrair_afirmacoes(
    textos: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    afirmacoes: list[dict[str, Any]] = []
    for campo, texto in textos:
        linhas = texto.splitlines() if campo == "plano_markdown" else [texto]
        for linha in linhas:
            if re.match(r"^\s{0,3}#{1,6}\s+", linha):
                continue
            linha = re.sub(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)", "", linha)
            for trecho in _SENTENCE_BOUNDARY_PATTERN.split(linha):
                texto_afirmacao = trecho.strip()
                if not texto_afirmacao:
                    continue
                evidencia_ids = list(
                    dict.fromkeys(
                        _INLINE_EVIDENCE_PATTERN.findall(texto_afirmacao)
                    )
                )
                afirmacoes.append(
                    {
                        "claim_id": f"C{len(afirmacoes) + 1}",
                        "text": texto_afirmacao,
                        "source_field": campo,
                        "inline_evidence_ids": evidencia_ids,
                    }
                )
    return afirmacoes


def _registrar_referencia(
    evidence_id: Any,
    origem: str,
    evidence_ids_disponiveis: set[str],
    referencias: list[dict[str, Any]],
    referencias_invalidas: list[dict[str, Any]],
) -> bool:
    referencia = {
        "evidence_id": (
            evidence_id if isinstance(evidence_id, str) else repr(evidence_id)
        ),
        "source": origem,
        "valid": isinstance(evidence_id, str)
        and evidence_id in evidence_ids_disponiveis,
    }
    referencias.append(referencia)
    if not referencia["valid"]:
        referencias_invalidas.append(referencia)
    return referencia["valid"]


def _validar_lista_referencias(
    valor: Any,
    origem: str,
    evidence_ids_disponiveis: set[str],
    referencias: list[dict[str, Any]],
    referencias_invalidas: list[dict[str, Any]],
) -> None:
    if not isinstance(valor, list):
        _registrar_referencia(
            None,
            f"{origem} (estrutura inválida)",
            evidence_ids_disponiveis,
            referencias,
            referencias_invalidas,
        )
        return

    for indice, evidence_id in enumerate(valor):
        _registrar_referencia(
            evidence_id,
            f"{origem}[{indice}]",
            evidence_ids_disponiveis,
            referencias,
            referencias_invalidas,
        )


def _extrair_referencias_resposta(
    resposta: dict[str, Any],
    textos: list[tuple[str, str]],
    evidence_ids_disponiveis: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    referencias: list[dict[str, Any]] = []
    referencias_invalidas: list[dict[str, Any]] = []

    if "fontes_consultadas" in resposta:
        fontes = resposta["fontes_consultadas"]
        if not isinstance(fontes, list):
            _registrar_referencia(
                None,
                "fontes_consultadas (estrutura inválida)",
                evidence_ids_disponiveis,
                referencias,
                referencias_invalidas,
            )
        else:
            for indice, fonte in enumerate(fontes):
                evidence_id = (
                    fonte.get("evidence_id")
                    if isinstance(fonte, dict)
                    else None
                )
                _registrar_referencia(
                    evidence_id,
                    f"fontes_consultadas[{indice}]",
                    evidence_ids_disponiveis,
                    referencias,
                    referencias_invalidas,
                )

    if "evidencias_utilizadas" in resposta:
        _validar_lista_referencias(
            resposta["evidencias_utilizadas"],
            "evidencias_utilizadas",
            evidence_ids_disponiveis,
            referencias,
            referencias_invalidas,
        )

    for campo, texto in textos:
        for evidence_id in _INLINE_EVIDENCE_PATTERN.findall(texto):
            _registrar_referencia(
                evidence_id,
                f"{campo} (citação no texto)",
                evidence_ids_disponiveis,
                referencias,
                referencias_invalidas,
            )

    return referencias, referencias_invalidas


def _validar_revisoes_semanticas(
    revisoes_semanticas: Sequence[dict[str, Any]] | None,
    afirmacoes_por_id: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    if revisoes_semanticas is None:
        return {}
    if isinstance(revisoes_semanticas, (str, bytes)) or not isinstance(
        revisoes_semanticas, Sequence
    ):
        raise TypeError(
            "'revisoes_semanticas' deve ser uma sequência de objetos."
        )

    revisoes: dict[str, dict[str, Any]] = {}
    for indice, revisao in enumerate(revisoes_semanticas):
        if not isinstance(revisao, dict):
            raise TypeError(
                f"'revisoes_semanticas[{indice}]' deve ser um objeto."
            )

        claim_id = revisao.get("claim_id")
        if claim_id not in afirmacoes_por_id:
            raise ValueError(
                f"Revisão sem afirmação correspondente: '{claim_id}'."
            )
        if claim_id in revisoes:
            raise ValueError(f"Revisão duplicada para '{claim_id}'.")

        assessment = revisao.get("assessment")
        if assessment not in _ASSESSMENTS:
            raise ValueError(
                f"A avaliação de '{claim_id}' deve ser uma de: "
                f"{', '.join(sorted(_ASSESSMENTS))}."
            )

        evidence_ids = revisao.get("evidence_ids", [])
        if not isinstance(evidence_ids, list):
            raise ValueError(
                f"'evidence_ids' deve ser uma lista em '{claim_id}'."
            )
        revisoes[claim_id] = {
            "assessment": assessment,
            "evidence_ids": evidence_ids,
        }

    return revisoes


def _detectar_alegacoes_de_fundamentacao_sem_evidencias(
    textos: list[tuple[str, str]],
    evidence_ids_disponiveis: set[str],
) -> list[dict[str, str]]:
    if evidence_ids_disponiveis:
        return []

    alegacoes: list[dict[str, str]] = []
    ocorrencias_vistas: set[tuple[str, str]] = set()
    for campo, texto in textos:
        for padrao in _GROUNDING_CLAIM_PATTERNS:
            for correspondencia in padrao.finditer(texto):
                chave = (campo, correspondencia.group(0))
                if chave in ocorrencias_vistas:
                    continue
                ocorrencias_vistas.add(chave)
                alegacoes.append(
                    {
                        "source_field": campo,
                        "text": correspondencia.group(0),
                    }
                )
    return alegacoes


def avaliar_grounding(
    resposta: dict[str, Any],
    evidencias: Sequence[dict[str, Any]] | None,
    revisoes_semanticas: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Audita referências deterministicamente e incorpora revisões humanas."""
    if not isinstance(resposta, dict):
        raise TypeError("'resposta' deve ser um objeto.")

    evidence_ids = _validar_evidencias(evidencias)
    evidence_ids_disponiveis = set(evidence_ids)
    textos = _extrair_textos_resposta(resposta)
    afirmacoes = _extrair_afirmacoes(textos)
    afirmacoes_por_id = {
        afirmacao["claim_id"]: afirmacao for afirmacao in afirmacoes
    }
    revisoes = _validar_revisoes_semanticas(
        revisoes_semanticas, afirmacoes_por_id
    )

    referencias, referencias_invalidas = _extrair_referencias_resposta(
        resposta,
        textos,
        evidence_ids_disponiveis,
    )

    for claim_id, revisao in revisoes.items():
        for indice, evidence_id in enumerate(revisao["evidence_ids"]):
            _registrar_referencia(
                evidence_id,
                f"revisoes_semanticas[{claim_id}].evidence_ids[{indice}]",
                evidence_ids_disponiveis,
                referencias,
                referencias_invalidas,
            )

    referencias_revisao = {
        referencia["source"]: referencia["valid"]
        for referencia in referencias
        if referencia["source"].startswith("revisoes_semanticas[")
    }
    afirmacoes_avaliadas: list[dict[str, Any]] = []
    for afirmacao in afirmacoes:
        claim_id = afirmacao["claim_id"]
        revisao = revisoes.get(claim_id)
        semantic_assessment = (
            revisao["assessment"] if revisao is not None else "not_assessed"
        )
        review_evidence_ids = (
            revisao["evidence_ids"] if revisao is not None else []
        )

        refs_inline_validas = all(
            evidence_id in evidence_ids_disponiveis
            for evidence_id in afirmacao["inline_evidence_ids"]
        )
        refs_revisao_validas = all(
            referencias_revisao.get(
                f"revisoes_semanticas[{claim_id}].evidence_ids[{indice}]",
                False,
            )
            for indice in range(len(review_evidence_ids))
        )

        if semantic_assessment == "unsupported":
            grounding_status = "unsupported"
        elif semantic_assessment == "supported":
            if not refs_revisao_validas:
                grounding_status = "invalid_reference"
            elif not review_evidence_ids:
                grounding_status = "requires_semantic_review"
            else:
                grounding_status = "supported"
        elif not refs_inline_validas:
            grounding_status = "invalid_reference"
        elif semantic_assessment == "uncertain":
            grounding_status = "requires_semantic_review"
        elif afirmacao["inline_evidence_ids"]:
            grounding_status = "requires_semantic_review"
        else:
            grounding_status = "unreferenced"

        afirmacoes_avaliadas.append(
            {
                **afirmacao,
                "semantic_assessment": semantic_assessment,
                "review_evidence_ids": review_evidence_ids,
                "grounding_status": grounding_status,
            }
        )

    alegacoes_sem_evidencias = (
        _detectar_alegacoes_de_fundamentacao_sem_evidencias(
            textos, evidence_ids_disponiveis
        )
    )
    afirmacoes_nao_avaliadas = [
        afirmacao
        for afirmacao in afirmacoes_avaliadas
        if afirmacao["grounding_status"]
        in {"requires_semantic_review", "unreferenced"}
    ]
    afirmacoes_sem_citacao = [
        afirmacao
        for afirmacao in afirmacoes_avaliadas
        if not afirmacao["inline_evidence_ids"]
    ]
    afirmacoes_sem_suporte = [
        afirmacao
        for afirmacao in afirmacoes_avaliadas
        if afirmacao["grounding_status"] == "unsupported"
    ]

    return {
        "deterministic_validation": {
            "available_evidence_ids": evidence_ids,
            "references": referencias,
            "invalid_references": referencias_invalidas,
            "grounding_claims_without_evidence": alegacoes_sem_evidencias,
        },
        "semantic_assessment": {
            "mode": "manual_review",
            "claims": afirmacoes_avaliadas,
            "unsupported_claims": afirmacoes_sem_suporte,
            "claims_requiring_review": afirmacoes_nao_avaliadas,
            "claims_without_inline_citations": afirmacoes_sem_citacao,
        },
        "summary": {
            "evidence_count": len(evidence_ids),
            "claim_count": len(afirmacoes_avaliadas),
            "invalid_reference_count": len(referencias_invalidas),
            "unsupported_claim_count": len(afirmacoes_sem_suporte),
            "claims_requiring_review_count": len(afirmacoes_nao_avaliadas),
            "grounding_claims_without_evidence_count": len(
                alegacoes_sem_evidencias
            ),
        },
    }
