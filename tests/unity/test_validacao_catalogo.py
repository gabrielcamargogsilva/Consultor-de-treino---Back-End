import json

import pytest

from services.validacao_catalogo import validar_catalogo


def _criar_pdf_ficticio(diretorio_dados, caminho_relativo: str) -> None:
    destino = diretorio_dados / caminho_relativo
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(b"%PDF-1.4\n%conteudo-ficticio\n")


def _escrever_catalogo(caminho_catalogo, payload: dict) -> None:
    caminho_catalogo.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _documento_base(
    document_id: str = "doc-forca-001",
    categoria: str = "forca",
    arquivo: str = "documentos/forca/guia_forca.pdf",
    titulo: str = "Guia de Força",
    tipo_documento: str = "guia",
    **extras,
) -> dict:
    doc = {
        "document_id": document_id,
        "categoria": categoria,
        "arquivo": arquivo,
        "titulo": titulo,
        "autor": None,
        "ano": None,
        "doi": None,
        "tipo_documento": tipo_documento,
        "tipo_estudo": None,
    }
    doc.update(extras)
    return doc


def test_catalogo_valido_com_campos_nulos_e_preenchidos(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    _criar_pdf_ficticio(tmp_path, "documentos/hipertrofia/artigo.pdf")

    catalogo = {
        "fontes": [
            _documento_base(),
            _documento_base(
                document_id="doc-hipertrofia-001",
                categoria="hipertrofia",
                arquivo="documentos/hipertrofia/artigo.pdf",
                titulo="Artigo sobre Hipertrofia",
                autor="Silva et al.",
                ano=2024,
                doi="10.1000/xyz123",
                tipo_documento="artigo",
                tipo_estudo="ensaio clínico randomizado",
            ),
        ]
    }
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, catalogo)

    resultado = validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)

    assert resultado == catalogo


def test_rejeita_catalogo_sem_chave_fontes(tmp_path):
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"outro": []})

    with pytest.raises(ValueError, match="fontes"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_documento_sem_document_id(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base()
    del doc["document_id"]

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="document_id"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_campo_obrigatorio_vazio(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base(titulo="   ")

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="titulo"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_document_id_duplicado(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/doc1.pdf")
    _criar_pdf_ficticio(tmp_path, "documentos/forca/doc2.pdf")

    catalogo = {
        "fontes": [
            _documento_base(
                document_id="doc-duplicado",
                arquivo="documentos/forca/doc1.pdf",
            ),
            _documento_base(
                document_id="doc-duplicado",
                arquivo="documentos/forca/doc2.pdf",
            ),
        ]
    }
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, catalogo)

    with pytest.raises(ValueError, match="duplicado"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_categoria_invalida(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base(categoria="mobilidade")

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="categoria inválida"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_tipo_documento_invalido(tmp_path):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base(tipo_documento="podcast")

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="tipo_documento inválido"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_arquivo_inexistente(tmp_path):
    doc = _documento_base(arquivo="documentos/forca/nao_existe.pdf")

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(FileNotFoundError, match="não encontrado"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_caminho_escapando_da_raiz_de_dados(tmp_path):
    pasta_dados = tmp_path / "data"
    pasta_dados.mkdir()
    arquivo_externo = tmp_path / "segredo.pdf"
    arquivo_externo.write_bytes(b"%PDF-1.4\n")

    doc = _documento_base(arquivo="../segredo.pdf")
    caminho_catalogo = pasta_dados / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="escapar da raiz de dados"):
        validar_catalogo(caminho_catalogo, diretorio_dados=pasta_dados)


def test_rejeita_caminho_absoluto(tmp_path):
    arquivo_abs = tmp_path / "externo.pdf"
    arquivo_abs.write_bytes(b"%PDF-1.4\n")

    doc = _documento_base(arquivo=str(arquivo_abs))
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="relativo"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


@pytest.mark.parametrize("ano_invalido", [True, False, "2024", 2024.5, 0, -10])
def test_rejeita_ano_invalido(tmp_path, ano_invalido):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base(ano=ano_invalido)

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match="ano"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


@pytest.mark.parametrize(
    ("campo", "valor_invalido"),
    [
        ("autor", 123),
        ("autor", ""),
        ("doi", ["10.1000/abc"]),
        ("tipo_estudo", {"tipo": "revisao"}),
    ],
)
def test_rejeita_campo_opcional_preenchido_incorretamente(
    tmp_path, campo, valor_invalido
):
    _criar_pdf_ficticio(tmp_path, "documentos/forca/guia_forca.pdf")
    doc = _documento_base(**{campo: valor_invalido})

    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": [doc]})

    with pytest.raises(ValueError, match=campo):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_lista_fontes_vazia(tmp_path):
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    _escrever_catalogo(caminho_catalogo, {"fontes": []})

    with pytest.raises(ValueError, match="não pode estar vazia"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)


def test_rejeita_json_malformado(tmp_path):
    caminho_catalogo = tmp_path / "catalogo_fontes.json"
    caminho_catalogo.write_text('{"fontes": [}', encoding="utf-8")

    with pytest.raises(ValueError, match="malformado"):
        validar_catalogo(caminho_catalogo, diretorio_dados=tmp_path)
