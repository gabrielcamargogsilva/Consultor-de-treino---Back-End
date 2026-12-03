# Relatório reproduzível da avaliação RAG

O módulo `services.rag_evaluation_report` executa o Evaluation Runner existente
e grava dois artefatos: o JSON integral retornado pelo runner, com os resultados
individuais, e um relatório Markdown derivado desse JSON. O relatório não refaz
a recuperação, não recalcula métricas por uma implementação paralela e não
chama Gemini.

## Como executar

Com o índice vetorial disponível:

```powershell
python -m services.rag_evaluation_report `
  --dataset data/evaluation/rag_dataset.json `
  --database chroma_db_treinai `
  --k 3 `
  --json-output reports/rag/evaluation.json `
  --markdown-output reports/rag/evaluation.md
```

Os caminhos de saída acima são os padrões e podem ser omitidos. A execução
reutiliza `services.rag_evaluation_runner.executar_avaliacao`; portanto, cada
consulta concluída ou falha é capturada uma única vez. Os arquivos de saída são
criados ou sobrescritos. O comando retorna código diferente de zero se houver
falhas de infraestrutura, mas ainda salva os resultados disponíveis e o
relatório.

O JSON é salvo sem remover nem transformar os resultados individuais do
runner. O Markdown apresenta as métricas agregadas e por `query_type`, contagens
de consultas concluídas, recuperações vazias e falhas, além dos rankings por
caso. A ordem dos resultados recuperados é mantida. A mesma entrada JSON produz
o mesmo conteúdo Markdown; não é incluído timestamp que torne a comparação
entre execuções desnecessariamente variável.

## Interpretação

- `metrics: null` significa que nenhum caso foi avaliado com sucesso. O relatório
  mostra as métricas como não calculadas; isso não equivale a valor `0.0`.
- Uma métrica numérica `0.0` é mostrada como `0.0000`. Um valor `null` é
  apresentado como indisponível, nunca substituído por zero.
- Recuperação vazia é uma consulta concluída com uma lista de resultados vazia.
  Ela permanece incluída nas métricas e não é falha de infraestrutura.
- Casos com falha de infraestrutura são listados separadamente e excluídos das
  médias, conforme o runner.
- As categorias usam `query_type` (`positive`, `contextualized` e `negative`),
  que é a categoria presente no dataset e mantida nos resultados avaliados.
- Os rótulos existentes definem documentos relevantes, mas não definem limiares
  numéricos de aprovação ou reprovação. Por isso, o relatório não classifica
  casos por métricas e não trata falhas de infraestrutura como reprovações.
- O Evaluation Runner não inclui auditorias de grounding nem integridade de
  citações. Na ausência desses resultados reais no artefato, o relatório
  explicita que não foram avaliados; não infere nem cria resultados.

## Limitações de reprodução

Para repetir uma execução, preserve a mesma versão do dataset, o mesmo `K` e o
mesmo índice vetorial. O comportamento de recuperação pode variar se o índice,
os documentos ou o serviço de busca mudarem. O dataset rotula documentos, não
chunks, e contém cobertura temática limitada; consulte
[`evaluation_dataset.md`](./evaluation_dataset.md).

As falhas de infraestrutura registram tipo e mensagem do erro emitido pelo
runner. Um dataset inválido interrompe a execução antes da gravação dos
relatórios, em vez de ser representado como uma avaliação com métricas zero.
