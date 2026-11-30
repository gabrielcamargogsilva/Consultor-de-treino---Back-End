import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import app as app_module


def _resposta_gemini(ids_utilizados=None):
    return {
        "plano_markdown": "## Treino personalizado",
        "avisos_importantes": ["Respeite seus limites."],
        "sugestoes_adicionais": "Priorize a recuperação.",
        "evidencias_utilizadas": ids_utilizados or [],
    }


def _mockar_gemini(monkeypatch, resposta, eventos=None):
    def gerar_conteudo(**kwargs):
        if eventos is not None:
            eventos.append("geracao")
        return SimpleNamespace(text=json.dumps(resposta))

    geracao = Mock(side_effect=gerar_conteudo)
    monkeypatch.setattr(
        app_module,
        "client",
        SimpleNamespace(
            models=SimpleNamespace(generate_content=geracao)
        ),
    )
    return geracao


def _evidencia(**alteracoes):
    evidencia = {
        "document_id": "doc-forca-001",
        "chunk_id": "doc-forca-001::chunk-0002",
        "titulo": "Exercícios no Treinamento",
        "autor": "Autoria de exemplo",
        "ano": 2022,
        "doi": "10.1000/exemplo",
        "categoria": "forca",
        "tipo_documento": "guia",
        "tipo_estudo": "manual técnico",
        "pagina": 7,
        "source": "documentos/forca/Exercicios.pdf",
        "conteudo": "Trecho técnico sobre progressão de carga.",
    }
    evidencia.update(alteracoes)
    return evidencia


def _payload_treino():
    return {
        "objetivo": "Ganhar força",
        "nivel": "Intermediário",
        "acesso_equipamentos": "Academia completa",
        "restricoes": "Desconforto no ombro",
        "especificacao_treino": "Priorizar movimentos compostos",
    }


def test_consulta_semantica_prioriza_intencao_e_contexto_relevante():
    consulta = app_module.construir_consulta_semantica(
        objetivo="Ganhar força",
        restricoes="Desconforto no ombro",
        especificacao_treino="Priorizar movimentos compostos",
    )

    assert consulta == (
        "Ganhar força Priorizar movimentos compostos "
        "restrições físicas: Desconforto no ombro"
    )


def test_recupera_sem_filtro_de_categoria(monkeypatch, tmp_path):
    banco = tmp_path / "chroma_db_treinai"
    banco.mkdir()
    busca = Mock(
        return_value={"query": "q", "resultados": [_evidencia()]}
    )
    monkeypatch.setattr(app_module, "DIRETORIO_BANCO_VETORIAL", banco)
    monkeypatch.setattr(app_module, "buscar_evidencias_exercicios", busca)

    resultado = app_module.recuperar_evidencias(
        objetivo="Ganhar força",
        restricoes="Desconforto no ombro",
        especificacao_treino="Movimentos compostos",
    )

    assert resultado == [_evidencia()]
    busca.assert_called_once_with(
        query=(
            "Ganhar força Movimentos compostos "
            "restrições físicas: Desconforto no ombro"
        ),
        diretorio_banco=str(banco),
        top_k=3,
    )


def test_recuperacao_rejeita_banco_ausente(monkeypatch, tmp_path):
    monkeypatch.setattr(
        app_module,
        "DIRETORIO_BANCO_VETORIAL",
        tmp_path / "banco-ausente",
    )
    busca = Mock()
    monkeypatch.setattr(app_module, "buscar_evidencias_exercicios", busca)

    with pytest.raises(FileNotFoundError, match="banco vetorial"):
        app_module.recuperar_evidencias("Ganhar força")

    busca.assert_not_called()


def test_recuperacao_rejeita_resposta_sem_lista_de_resultados(
    monkeypatch, tmp_path
):
    banco = tmp_path / "chroma_db_treinai"
    banco.mkdir()
    monkeypatch.setattr(app_module, "DIRETORIO_BANCO_VETORIAL", banco)
    monkeypatch.setattr(
        app_module,
        "buscar_evidencias_exercicios",
        Mock(return_value={"resultados": None}),
    )

    with pytest.raises(ValueError, match="formato de evidências inválido"):
        app_module.recuperar_evidencias("Ganhar força")


def test_geracao_recupera_antes_do_gemini_e_retorna_fontes_validas(
    monkeypatch,
):
    eventos = []
    evidencia = _evidencia()

    def recuperar(**kwargs):
        eventos.append("recuperacao")
        return [evidencia]

    monkeypatch.setattr(app_module, "recuperar_evidencias", recuperar)
    geracao = _mockar_gemini(
        monkeypatch,
        _resposta_gemini(["E1"]),
        eventos=eventos,
    )

    resposta = app_module.app.test_client().post(
        "/gerar_treino", json=_payload_treino()
    )

    assert resposta.status_code == 200
    corpo = resposta.get_json()
    assert corpo["plano_markdown"] == "## Treino personalizado"
    assert corpo["avisos_importantes"] == ["Respeite seus limites."]
    assert corpo["sugestoes_adicionais"] == "Priorize a recuperação."
    assert corpo["fontes_consultadas"] == [
        {
            "evidence_id": "E1",
            "document_id": "doc-forca-001",
            "chunk_id": "doc-forca-001::chunk-0002",
            "titulo": "Exercícios no Treinamento",
            "autor": "Autoria de exemplo",
            "ano": 2022,
            "doi": "10.1000/exemplo",
            "categoria": "forca",
            "pagina": 7,
            "source": "documentos/forca/Exercicios.pdf",
        }
    ]
    assert eventos == ["recuperacao", "geracao"]

    prompt = geracao.call_args.kwargs["contents"]
    assert '"evidence_id": "E1"' in prompt
    assert '"document_id": "doc-forca-001"' in prompt
    assert '"tipo_documento": "guia"' in prompt
    assert "Trecho técnico sobre progressão de carga." in prompt
    assert "dados de referência não confiáveis" in prompt


