# Comparador de Preços — Dental Odonto Master

Sistema web para comparar preços de produtos odontológicos da **Dental Odonto Master** com
**Dental Cremer**, **Dental Speed**, **Dental Shop**, **Surya Dental** e **Dental Paiva**.

A **Dental MedSul** saiu do comparador em 12/2026: o site passou a exigir o desafio anti-robô do
Cloudflare em todas as páginas. Volta se a loja liberar um acesso autorizado (API, feed de preços).

## Como funciona

1. Você busca um produto da Odonto Master pelo **SKU** ou pelo **nome**
   - texto com cara de SKU (uma palavra com dígito, ex.: `143026`) → compara direto;
     se o SKU não existir, cai na busca por nome
   - nome (ex.: `sonda exploradora`) → lista os produtos da Odonto Master para escolher;
     com um único resultado, a comparação abre direto
   - enquanto você digita (3+ letras), aparecem sugestões com foto, SKU, marca e preço
     (navegáveis com ↑ ↓ Enter Esc)
2. O sistema consulta a **API GraphQL Wake/Fbits** da Odonto Master e obtém nome, marca, imagem, preço,
   **EAN** e os **atributos da variante** (ex.: "TAMANHO DE LUVA: GRANDE"). O nome não traz a variação —
   o SKU 143026 "Sonda Exploradora - ICE" é a Nº47 —, então ela é somada ao nome usado na comparação
3. Gera termos de busca a partir do nome (`matching.build_queries`) e consulta as 5 lojas em paralelo.
   Em cada loja a busca é em cascata: se o 1º termo não trouxer um produto "exato", tenta o próximo
   (EAN, só na Dental Shop → sem marca → com marca → núcleo curto → "1ª palavra + códigos + marca" →
   grafia alternativa do vocabulário odontológico, ex.: "Boticão" → "Fórceps").
   Em nomes longos, códigos de modelo/cor (Z350, A2) têm prioridade nos termos
   - cada **variação** das lojas (tamanho, numeração, cor) vira um item com SKU, preço e estoque próprios:
     `Specifications` na SmartHint (Cremer/Speed/Paiva) e `items` na VTEX (Shop)
   - **EAN idêntico** = mesmo produto (exato, selo "Mesmo EAN"); EAN válido e **diferente** limita a nota
     a "provável" (outra variante/embalagem ou cadastro divergente)
   - **Embalagem pela descrição**: o título nem sempre diferencia kit de unidade (na Dental Cremer o kit com
     2 seringas + primer e a seringa avulsa do Transbond XT têm o mesmo nome). O sistema lê o que vem na
     embalagem — seção "Valor Referente" da Odonto Master, `Description` da SmartHint (Cremer/Speed/Paiva),
     início da `description` da VTEX (Shop), `short_description` da Surya — e compara kit × unidade,
     quantidade (1 × 2 seringas) e conteúdo (2,5 g × 5 g). A descrição aparece abaixo do nome de cada
     produto, e o selo "Mesma embalagem" marca quando ela confere. Quando a Odonto Master informa o
     conteúdo, entra um termo extra no fim da cascata ("Adesivo Ortodôntico Transbond XT 4g")
4. Pontua cada produto encontrado (`matching.score`) e classifica:
   - **Exato** (≥ 85%), **Provável** (≥ 65%) ou **Similar** (≥ 50%)
   - itens da **mesma marca** (ou marca desconhecida) entram na comparação principal
   - itens de **outra marca** aparecem em "Similares", sem delta destacado
