# Integridade das citações

`services/citation_integrity.py` verifica se cada item de `fontes_consultadas`
corresponde a uma evidência numerada disponível e se seus metadados conferem.
É uma validação de rastreabilidade; não altera `/gerar_treino` nem avalia se o
conteúdo da resposta é semanticamente sustentado.

## Critérios

- IDs de evidência devem usar o formato gerado pelo fluxo (`E1`, `E2`, ...).
  Cada referência deve resolver para exatamente uma evidência disponível.
- A referência deve conter os campos estruturais do contrato da resposta. Campos
  opcionais de metadados, como autor, ano, DOI e página, podem ter valor `null`,
  mas precisam corresponder ao que consta na evidência.
- `document_id`, `chunk_id`, título, categoria e `source` são verificados contra
  os metadados da evidência de origem. O `chunk_id` deve seguir a convenção
  `<document_id>::chunk-<índice>`.
- Referências repetidas pelo mesmo `evidence_id` ou pelo mesmo par
  `document_id`/`chunk_id` são reportadas como duplicadas.
- Evidências com IDs repetidos, metadados incompletos ou chunks duplicados
  também aparecem em `evidence_issues`.

O retorno de `avaliar_integridade_citacoes(referencias, evidencias)` é
serializável como JSON. Inclui `status`, contagens, problemas por referência,
duplicatas e problemas nas evidências de origem. Sem referências, o status é
`no_references`; esse resultado não afirma que a resposta está grounded.

## Limitações

- A validação compara as referências com os objetos de evidência fornecidos;
  não reabre PDFs, não consulta o catálogo nem confirma que os metadados
  indexados ainda correspondem ao arquivo original.
- Uma citação íntegra prova apenas que os identificadores e metadados apontam
  para a evidência apresentada. Não prova que essa evidência sustenta uma
  afirmação. Essa avaliação semântica é separada em
  `docs/rag/grounding_evaluation.md`.
- A validação de campos segue o contrato atual de `fontes_consultadas`; mudanças
  nesse contrato devem ser acompanhadas por uma atualização dos critérios e
  testes.