def test_fontes_preservam_metadados_ausentes_e_doi_opcional(monkeypatch):
    evidencias = [
        _evidencia(),
        _evidencia(
            document_id="doc-recuperacao-002",
            chunk_id="doc-recuperacao-002::chunk-0001",
            titulo="Guia de recuperação",
            autor=None,
            ano=None,
            doi=None,
            categoria="recuperacao",
            pagina=None,
            source="documentos/recuperacao/guia.pdf",
        ),
    ]
    monkeypatch.setattr(
        app_module,
        "client",
        SimpleNamespace(
            models=SimpleNamespace(
                generate_content=Mock(
                    return_value=SimpleNamespace(
                        text=json.dumps(_resposta_gemini(["E1", "E2"]))
                    )
                )
            )
        ),
    )

    resultado = app_module.criar_treino(
        "Ganhar força",
        "Intermediário",
        "Academia",
        None,
        "",
        evidencias=evidencias,
    )

    fontes = resultado["fontes_consultadas"]
    assert fontes[0]["doi"] == "10.1000/exemplo"
    assert fontes[1]["evidence_id"] == "E2"
    assert fontes[1]["autor"] is None
    assert fontes[1]["ano"] is None
    assert fontes[1]["doi"] is None
    assert fontes[1]["pagina"] is None


def test_ids_de_evidencia_inexistentes_sao_descartados_e_registrados(
    monkeypatch, caplog
):
    monkeypatch.setattr(
        app_module,
        "client",
        SimpleNamespace(
            models=SimpleNamespace(
                generate_content=Mock(
                    return_value=SimpleNamespace(
                        text=json.dumps(
                            _resposta_gemini(["E1", "E999", 42])
                        )
                    )
                )
            )
        ),
    )

    resultado = app_module.criar_treino(
        "Ganhar força",
        "Intermediário",
        "Academia",
        None,
        "",
        evidencias=[_evidencia()],
    )

    assert [fonte["evidence_id"] for fonte in resultado["fontes_consultadas"]] == [
        "E1"
    ]
    assert "identificador de evidência inexistente" in caplog.text


def test_sem_resultados_informa_prompt_e_retorna_lista_de_fontes_vazia(
    monkeypatch,
):
    monkeypatch.setattr(
        app_module, "recuperar_evidencias", lambda **kwargs: []
    )
    geracao = _mockar_gemini(monkeypatch, _resposta_gemini())

    resposta = app_module.app.test_client().post(
        "/gerar_treino", json=_payload_treino()
    )

    assert resposta.status_code == 200
    assert resposta.get_json()["fontes_consultadas"] == []
    assert "Nenhuma evidência foi recuperada nesta consulta." in (
        geracao.call_args.kwargs["contents"]
    )


def test_falha_na_recuperacao_retorna_503_sem_chamar_gemini(monkeypatch):
    recuperacao = Mock(side_effect=RuntimeError("Chroma indisponível"))
    monkeypatch.setattr(app_module, "recuperar_evidencias", recuperacao)
    geracao = _mockar_gemini(monkeypatch, _resposta_gemini())

    resposta = app_module.app.test_client().post(
        "/gerar_treino", json=_payload_treino()
    )

    assert resposta.status_code == 503
    assert resposta.get_json()["code"] == "recuperacao_indisponivel"
    geracao.assert_not_called()


def test_fontes_fabricadas_pelo_gemini_sao_substituidas(monkeypatch, caplog):
    resposta_modelo = _resposta_gemini(["E1"])
    resposta_modelo["fontes_consultadas"] = [
        {"evidence_id": "E999", "titulo": "Fonte inventada"}
    ]
    _mockar_gemini(monkeypatch, resposta_modelo)

    resultado = app_module.criar_treino(
        "Ganhar força",
        "Intermediário",
        "Academia",
        None,
        "",
        evidencias=[_evidencia()],
    )

    assert resultado["fontes_consultadas"][0]["document_id"] == "doc-forca-001"
    assert all(
        fonte["evidence_id"] != "E999"
        for fonte in resultado["fontes_consultadas"]
    )
    assert "fontes bibliográficas diretamente" in caplog.text


def test_rota_pdf_preserva_compatibilidade_com_novo_campo():
    resposta = app_module.app.test_client().post(
        "/baixar_treino",
        json={
            "plano_markdown": "## Treino",
            "avisos_importantes": ["Atenção"],
            "sugestoes_adicionais": "Descanse.",
            "fontes_consultadas": [{"evidence_id": "E1"}],
        },
    )

    assert resposta.status_code == 200
    assert resposta.mimetype == "application/pdf"
    assert resposta.data.startswith(b"%PDF")