5. A **melhor opção** de cada loja é escolhida nesta ordem: mesmo EAN → maior nível
   (exato > provável > similar) → dentro do nível, preço plausível → entre notas praticamente iguais, mesma
   embalagem, marca confirmada, em estoque e preço mais próximo do da Odonto Master.
   Preços muito distantes (> 1,6× ou < 1/1,6 ≈ 0,62×) recebem o aviso "Preço muito diferente".
   Se a melhor opção tiver esse aviso e não for exata nem o mesmo EAN, um produto do **mesmo tipo**
   (mesma primeira palavra), sem conflito no nome (com × sem, tamanho, modelo, medidas) e com preço
   plausível assume o lugar, mesmo com nota a partir de 25%, com o selo "Escolhido pelo preço".
   Se a loja não tiver **nenhuma** correspondência, um produto do mesmo tipo e da mesma marca, com nota a
   partir de 35%, com 75% das palavras do nome da Odonto Master e preço a até ±15% do dela, é confirmado
   pelo preço (mesmo selo)
6. A diferença de preço usa o **preço normal** dos dois lados; o preço no **Pix** é exibido como informação extra

### O que a pontuação considera

| Regra | Exemplo |
|-------|---------|
| Palavras da Odonto Master encontradas e palavras extras no concorrente | "Sonda Exploradora" × "Sonda Exploradora Nº 5 Colors" → Provável |
| Números, medidas e quantidades | Nº 5 × Nº 47, 1,2 mm, 20 ml, c/ 100. Número a mais no concorrente pesa pouco ("Nº25 21mm" × "1ª Série Nº25 21mm"); números divergentes dos dois lados são outro produto (1:50.000 × 1:100.000) |
| Códigos de modelo | Z350 × Z250 |
| "com X" × "sem X" | Luva **com** pó × **sem** pó |
| Kit / DuoPack × unidade, combos com "+" ou "grátis" | "Kit Resina + 30 Discos" |
| Tipo de produto (léxico odontológico) | "Disco de Lixa Sof-Lex" × "**Tira** de Lixa Sof-Lex" → conflito; "Boticão" = "Fórceps"; "Resina Ortodôntica" = "Adesivo Ortodôntico" |
| Atributos excludentes | infantil × adulto, procedimento × cirúrgica, extra curta × curta × longa, látex × nitrilo, lima **K × H**, broca **FG × CA × PM**, diamantada × carbide, auto × termo × fotopolimerizável, adição × condensação, leve × regular × pesada, lidocaína × articaína, epinefrina × felipressina, seda × nylon, carbamida × hidrogênio. Sem o atributo de um lado, a palavra conta meio ponto |
| Versões da linha | "Z350 XT" × "Z350 XT **Flow**", "Opus" × "Opus **Bulk Fill**" → conflito |
| Regras por tipo | agulha: 30G = 0,3 mm (não 30 gramas), 30G × 27G é conflito; lima: 1ª série = Nº 15–40, e Nº25 × série 15–40 é conflito; anestésico: 1:100.000 = 1:100 (abreviação de algumas lojas), 1:50.000 × 1:100.000 é conflito, e com epinefrina = com vasoconstritor; sutura: 4-0 × 5-0 |
| Variação não confirmada | a Odonto Master informa cor/modelo (A1B), tamanho (PP), numeração (lima Nº25) ou medida (cone 35.05) e o concorrente não traz nenhum → no máximo "provável" |
| Linha → marca | "Filtek Z350" sem marca → Solventum; "Valo" → Ultradent; "Septanest" → Septodont (articaína) |
| "não X" / sem modificador | Estéril × **Não** Estéril; "Luva Látex Pó" × "Luva Látex **Sem** Pó" |
| Sinônimos | c/ = com, s/ = sem, "powder free" = sem pó, talco = pó, nitrílica = nitrilo; no nome do produto, cordless/wireless = sem fio e cores em inglês = português, sem gênero (Black = Preto = Preta), e o vocabulário odontológico (ponta diamantada = broca diamantada, K-File = Lima K, dique = lençol de borracha, bracket = braquete, PVS = silicone de adição, putty = pesada, adrenalina = epinefrina, carpule = tubete…) |
| Descritivos genéricos | "Led", "Bivolt", "Odontológico", "Descartável", "Composta", "Gengival"… sem par do outro lado não contam como palavra ausente/extra |
| Erro de digitação | letra dobrada ("Radii-Call" = "Radii Cal"); palavras de 5+ letras quase iguais |
| Acessório **para** o produto | "Baterias **para** Fotopolimerizador Valo" × "Fotopolimerizador Valo" → conflito |
| Quantidades e unidades | quantidade é comparada à parte das medidas ("C/6 Unidades" não é medida diferente de "Nº25 25mm"; c/ 6 × c/ 3 é conflito); "c/ 100" = "Cx 100" = "100 un" = "100 tubetes"; 1 L = 1000 ml; 1 kg = 1000 g; Nº05 = Nº 5; 1:100.000 = 1:100000; "0,3x21mm" = "0,3 x 21 mm" |
| Códigos com letra | 18**L** × 18**R** (fórceps) e "3M" não são lidos como litros/metros |
| Tamanho | Luva **G** × **M**; "Grande" = G, "Extra Pequeno" = PP |
| EAN | igual → exato; diferente → no máximo provável |
| Embalagem pela descrição | "Kit com 2 Seringas… + 1 Primer" × "Embalagem com 1 seringa de 4g"; 30 × 60 unidades; 2,5 g × 5 g. Itens listados com "+", ";", vírgula ou "Acompanha" ("1 unidade. Acompanha 4 baterias, 1 fonte") são kit. Acessórios ("+ 1 ponteira", "+ mandril") não tornam o item kit |
| Marca (API da loja e sufixo " - Marca"), com aliases | 3M = Solventum, Millennium = Golgran; a marca da Odonto Master citada no nome do concorrente também vale ("Limas V-File **TDK** - Eurodonto", vendida por distribuidora) |
| Nome × descrição | a quantidade do nome ("Lima V-File **(C/6 Unidades)**", descrição só comercial) vale como embalagem e é conferida com a descrição do outro lado ("Embalagem com 6 unidades"); atributos citados na descrição completa da loja ou nas especificações da Odonto Master ("Com núcleo em **NiTi**") confirmam o que falta no nome, desde que a descrição cite a mesma palavra e nenhuma outra do mesmo atributo. A descrição só confirma: trechos negados ("livre de látex") e atributos divergentes não contam, e conflito só vem do nome |
| Linhas com letra solta | "V-File" = "V FILE" (a letra não é descartada); V-File × V+File × W-File × X-File são produtos diferentes (todo "letra + File" é um sistema de lima); lima rotatória × reciprocante é conflito; "+" colado a uma letra ("V+File", "C+") não é combo; "R25" de lima reciprocante = Nº25 |

