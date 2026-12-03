# Métricas de recuperação

As funções puras em `services/rag_metrics.py` calculam métricas sobre IDs de
documentos relevantes e IDs de documentos recuperados. Não acessam o dataset,
ChromaDB, Gemini ou qualquer serviço externo. O
`services/rag_evaluation_runner.py` carrega o dataset e usa essas funções após
consultar o serviço de busca semântica existente.

Para uma consulta, considere `R` o conjunto de documentos relevantes e `L` a
lista ordenada de documentos recuperados. `L[:K]` representa os primeiros K
resultados.

## Fórmulas

- **Recall@K**

  `|R ∩ L[:K]| / |R|`

  Mede a fração dos documentos relevantes encontrada no top K. Se `R` for
  vazio, o resultado definido por esta implementação é `0.0`, pois não há
  documentos relevantes a recuperar.

- **Precision@K**

  `|R ∩ L[:K]| / K`

  Mede a fração das K posições que contém documentos relevantes. Se o ranking
  tiver menos de K resultados, as posições não retornadas contam como não
  relevantes. Um ranking vazio produz `0.0`.

- **Hit Rate@K**

  `1.0`, se `R ∩ L[:K]` não for vazio; caso contrário, `0.0`.

- **MRR (Mean Reciprocal Rank)**

  `mean(1 / rank_do_primeiro_documento_relevante)`

  O rank começa em 1. Uma consulta sem documentos relevantes ou sem um documento
  relevante no ranking contribui com `0.0`. MRR calcula a média de um lote de
  consultas; um lote vazio é inválido e gera `ValueError`.

## Entradas e validação

Recall@K, Precision@K e Hit Rate@K recebem sequências de IDs relevantes e
recuperados, além de `k`. `k` precisa ser um inteiro positivo; booleanos não
são aceitos como inteiros. MRR recebe uma sequência de listas relevantes e uma
sequência de rankings recuperados, uma para cada consulta; ambas precisam ter
o mesmo número de consultas.

Os IDs devem ser strings não vazias. IDs repetidos são deduplicados mantendo a
primeira ocorrência; isso evita contar várias vezes o mesmo documento quando
resultados de chunks forem convertidos para uma métrica documental. Sequências
vazias para uma consulta são aceitas e produzem zero quando não há hit. As
funções rejeitam tipos de entrada inválidos em vez de retornar resultados
silenciosamente.

## Limites desta etapa

O ground truth atual, em `data/evaluation/rag_dataset.json`, rotula documentos,
não chunks. Estas funções também operam em IDs documentais: qualquer conversão
de resultados de chunks para documentos deve preservar a ordem e deduplicar
IDs antes do cálculo. O runner registra falhas de recuperação separadamente,
excluindo-as da agregação; uma consulta concluída sem resultados continua
incluída nas métricas com valor zero. Consulte
[`evaluation_runner.md`](./evaluation_runner.md) para o formato de saída e uso.
