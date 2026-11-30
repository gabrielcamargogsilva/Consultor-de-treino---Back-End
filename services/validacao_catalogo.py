import json
from pathlib import Path
from typing import Any

CATEGORIAS_PERMITIDAS = frozenset(
    {
        "condicionamento",
        "forca",
        "hipertrofia",
        "recuperacao",
    }
)

TIPOS_DOCUMENTO_PERMITIDOS = frozenset(
    {
        "guia",
        "artigo",
        "revisao",
        "manual",
        "livro",
        "outro",
    }
)

CAMPOS_OBRIGATORIOS = (
    "document_id",
    "categoria",
    "arquivo",
    "titulo",
    "tipo_documento",
)

CAMPOS_OPCIONAIS_TEXTO = (
    "autor",
    "doi",
    "tipo_estudo",
)


def carregar_catalogo(caminho_catalogo: str | Path) -> dict[str, Any]:
    """Carrega e decodifica o arquivo JSON do catálogo bibliográfico."""
    caminho = Path(caminho_catalogo)
    if not caminho.is_file():
        raise FileNotFoundError(
            f"Arquivo de catálogo não encontrado: '{caminho}'."
        )

    try:
        conteudo = caminho.read_text(encoding="utf-8")
        dados = json.loads(conteudo)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Catálogo JSON malformado em '{caminho}': {exc.msg}."
        ) from exc

    if not isinstance(dados, dict):
        raise ValueError("A raiz do catálogo deve ser um objeto JSON.")

    return dados


def _validar_texto_nao_vazio(
    valor: Any, nome_campo: str, indice: int
) -> None:
    """Garante que o valor seja uma string não vazia."""
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(
            f"Documento no índice {indice}: o campo '{nome_campo}' "
            "deve ser uma string não vazia."
        )


def _validar_campos_opcionais(
    documento: dict[str, Any], indice: int
) -> None:
    """Valida os campos opcionais do documento quando não forem nulos."""
    for campo in CAMPOS_OPCIONAIS_TEXTO:
        valor = documento.get(campo)
        if valor is not None:
            _validar_texto_nao_vazio(valor, campo, indice)

    ano = documento.get("ano")
    if ano is not None:
        if isinstance(ano, bool) or not isinstance(ano, int) or ano <= 0:
            raise ValueError(
                f"Documento no índice {indice}: o campo 'ano' deve ser "
                "um inteiro positivo válido ou null."
            )


def _resolver_caminho_seguro(
    arquivo: str, diretorio_dados: Path, indice: int
) -> Path:
    """Valida e resolve o caminho do PDF dentro da raiz de dados."""
    caminho_relativo = Path(arquivo)
    if (
        caminho_relativo.is_absolute()
        or arquivo.startswith(("/", "\\"))
        or ".." in caminho_relativo.parts
    ):
        raise ValueError(
            f"Documento no índice {indice}: o caminho '{arquivo}' "
            "deve ser relativo e não pode escapar da raiz de dados."
        )

    raiz_dados = diretorio_dados.resolve()
    caminho_alvo = (raiz_dados / caminho_relativo).resolve()

    if not caminho_alvo.is_relative_to(raiz_dados):
        raise ValueError(
            f"Documento no índice {indice}: o caminho '{arquivo}' "
            "escapa da raiz de dados permitida."
        )

    if caminho_alvo.suffix.lower() != ".pdf":
        raise ValueError(
            f"Documento no índice {indice}: o arquivo '{arquivo}' "
            "deve possuir extensão '.pdf'."
        )

    if not caminho_alvo.is_file():
        raise FileNotFoundError(
            f"Documento no índice {indice}: arquivo PDF não encontrado "
            f"em '{caminho_alvo}'."
        )

    return caminho_alvo


def _validar_documento(
    documento: Any,
    indice: int,
    ids_vistos: set[str],
    diretorio_dados: Path,
) -> None:
    """Valida todos os campos, regras de domínio e arquivo de um documento."""
    if not isinstance(documento, dict):
        raise ValueError(
            f"Documento no índice {indice}: deve ser um objeto JSON."
        )

    for campo in CAMPOS_OBRIGATORIOS:
        if campo not in documento:
            raise ValueError(
                f"Documento no índice {indice}: campo obrigatório "
                f"ausente '{campo}'."
            )
        _validar_texto_nao_vazio(documento[campo], campo, indice)

    document_id = documento["document_id"]
    if document_id in ids_vistos:
        raise ValueError(
            f"Documento no índice {indice}: 'document_id' duplicado "
            f"'{document_id}'."
        )
    ids_vistos.add(document_id)

    categoria = documento["categoria"]
    if categoria not in CATEGORIAS_PERMITIDAS:
        categorias = ", ".join(sorted(CATEGORIAS_PERMITIDAS))
        raise ValueError(
            f"Documento no índice {indice}: categoria inválida "
            f"'{categoria}'. Valores permitidos: {categorias}."
        )

    tipo_documento = documento["tipo_documento"]
    if tipo_documento not in TIPOS_DOCUMENTO_PERMITIDOS:
        tipos = ", ".join(sorted(TIPOS_DOCUMENTO_PERMITIDOS))
        raise ValueError(
            f"Documento no índice {indice}: tipo_documento inválido "
            f"'{tipo_documento}'. Valores permitidos: {tipos}."
        )

    _validar_campos_opcionais(documento, indice)
    _resolver_caminho_seguro(documento["arquivo"], diretorio_dados, indice)


def validar_catalogo(
    caminho_catalogo: str | Path,
    diretorio_dados: str | Path | None = None,
) -> dict[str, Any]:
    """Valida o catálogo bibliográfico e a existência segura dos PDFs."""
    caminho = Path(caminho_catalogo)
    catalogo = carregar_catalogo(caminho)

    if "fontes" not in catalogo:
        raise ValueError("O catálogo deve conter a chave obrigatória 'fontes'.")

    fontes = catalogo["fontes"]
    if not isinstance(fontes, list):
        raise ValueError("O campo 'fontes' do catálogo deve ser uma lista.")

    if not fontes:
        raise ValueError("A lista 'fontes' do catálogo não pode estar vazia.")

    raiz_dados = (
        Path(diretorio_dados)
        if diretorio_dados is not None
        else caminho.resolve().parent
    )

    ids_vistos: set[str] = set()
    for indice, documento in enumerate(fontes):
        _validar_documento(documento, indice, ids_vistos, raiz_dados)

    return catalogo


if __name__ == "__main__":
    raiz_projeto = Path(__file__).resolve().parents[1]
    caminho_padrao = raiz_projeto / "data" / "catalogo_fontes.json"
    catalogo_validado = validar_catalogo(caminho_padrao)
    print(
        f"Catálogo válido: {len(catalogo_validado['fontes'])} "
        "fontes verificadas."
    )