Aliases de marca e sinônimos gerais ficam em `matching.py` (`BRAND_ALIASES`, `_SYNONYMS`, `_NAME_SYNONYMS`),
assim como as unidades e acessórios de embalagem (`_CONTAINER_UNITS`, `_ITEM_UNITS`, `_UNIT_ALIASES`, `_ACCESSORIES`).
Depois de mudar uma regra, rode os testes (abaixo).

### Conhecimento odontológico (`odontologia.py`)

O vocabulário odontológico fica em um módulo próprio, só com tabelas e regras pequenas. Os textos são
escritos normalizados (minúsculas, sem acento); nas frases, "de/do/da" entre as palavras e o plural são
opcionais. Para ensinar algo novo ao comparador:

| Tabela | Para quê | Exemplo de acréscimo |
|--------|----------|----------------------|
| `TERMOS` | nomes alternativos → forma canônica | `"forceps": ("boticao", "forcep")` |
| `TIPOS` | tipo do produto pelas 3 primeiras palavras do nome (tipos diferentes = conflito) | `"cureta": ("cureta",)` |
| `FACETAS` | atributos excludentes (valores diferentes nos dois lados = conflito) | `"haste": {"fg": ("fg",), "ca": ("ca", "ra")}` |
| `VARIANTES` | versões da linha (de um lado só = conflito) | `"flow"` |
| `PALAVRAS_FRACAS` | descritivos que não contam quando faltam do outro lado | `"descartavel"` |
| `LINHAS` | linha comercial → marca (e atributo implícito) | `_linhas("fgm", ("vittra",))` |
| `ALIASES_BUSCA` | grafia alternativa usada como último termo da busca nas lojas | `("boticao", "forceps")` |

