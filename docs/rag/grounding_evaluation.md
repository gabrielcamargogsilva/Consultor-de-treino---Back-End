# Avaliação de grounding

`services/rag_grounding.py` produz uma auditoria estruturada de uma resposta e
das evidências recuperadas. É uma ferramenta de avaliação fora do fluxo de
produção: não altera `/gerar_treino`, não chama Gemini e não trata uma
referência válida como prova de suporte.

## Contrato de entrada

`avaliar_grounding(resposta, evidencias, revisoes_semanticas=None)` recebe:

- `resposta`: o objeto retornado pela geração, incluindo
  `plano_markdown`, `avisos_importantes`, `sugestoes_adicionais` e,
  opcionalmente, `fontes_consultadas`. Também reconhece
  `evidencias_utilizadas` quando a resposta bruta do modelo ainda o contém.
- `evidencias`: lista recuperada e numerada como no fluxo de geração. Cada item
  deve conter `evidence_id` no formato `E1`, `E2`, ... e `conteudo` não vazio.
- `revisoes_semanticas`: anotações humanas opcionais por afirmação extraída,
  por exemplo `{"claim_id": "C1", "assessment": "unsupported",
  "evidence_ids": ["E1"]}`. `assessment` aceita `supported`, `unsupported` ou
  `uncertain`; os IDs indicam quais trechos o revisor inspecionou.

Afirmações candidatas são segmentadas de forma determinística a partir de
linhas/frases do plano, avisos e sugestões. Os IDs `C1`, `C2`, ... são locais à
resposta e servem para associar a revisão humana; a segmentação não garante que
cada trecho seja uma afirmação factual independente.

## Validações determinísticas e avaliação semântica

### Determinístico

- Compara IDs citados em `fontes_consultadas`, `evidencias_utilizadas` e
  referências inline (`E1`, `E2`, ...) com os IDs disponíveis nas evidências.
  IDs inexistentes ou referências malformadas aparecem em
  `deterministic_validation.invalid_references`.
- Detecta frases conhecidas que alegam fundamentação, como “com base nas
  evidências”, quando nenhuma evidência foi fornecida.
- Identifica afirmações sem citação inline. As fontes globais em
  `fontes_consultadas` não são atribuídas automaticamente a cada afirmação.

### Semântico

Determinar se o conteúdo de uma afirmação é realmente sustentado por um trecho
exige avaliação semântica. O módulo não tenta inferir isso por sobreposição de
palavras nem por presença de uma citação. Sem anotação humana, a afirmação fica
`unreferenced` ou `requires_semantic_review`, nunca `supported` ou
`unsupported` automaticamente. A anotação `supported` só é aceita quando o
revisor também identifica ao menos um `evidence_id` existente; isso registra
uma decisão semântica explícita, não uma conclusão do validador de referências.

## Resultado

O retorno é serializável como JSON e separa:

- `deterministic_validation`: IDs disponíveis, referências válidas/inválidas e
  alegações de fundamentação sem evidência.
- `semantic_assessment`: afirmações candidatas, avaliações humanas,
  afirmações marcadas como sem suporte, pendentes de revisão e sem citação.
- `summary`: contagens dessas ocorrências.

Uma resposta sem evidências não é automaticamente uma resposta incorreta. O
resultado destaca alegações explícitas de fundamentação sem evidência e mantém
as demais afirmações sem revisão semântica.

## Limitações

- A detecção de frases de fundamentação usa padrões textuais limitados e pode
  não reconhecer paráfrases ou outros idiomas.
- A segmentação em afirmações é aproximada; cabe ao revisor corrigir ou
  interpretar as unidades antes de anotá-las.
- O avaliador não decide semanticamente se uma afirmação é apoiada, contradita
  ou extrapolada. Não chama modelo de linguagem nem realiza revisão automática.
- `fontes_consultadas` no endpoint representa fontes selecionadas para a
  resposta como um todo, não uma ligação confiável entre cada afirmação e um
  chunk.
- A avaliação é observacional e não altera as respostas, referências ou
  validações de produção.
