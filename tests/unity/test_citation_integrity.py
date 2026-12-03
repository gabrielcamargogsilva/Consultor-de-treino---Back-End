from services.citation_integrity import avaliar_integridade_citacoes


def _evidencia(evidence_id="E1", **alteracoes):
    evidencia = {
        "evidence_id": evidence_id,
        "document_id": "doc-forca-001",
        "chunk_id": "doc-forca-001::chunk-0001",
        "titulo": "Exercícios no Treinamento",
        "autor": None,
        "ano": None,
        "doi": None,
        "categoria": "forca",
        "pagina": 1,
        "source": "documentos/forca/guia.pdf",
        "tipo_documento": "guia",
        "tipo_estudo": None,
        "conteudo": "Trecho recuperado sobre treino de força.",
    }
    evidencia.update(alteracoes)
    return evidencia


def _referencia(evidencia, **alteracoes):
    campos = (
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
    referencia = {
        campo: evidencia[campo]
        for campo in campos
    }
    referencia.update(alteracoes)
    return referencia


def test_referencia_valida_corresponde_a_evidencia_de_origem():
    evidencia = _evidencia()

    resultado = avaliar_integridade_citacoes(
        [_referencia(evidencia)],
        [evidencia],
    )

    assert resultado["status"] == "valid"
    assert resultado["references"][0]["status"] == "valid"
    assert resultado["references"][0]["issues"] == []
    assert resultado["summary"]["valid_reference_count"] == 1


def test_identifica_referencia_a_evidencia_inexistente():
    evidencia = _evidencia()
    referencia = _referencia(evidencia, evidence_id="E2")

    resultado = avaliar_integridade_citacoes([referencia], [evidencia])

    assert resultado["status"] == "invalid"
    assert "evidence_not_found" in {
        issue["code"] for issue in resultado["references"][0]["issues"]
    }


def test_identifica_documento_de_origem_inconsistente():
    evidencia = _evidencia()
    referencia = _referencia(
        evidencia,
        document_id="doc-hipertrofia-001",
        chunk_id="doc-hipertrofia-001::chunk-0001",
        source="documentos/hipertrofia/guia.pdf",
    )

    resultado = avaliar_integridade_citacoes([referencia], [evidencia])
    codigos = {
        issue["code"] for issue in resultado["references"][0]["issues"]
    }

    assert resultado["status"] == "invalid"
    assert "source_document_mismatch" in codigos
    assert "source_chunk_mismatch" in codigos
    assert "source_path_mismatch" in codigos


def test_identifica_metadados_incompletos():
    evidencia = _evidencia()
    referencia = _referencia(evidencia)
    del referencia["doi"]

    resultado = avaliar_integridade_citacoes([referencia], [evidencia])

    assert "missing_metadata" in {
        issue["code"] for issue in resultado["references"][0]["issues"]
    }


def test_metadados_null_sao_validos_mas_ausencia_de_campo_na_evidencia_nao():
    evidencia = _evidencia()
    referencia = _referencia(evidencia)

    resultado_null = avaliar_integridade_citacoes(
        [referencia],
        [evidencia],
    )
    assert resultado_null["references"][0]["status"] == "valid"

    evidencia_sem_doi = dict(evidencia)
    del evidencia_sem_doi["doi"]
    resultado_incompleto = avaliar_integridade_citacoes(
        [referencia],
        [evidencia_sem_doi],
    )

    assert resultado_incompleto["status"] == "invalid"
    assert "missing_metadata" in {
        issue["code"] for issue in resultado_incompleto["evidence_issues"]
    }
    assert "invalid_source_evidence" in {
        issue["code"]
        for issue in resultado_incompleto["references"][0]["issues"]
    }


def test_identifica_metadados_discrepantes():
    evidencia = _evidencia()
    referencia = _referencia(evidencia, titulo="Título não correspondente")

    resultado = avaliar_integridade_citacoes([referencia], [evidencia])

    assert "metadata_mismatch" in {
        issue["code"] for issue in resultado["references"][0]["issues"]
    }


def test_identifica_referencias_duplicadas_por_id_e_chunk():
    evidencia = _evidencia()
    referencia = _referencia(evidencia)

    resultado = avaliar_integridade_citacoes(
        [referencia, dict(referencia)],
        [evidencia],
    )

    assert resultado["summary"]["duplicate_reference_count"] == 1
    assert resultado["references"][0]["status"] == "valid"
    assert resultado["references"][1]["status"] == "invalid"
    assert resultado["duplicate_references"] == [
        {
            "reference_index": 1,
            "duplicate_of_reference_index": 0,
            "duplicate_by": ["evidence_id", "source_chunk"],
            "evidence_id": "E1",
        }
    ]


def test_valida_identificadores_e2_e_marca_formato_invalido():
    evidencia_1 = _evidencia("E1")
    evidencia_2 = _evidencia(
        "E2",
        chunk_id="doc-forca-001::chunk-0002",
    )

    resultado = avaliar_integridade_citacoes(
        [_referencia(evidencia_2)],
        [evidencia_1, evidencia_2],
    )

    assert resultado["references"][0]["status"] == "valid"

    referencia_invalida = _referencia(evidencia_1, evidence_id="E02")
    resultado_invalido = avaliar_integridade_citacoes(
        [referencia_invalida],
        [evidencia_1],
    )
    assert "invalid_evidence_id" in {
        issue["code"]
        for issue in resultado_invalido["references"][0]["issues"]
    }


def test_referencia_sem_evidence_id_e_reportada_com_estrutura_invalida():
    evidencia = _evidencia()
    referencia = _referencia(evidencia)
    del referencia["evidence_id"]

    resultado = avaliar_integridade_citacoes([referencia], [evidencia])

    assert resultado["references"][0]["status"] == "invalid"
    assert "invalid_evidence_id" in {
        issue["code"] for issue in resultado["references"][0]["issues"]
    }