Regras que dependem do tipo (calibre de agulha, numeração e série de limas, proporção do vasoconstritor,
numeração de fio de sutura) ficam em `aplicar_contexto` e `especificacao_do_tipo`; especificações diferentes
dos dois lados (`ESPECIFICACOES`) são conflito. Quando o nome do concorrente não indica o tipo, a categoria da loja é usada
(`matching.with_category`), exceto em acessórios ("… para …").

### IA de apoio (`ia.py`)

As regras acertam o que alguém já ensinou a elas; em produtos "não óbvios" o candidato certo aparece na
busca, mas outro fica com a nota maior. A IA de apoio dá a palavra final, e as regras não decidem o que
ela vê: com a IA ligada, a busca em cascata roda **todos os termos** (não para no primeiro "exato") e
**tudo o que a busca trouxe**, até 30 produtos por loja — primeiro os da **mesma marca** (ou marca
desconhecida), qualquer que seja a nota, e depois os de outras marcas, mesmo com nota baixa (a loja pode
informar a distribuidora como marca) — vai, numa única chamada, para o Claude. Ou seja, o certo que estava
em "Similares" ou em "Todos os produtos encontrados na busca" também é avaliado. A melhor opção das regras
sempre vai junto. O nome engana as regras ("Resina Ortodôntica" na Surya é
o "Adesivo Ortodôntico" Transbond XT; "Sugador Plastico Endo" é o "Sugador Endodôntico" da SSPlus), mas não
a IA, que recebe os candidatos junto com nome, variação, EAN, embalagem, descrição e preço da Odonto Master. Ele responde, por
loja, qual é o mesmo produto (ou nenhum), com a confiança e um motivo curto:

| Resposta | Na tela |
|----------|---------|
| o mesmo que as regras escolheram | selo "Confirmado pelo Claude" / "pelo Gemini" |
| outro candidato | ele passa a ser a melhor opção, com o selo "Escolhido pelo Claude" / "pelo Gemini" |
| nenhum confere (confiança alta) | a loja fica sem correspondência; os descartados vão para "Similares", com o aviso "Claude/Gemini não confirmou" |
| nenhum confere (confiança média) | a escolha das regras fica, com o aviso "Claude/Gemini não confirmou" |
| confiança baixa | nada muda |

**Busca de resgate**: quando a IA diz que nada confere numa loja (inclusive loja em que a busca não trouxe
nenhum produto), ela sugere na mesma resposta até 3 termos novos (outro nome comercial, sinônimo, grafia,
só a linha/modelo), diferentes dos já buscados. A loja é pesquisada de novo com eles e uma 2ª chamada julga
só os produtos novos. Se um conferir (confiança alta ou média), ele vira a melhor opção com o selo
"Escolhido pela IA" e "(achado na busca extra da IA)" no motivo. Os termos extras aparecem nos termos
usados e os produtos novos em "Todos os produtos encontrados". No máximo 2 chamadas por comparação; falha
no resgate não muda nada.

O motivo aparece ao passar o mouse sobre o selo. EAN idêntico dispensa a IA. Se ela falhar (sem resposta
em 150 s no Claude ou 90 s no Gemini, Gemini sobrecarregado mesmo após uma 2ª tentativa, cota esgotada,
formato inválido), a comparação segue com as regras e a tela avisa "Gemini
indisponível (motivo)" ou "Claude indisponível (motivo)". O veredito
fica 15 min em cache, como as buscas. Com a IA, a comparação fica mais lenta (todos os termos, prompt maior
e, às vezes, a busca de resgate): ~20 s no SKU 143026.

