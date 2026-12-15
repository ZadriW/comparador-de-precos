# Gemini Flash como IA de apoio, com seletor Claude × Gemini na tela

## Context

A IA de apoio (veredito + busca de resgate) só rodava com o Claude Code local (`claude -p`, assinatura
do usuário). Usar a assinatura num serviço para outras pessoas esbarra nos termos da Anthropic, e a API do
Claude é paga. O usuário quis testar o Gemini Flash pela API gratuita do Google e alternar entre os dois
por um seletor na tela, também para ter IA na Vercel (onde não há o CLI do Claude).

## Abordagens

- **Seletor por navegador, via cookie (escolhida)**: cada pessoa escolhe; todos os links de comparação
  levam a escolha sem mudança; funciona na Vercel (disco somente leitura, sem configuração global).
- Parâmetro `?ia=` em cada link: exigiria mexer em todos os links (sugestões, histórico, atualizar).
  Fica só na API JSON.
- Configuração global no servidor: precisaria de banco externo na Vercel.

## Design

- `ia.py`: mesmo `SISTEMA`, `SCHEMA` e `montar_prompt` para os dois. `_chamar_gemini` usa `requests`
  (sem SDK) no `generateContent` v1beta, com `responseJsonSchema` e chave no header `x-goog-api-key`.
  503 (sobrecarga) tenta de novo uma vez; 429/401/403/503/timeout viram mensagens claras.
  `GEMINI_TIMEOUT = 90` s. `ler_resposta_gemini` ignora as partes de raciocínio e reusa a validação
  (`_ler_vereditos`). `PROVEDORES`, `disponiveis`, `padrao`, `escolher` (valida o cookie), `juiz`.
- `comparator.py`: `compare_by_sku(..., juiz=)` por chamada (o comparador é global e atende requisições em
  paralelo); cache do veredito separado por provedor; `ia_provedor` no resultado.
- `app.py`: cookie `ia` (ou `?ia=`) → `ia.escolher` → juiz; `context_processor` com as opções.
- Tela: seletor "IA: Claude | Gemini | Desligada" no topo (indisponível = desativado com o motivo); trocar
  numa comparação a refaz; selos dizem "pelo Claude"/"pelo Gemini".
- `avaliar.py`: uma rodada por IA disponível (`--ia` limita).

## Padrões (decisões minhas)

- Sem escolha: `COMPARADOR_IA`, senão Gemini (com chave), senão Claude (com CLI), senão desligada.
- `GEMINI_MODELO` padrão `gemini-flash-latest` (alias do Google).

## Verificação

Testes com `requests.post` falso (pedido, erros, 503 com nova tentativa, leitura, seletor, cookie).
Chamada real em 15/12/2026: a chave lista os modelos, mas todos os Flash responderam 503 "high demand"
ou não responderam; o acerto do Gemini ainda precisa ser medido com `python avaliar.py --ia gemini`.
