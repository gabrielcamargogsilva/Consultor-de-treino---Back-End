# Evaluation Runner

`services/rag_evaluation_runner.py` executa as consultas em
`data/evaluation/rag_dataset.json` através de
`services.busca_semantica.buscar_evidencias_exercicios`. O runner não implementa
ou replica a recuperação e não chama Gemini.

## Execução

Com o índice vetorial já disponível:

```powershell
python -m services.rag_evaluation_runner --dataset data/evaluation/rag_dataset.json --database chroma_db_treinai --k 3
```

O comando imprime um objeto JSON em stdout. `--k` é usado como `top_k` na busca
e como K para Recall, Precision e Hit Rate. MRR usa o ranking retornado pela
mesma busca, limitado a esse `top_k`. O código de saída é diferente de zero se
uma ou mais consultas tiverem falha de infraestrutura.

Também é possível chamar `executar_avaliacao()` passando os caminhos do dataset
e do banco e o valor de `k`. A função retorna o mesmo objeto estruturado.

## Estrutura do resultado

- `dataset_id`, `dataset_version` e `k` identificam a execução.
- `summary` informa casos totais, casos avaliados e falhas de infraestrutura.
- `metrics` contém a média por consulta de Recall@K, Precision@K, Hit Rate@K e
  MRR entre os casos avaliados. É `null` se nenhum caso puder ser avaliado.
- `results` contém apenas consultas concluídas. Cada item mantém
  `expected_document_ids` e `retrieved_results` na ordem retornada, com rank,
  `document_id` e `chunk_id`.
- `infrastructure_failures` identifica o `case_id`, a consulta, o tipo e a
  mensagem da falha de busca. Esses casos não entram nas métricas.

Uma busca concluída com `resultados: []` é um resultado válido, inclusive para
consultas negativas; ela não é registrada como falha. Se o diretório do banco
não existir, cada consulta correspondente é registrada como falha de
infraestrutura, sem chamar a busca.

Os resultados podem conter vários chunks do mesmo documento. Eles são
preservados em `retrieved_results`; as funções de métricas deduplicam IDs de
documento preservando a primeira posição para não contar chunks repetidos como
documentos distintos. Um dataset vazio não dispara buscas e retorna `metrics`
como `null`.