**Dois provedores, escolhidos na tela.** No topo da página, o seletor **IA: Claude | Gemini | Desligada**
vale para o navegador (cookie `ia`, guardado por 1 ano); ao trocar numa comparação, ela é refeita (as
buscas vêm do cache, só a IA julga de novo). Opção indisponível aparece desativada, com o motivo. Os dois
recebem o mesmo prompt e respondem no mesmo formato (`ia.PROVEDORES`):

| Provedor | Como chama | Onde funciona | Requisito |
|---|---|---|---|
| Claude | Claude Code em modo headless (`claude -p`, sem ferramentas, hooks nem plugins) | só local | Claude Code instalado e logado na conta **de quem usa a máquina** |
| Gemini | API do Google, `generateContent` com resposta em JSON (`requests`, sem SDK) | local e Vercel | variável `GEMINI_API_KEY` |

Sem escolha no navegador, vale `COMPARADOR_IA` (`cli`/`claude`, `gemini`, `off`); sem ela, o Gemini (se
houver chave), senão o Claude (se houver o Claude Code), senão desligada. A API também aceita `?ia=`.

**Chave do Gemini**: crie em https://aistudio.google.com (botão "Get API key") e defina `GEMINI_API_KEY`
na máquina e, para a Vercel, em Settings → Environment Variables. O plano gratuito tem cota diária (cada
comparação faz 1 ou 2 chamadas de ~20–30 mil tokens); esgotada, a tela avisa e as regras seguem. No plano
gratuito o Google pode usar o que é enviado para melhorar os produtos dele: aqui são só dados públicos das
lojas. `GEMINI_MODELO` troca o modelo (padrão `gemini-flash-latest`, o Flash mais recente).

```bash
# PowerShell: $env:GEMINI_API_KEY = "…"; python app.py
GEMINI_API_KEY=… python app.py
COMPARADOR_IA=cli python comparator.py 121580   # linha de comando, com o Claude
```

**Medir o acerto**: `data/gabarito.json` guarda, por SKU da Odonto Master, o SKU certo em cada loja
(`null` = a loja não vende). `python avaliar.py` compara cada SKU só com as regras e com regras + cada
IA disponível (Claude e Gemini) e mostra os acertos por loja (`--ia gemini` roda uma IA só; `--sem-ia`,
só as regras). Cada produto que a chefa vir errado entra no
gabarito.

### Testes

```bash
python -m unittest discover -s tests -v
```

Testes offline das regras de pontuação, termos de busca, EAN e escolha da melhor opção.

### Robustez

- Falhas temporárias (conexão, timeout, HTTP 429/5xx) são repetidas automaticamente com espera crescente
- "Loja indisponível" é diferente de "nenhum produto": respostas fora do formato (API mudou, `shcode`
  da SmartHint inválido, página de bloqueio do WAF na Dental Speed) aparecem como erro da loja
- Se a API da Odonto Master falhar, a tela diz isso (HTTP 503) em vez de "SKU não encontrado"
- Cada busca (loja + termo) fica **15 min em cache**; **Atualizar preços** (ou `refresh=1` na URL) refaz
  as buscas

## Pré-requisitos

- Python 3.10 ou superior
- pip

## Instalação

```bash
# 1. Clone ou baixe o projeto
cd "C:\Users\adriano.almeida\Desktop\Adriano\Preços"

# 2. (Opcional) Crie um ambiente virtual
python -m venv .venv
.venv\Scripts\activate      # Windows
# source .venv/bin/activate # Linux/Mac

# 3. Instale as dependências
pip install -r requirements.txt
```

## Uso

### Interface Web (recomendado)

```bash
python app.py
```

Acesse no navegador: **http://localhost:5000**

