import json

import pytest

from services.rag_grounding import avaliar_grounding


def _evidencia(evidence_id="E1", conteudo="O agachamento trabalha os membros inferiores."):
    return {
        "evidence_id": evidence_id,
        "document_id": "doc-forca-001",
        "chunk_id": f"{evidence_id}::chunk-0001",
        "conteudo": conteudo,
    }


def _resposta(plano, fontes=None):
    return {
        "plano_markdown": plano,
        "avisos_importantes": [],
        "sugestoes_adicionais": "",
        "fontes_consultadas": fontes or [],
    }


def test_resposta_com_suporte_requer_revisao_semantica_explicita():
    resposta = _resposta(
        "Faça agachamentos para trabalhar os membros inferiores. [E2]",
        [{"evidence_id": "E2"}],
    )

    resultado = avaliar_grounding(
        resposta,
        [_evidencia("E1"), _evidencia("E2")],
        revisoes_semanticas=[
            {
                "claim_id": "C1",
                "assessment": "supported",
                "evidence_ids": ["E2"],
            }
        ],
    )

    assert resultado["deterministic_validation"]["invalid_references"] == []
    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "supported"
    assert resultado["summary"]["unsupported_claim_count"] == 0
    json.dumps(resultado, ensure_ascii=False)


def test_resposta_sem_suporte_pode_ser_marcada_por_revisao_semantica():
    resposta = _resposta(
        "Este exercício cura lesões articulares.",
        [{"evidence_id": "E1"}],
    )

    resultado = avaliar_grounding(
        resposta,
        [_evidencia()],
        revisoes_semanticas=[
            {
                "claim_id": "C1",
                "assessment": "unsupported",
                "evidence_ids": ["E1"],
            }
        ],
    )

    assert resultado["semantic_assessment"]["unsupported_claims"] == (
        resultado["semantic_assessment"]["claims"]
    )
    assert resultado["summary"]["unsupported_claim_count"] == 1
    assert resultado["deterministic_validation"]["invalid_references"] == []


def test_referencia_inexistente_e_identificada_sem_provar_grounding():
    resposta = _resposta(
        "Faça agachamentos. [E9]",
        [{"evidence_id": "E9"}],
    )

    resultado = avaliar_grounding(resposta, [_evidencia("E1")])

    assert [
        referencia["evidence_id"]
        for referencia in resultado["deterministic_validation"][
            "invalid_references"
        ]
    ] == ["E9", "E9"]
    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "invalid_reference"


@pytest.mark.parametrize("evidencias", [[], None])
def test_alegacao_de_fundamentacao_sem_evidencias_e_sinalizada(evidencias):
    resposta = _resposta(
        "Com base nas evidências, faça três séries de agachamento."
    )

    resultado = avaliar_grounding(resposta, evidencias)

    assert resultado["deterministic_validation"][
        "grounding_claims_without_evidence"
    ] == [
        {
            "source_field": "plano_markdown",
            "text": "Com base nas evidências",
        }
    ]
    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "unreferenced"


def test_resposta_sem_citacoes_fica_sem_associacao_documental():
    resposta = _resposta("Faça três séries de agachamento.")

    resultado = avaliar_grounding(resposta, [_evidencia()])

    assert resultado["deterministic_validation"]["references"] == []
    assert [
        afirmacao["claim_id"]
        for afirmacao in resultado["semantic_assessment"][
            "claims_without_inline_citations"
        ]
    ] == ["C1"]
    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "unreferenced"


def test_citacao_existente_sozinha_nao_evidencia_grounding():
    resposta = _resposta(
        "A recomendação é comprovada pelas evidências [E1].",
        [{"evidence_id": "E1"}],
    )

    resultado = avaliar_grounding(resposta, [_evidencia()])

    assert resultado["deterministic_validation"]["invalid_references"] == []
    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "requires_semantic_review"


def test_revisao_supported_sem_evidencia_inspecionada_nao_e_aceita():
    resposta = _resposta("Faça agachamentos.")

    resultado = avaliar_grounding(
        resposta,
        [_evidencia()],
        revisoes_semanticas=[
            {
                "claim_id": "C1",
                "assessment": "supported",
                "evidence_ids": [],
            }
        ],
    )

    assert resultado["semantic_assessment"]["claims"][0][
        "grounding_status"
    ] == "requires_semantic_review"
