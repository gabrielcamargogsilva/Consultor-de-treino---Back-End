# Dataset de avaliação do RAG: ground truth

`data/evaluation/rag_dataset.json` registra consultas e os documentos do catálogo
que devem ser considerados relevantes. Esta etapa define os rótulos; não calcula
métricas nem executa consultas contra o RAG.

## Formato e unidade dos rótulos

- `case_id` identifica cada caso de forma estável e única.
- `query_type` classifica a consulta como `positive`, `contextualized` ou
  `negative`.
- `expected_document_ids` contém os `document_id` do catálogo esperados para a
  consulta. Uma lista vazia representa uma consulta negativa sem suporte nos
  documentos disponíveis.
- `evidence_basis` registra os documentos e páginas do PDF efetivamente
  consultados para justificar o rótulo. As páginas são numeradas a partir de 1
  na ordem do arquivo PDF, e não necessariamente correspondem à paginação
  impressa.
- `label_rationale` resume a justificativa do rótulo.

A unidade de relevância é o **documento**, não o chunk. Os PDFs foram
inspecionados nos trechos indicados, mas não foi feita uma análise exaustiva de
cada chunk produzido pelo splitter. Portanto, o dataset não atribui rótulos a
`chunk_id` nem implica que todos os trechos de um documento sejam relevantes.

## Critérios usados

- **Positive:** a consulta pede informação coberta diretamente pelo conteúdo
  identificado nas páginas registradas.
- **Contextualized:** a consulta acrescenta contexto ou combina necessidades;
  são esperados os documentos cujos conteúdos identificados cobrem as partes
  correspondentes.
- **Negative:** a consulta pede informação sem suporte suficiente no catálogo.
  Correspondência de palavras, por si só, não torna um documento relevante.

Os casos positivos e contextualizados foram formulados a partir da inspeção dos
PDFs registrados em `data/catalogo_fontes.json`: a discussão da ordem de
exercícios no documento de força; os exercícios e cuidados para quadríceps no
guia de musculação; a divisão em quatro dias no guia de exercícios; e os
princípios e exercícios de Pilates no guia voltado à lombalgia crônica.

O caso negativo sobre creatina é intencionalmente específico: o guia de
condicionamento menciona creatina como componente da carne vermelha, mas essa
passagem não oferece dose ou protocolo de suplementação. O rótulo negativo
indica falta de suporte para o que foi perguntado, não ausência de qualquer
menção à palavra.

## Limitações

- O catálogo contém somente quatro documentos; a cobertura temática e a
  variedade de consultas são pequenas.
- Os rótulos representam relevância documental para os trechos inspecionados,
  não uma avaliação de qualidade, segurança ou completude da resposta.
- A extração de texto de PDFs pode conter ruído de formatação; os números de
  página apontam para as páginas do arquivo consultadas manualmente.
- Rótulos por chunk exigiriam inspeção dos chunks reais, incluindo os limites e
  sobreposições da segmentação. Eles ficam fora deste dataset e desta etapa.
- Nenhuma métrica foi definida ou calculada, e nenhuma avaliação do RAG foi
  executada.