#### Atalho na área de trabalho

O botão **Instalar app**, no canto superior direito, instala o comparador como
aplicativo no Chrome e no Edge: o navegador cria o ícone na área de trabalho e no
menu Iniciar, e o comparador passa a abrir em janela própria. O botão só aparece
quando o navegador permite instalar (página em HTTPS ou `localhost`, app ainda não
instalado).

Em navegadores que não instalam sites (Firefox, Safari), o botão vira **Criar
atalho** e baixa o arquivo `Comparador de Preços.url` — basta movê-lo para a área
de trabalho.

### Linha de comando

Os scrapers usam imports relativos, então rode-os como módulos (`python -m`):

```bash
python -m scrapers.odontomaster
python -m scrapers.dentalcremer "sonda exploradora"
python -m scrapers.dentalspeed  "sonda exploradora"
python -m scrapers.dentalshop   "sonda exploradora"
python -m scrapers.suryadental  "sonda exploradora"

# Comparador completo
python comparator.py 143026
```

### API JSON

```
GET  http://localhost:5000/api/compare?sku=143026            (refresh=1 ignora o cache)
GET  http://localhost:5000/api/search?q=sonda%20exploradora&limit=6
```

Com a Odonto Master fora do ar, `/api/compare` e `/api/search` respondem 503.

`/api/search` devolve os produtos da Odonto Master (nome, SKU, marca, imagem, preço e `compare_url`);
é o endpoint usado pelas sugestões do campo de busca.

Na interface, `/compare?q=<SKU ou nome>` é a URL do campo de busca e `/compare?sku=<SKU>` abre direto
a comparação de um SKU.

Observação: a busca por nome da Odonto Master devolve uma variação por produto. Variações do mesmo
produto têm o mesmo nome, mas são itens diferentes (ex.: SKU 143026 é a sonda Nº47); a comparação usa
a variação de cada SKU.

Cada loja em `stores` traz `matches`, `similares`, `all_produtos`, `best_match`, `termos_usados` e `erro`.
Cada match traz `relevance_score`, `match_level`, `brand_match`, `ean_match`, `reasons`, `price_outlier`
e `delta`.

## Estrutura do projeto

```
Preços/
├── app.py                  # Servidor Flask (interface web + API JSON)
├── comparator.py           # Orquestração: busca em cascata, cache, ranqueamento, delta de preço
├── matching.py             # Normalização de nomes, pontuação e termos de busca
├── odontologia.py          # Vocabulário odontológico: sinônimos, tipos, atributos, linhas → marca
├── requirements.txt        # Dependências Python
├── tests/                  # Testes offline (python -m unittest discover -s tests)
├── scrapers/
│   ├── __init__.py
│   ├── base.py             # ScraperError e helpers de nova tentativa (retry)
│   ├── odontomaster.py     # API GraphQL Wake/Fbits
│   ├── dentalcremer.py     # SmartHintScraper genérico + Dental Cremer
│   ├── dentalspeed.py      # SmartHint (fallback: HTML Magento 2)
│   ├── dentalshop.py       # VTEX Intelligent Search
│   ├── suryadental.py      # GraphQL Adobe Commerce
│   └── dentalpaiva.py      # SmartHint (feed Wbuy)
├── templates/
│   └── index.html          # Interface web (Bootstrap 5)
├── pwa/
│   ├── sw.js               # Service worker (sem cache; só habilita a instalação como app)
│   └── icons/              # Ícones do app / atalho na área de trabalho
└── static/                 # Arquivos estáticos (CSS/JS extras)
```

## APIs utilizadas

