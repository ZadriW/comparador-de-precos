# IA mais participativa na busca (a IA vê tudo + busca de resgate)

## Context

O comparador às vezes exibia o produto errado sem avisar "IA não confirmou". O produto certo quase sempre
foi encontrado (aparecia em "Similares" ou em "Todos os produtos encontrados na busca"), mas a IA de apoio
não chegava a vê-lo, por três filtros das regras: só 8 candidatos por loja; outra marca com nota < 0,25
ficava de fora; a cascata de busca parava no 1º termo que dava "exato". Em casos raros o produto nem
aparecia na busca, e só o vocabulário escrito à mão (`odontologia.ALIASES_BUSCA`) ajudava.

Objetivo do usuário: a IA participar de forma mais ativa da pesquisa e da escolha, cobrindo variações de
nome, tipo etc., sem precisar de uma regra nova a cada erro.

## Abordagens

- **A. A IA vê tudo o que a busca trouxe**: resolve o caso comum (certo nos Similares/Todos); não cobre o
  produto que a busca não acha.
- **B. A IA monta os termos de busca antes de pesquisar**: cobre tudo, mas são 2 chamadas em toda
  comparação, inclusive nas que já acertam.
- **C. A + busca de resgate (escolhida)**: A, e só quando a IA diz "nenhum confere" ela sugere termos e
  a loja é pesquisada de novo. Resolve o caso comum, cobre o raro, e o tempo extra só aparece quando precisa.

## Design

- Com a IA ligada, `_search_store(completa=True)` roda todos os termos. Sem IA (Vercel), nada muda.
- `_candidatos_ia` sem filtro de nota/marca; até `_IA_CANDIDATOS = 30` por loja, mesma marca primeiro.
  Cortes menores de embalagem/descrição dos candidatos no prompt (200/250); `ia.TIMEOUT = 150`.
- O schema ganha `termos` (até 3) por loja; o prompt mostra os "Termos já buscados" e lojas sem produto
  como "(nenhum produto encontrado)". Lojas sem produto (sem erro) também vão à IA.
- `_resgatar`: lojas com `escolha = null` e termos novos (comparados com `matching.normalize`) são
  buscadas em paralelo só com esses termos; uma 2ª chamada julga só os produtos novos. Escolhido
  (alta/média) entra na frente com `ia="escolhido"` e "(achado na busca extra da IA)" no motivo. Termos e
  produtos novos sempre entram na loja. Falha no resgate é só log (não vira `ia_erro`).
- Tela sem mudanças: selos e chips de termos já existentes.

## Não objetivos

- Levar a IA para a Vercel (troca de `ia._chamar_cli` pela API): etapa separada.
- Terceira rodada de resgate.

## Verificação

Testes em `tests/test_ia.py` (busca completa, outra marca com nota 0 chega à IA, limite de 30, resgate com
e sem achado, loja vazia, termo repetido, falhas, confiança baixa, prompt e leitura dos termos).
`python avaliar.py`: 10/10 com regras e com regras + IA nos 3 SKUs do gabarito.
