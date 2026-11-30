
import pytest

from app import validar_resposta_treino


def test_aceita_resposta_valida():
    resultado = {
        "plano_markdown": "## Treino de costas",
        "avisos_importantes": ["Respeite seus limites."],
        "sugestoes_adicionais": "Priorize a recuperação.",
    }

    assert validar_resposta_treino(resultado) == resultado


def test_rejeita_campo_obrigatorio_ausente():
    resultado = {
        "plano_markdown": "## Treino de costas",
        "sugestoes_adicionais": "Priorize a recuperação.",
    }

    with pytest.raises(ValueError):
        validar_resposta_treino(resultado)


def test_rejeita_tipo_incorreto():
    resultado = {
        "plano_markdown": "## Treino de costas",
        "avisos_importantes": "Isto deveria ser uma lista",
        "sugestoes_adicionais": "Priorize a recuperação.",
    }

    with pytest.raises(ValueError):
        validar_resposta_treino(resultado)


def test_aceita_fontes_consultadas_com_metadados_opcionais():
    resultado = {
        "plano_markdown": "## Treino de costas",
        "avisos_importantes": [],
        "sugestoes_adicionais": "Priorize a recuperação.",
        "fontes_consultadas": [
            {
                "evidence_id": "E1",
                "document_id": "doc-forca-001",
                "chunk_id": "doc-forca-001::chunk-0000",
                "titulo": "Guia de força",
                "autor": None,
                "ano": None,
                "doi": None,
                "categoria": "forca",
                "pagina": None,
                "source": "documentos/forca/guia.pdf",
            }
        ],
    }

    assert validar_resposta_treino(resultado) == resultado


def test_rejeita_fontes_consultadas_sem_metadados_estruturais():
    resultado = {
        "plano_markdown": "## Treino de costas",
        "avisos_importantes": [],
        "sugestoes_adicionais": "Priorize a recuperação.",
        "fontes_consultadas": [{"evidence_id": "E1"}],
    }

    with pytest.raises(ValueError, match="metadados esperados"):
        validar_resposta_treino(resultado)