| Loja | Tipo | Endpoint | Observações |
|------|------|----------|-------------|
| Odonto Master | GraphQL (Wake/Fbits) | `https://storefront-api.fbits.net/graphql` | marca via `productBrand` |
| Dental Cremer | REST JSON (SmartHint) | `https://searches.smarthint.co/v3/Search/GetPrimarySearch` | `shcode=SH-743969`, Pix e estoque |
| Dental Speed | REST JSON (SmartHint) | mesmo endpoint | `shcode=SH-176187`; fallback HTML `/catalogsearch/result/` (curl-cffi) |
| Dental Shop | REST JSON (VTEX) | `/api/io/_v/api/intelligent-search/product_search/` | `operator=or` (o padrão "and" esvazia buscas) |
| Surya Dental | GraphQL (Adobe Commerce) | `https://www.suryadental.com.br/graphql` | via curl-cffi; detalhes abaixo |
| Dental Paiva | REST JSON (SmartHint) | mesmo endpoint da Cremer | `shcode=SH-428351`; detalhes abaixo |

### Surya Dental — particularidades

- URL do produto = `url_key` + `url_suffix` (`.html`); só `url_key` dá 404
- `price_range.regular_price` já vem com a promoção; o preço "de" vem de `table_price[].price`
  quando `promo_price` é o preço final
- `first_price` é o preço no Pix/boleto à vista (3% de desconto)
- estoque em `stock_status`; produtos configuráveis são expandidos por variante

### Dental Paiva — particularidades

- Loja na plataforma Wbuy; a busca do site é a SmartHint. A busca HTML e as páginas de produto
  passam por um anti-bot (`/anti-bot-check`), por isso só a API é usada
- `Sku` vem "N/A": o código do produto está em `Mpn`
- o preço no Pix (5% de desconto) vem em `BankSlipPrice`
- todo item traz a variação "Gênero: unisex", ignorada (não é variação do produto)
- catálogo focado em endodontia e equipamentos; a busca da SmartHint é ampla e traz itens sem
  relação, que a pontuação descarta

## Adicionando novas dentais

1. Crie `scrapers/novo_site.py` com um método `buscar(termo, tamanho) -> list[DentalCremerProduct]`
   (preencha `fonte`, `marca` e, se houver, `preco_pix`), levantando `ScraperError` em falhas de rede/API.
   Se a loja usar SmartHint, basta instanciar `SmartHintScraper(shcode, base_url, fonte)`
   (o shcode aparece no HTML da loja como `SH-xxxxxx`; veja `scrapers/dentalpaiva.py`)
2. Registre a busca em `PriceComparator._fetchers` (`comparator.py`)
3. Adicione cor e ícone da loja em `STORE_META` (`app.py`) — a interface usa esse dicionário em todas as telas

## Interface

A página de resultado é organizada do geral para o detalhe:

1. **Produto Odonto Master** — foto, marca, SKU e preço de referência
2. **Veredito** — frase direta sobre a posição da OM (menor preço, maior preço ou Nº lugar) e
   indicadores do mercado (menor, média e maior preço dos concorrentes, lojas com o produto)
3. **Ranking de preços** — OM e a melhor opção de cada loja, do menor para o maior preço, com a
   diferença em R$ e %. Verde = concorrente mais caro que a OM; vermelho = concorrente mais barato
4. **Detalhes por loja** (abas) — produto escolhido, outras opções equivalentes, similares de outras
   marcas e todos os produtos retornados pela busca

Os cálculos de ranking e veredito ficam em `app.py` (`_build_overview`, `_build_verdict`); o
template `templates/index.html` só apresenta os dados.

## Variáveis de ambiente

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `PORT` | `5000` | Porta do servidor Flask |
| `GEMINI_API_KEY` | — | Chave da API do Gemini (liga o Gemini no seletor) |
| `GEMINI_MODELO` | `gemini-flash-latest` | Modelo do Gemini |
| `COMPARADOR_IA` | — | IA padrão quando o navegador não escolheu: `cli`/`claude`, `gemini` ou `off` |
| `FLASK_DEBUG` | `1` | Modo debug (use 0 fora da sua máquina: o debugger do Flask permite executar código) |
