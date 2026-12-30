# Link para o cliente acompanhar

Cada serviço da agenda pode ter um link. O cliente abre no celular e vê em que fase está; quando a fase muda no aplicativo, a página dele muda sozinha.

São duas partes:

- a **página** (pasta `pagina_acompanhamento`), que fica na internet, no Cloudflare;
- o **aplicativo**, que manda para ela o que mudou na agenda.

A mesma página guarda também a cópia dos dados da empresa, para os aparelhos ficarem iguais. Isso está em [aparelhos.md](aparelhos.md).

## No aplicativo

Ligue uma vez só, em **Ajustes > Aparelhos da empresa** ([como ligar](aparelhos.md#ligar-os-aparelhos)). Quem não quer guardar os dados na internet liga só o link dos clientes, em **Ajustes > Página do cliente > Ligar a página**. Depois, no serviço, o cartão **Link para o cliente acompanhar** tem:

- **Mandar pelo WhatsApp**: abre a conversa com o cliente, com a mensagem e o link prontos;
- **Copiar o link**;
- **Ver a página**, do jeito que o cliente vê;
- **Tirar do ar**: o link para de funcionar. Se mandar de novo, o link é outro.

Na lista da agenda, o serviço que tem link mostra um símbolo de corrente. O **Avisar o cliente pelo WhatsApp** também leva o link, se o serviço já tiver um.

## O que o cliente vê

O nome dele, a fase, o dia e a hora marcados, a previsão do vidro (enquanto está na têmpera), as etapas com as datas, o que vai ser feito e os botões para falar com a empresa. Os nomes das fases são outros, para quem não é do ramo:

| Na agenda | Na página do cliente |
|---|---|
| Agendado | Agendado (ou **Pedido recebido**, se ainda não tem dia) |
| Pedir o vidro | Pedido confirmado |
| Na têmpera | Vidro em produção |
| Pronto para retirar | Vidro pronto |
| Pronto para instalar | Pronto para instalar (ou **para entregar**, se for entrega) |
| Concluído | Concluído |
| Cancelado | Cancelado |

**Não aparecem na página dele:** preços, telefone e endereço, as observações e o número do pedido na têmpera.

A página não aparece no Google. O fim do link é um código sorteado de 20 letras e números, que ninguém acha tentando. Mas quem receber o link consegue abrir: ele é como uma chave, e o cliente pode mandar para outra pessoa.

## Quando a página muda

- Logo depois de qualquer mudança no serviço (fase, dia, hora, nome, o que vai ser feito) ou nos dados da empresa.
- Com a página aberta no celular do cliente, a novidade aparece em até 30 segundos, sem ele tocar em nada.
- **Sem internet**, o aplicativo avisa que o cliente ainda não vê a última mudança e tenta de novo sozinho. Se for fechado antes, manda quando abrir.
- Excluir o serviço da agenda tira a página do ar.
- Uma página que fica **um ano** sem mudar é apagada.

## Mais de um aparelho

Com os [aparelhos ligados](aparelhos.md#ligar-os-aparelhos), a agenda e os links são os mesmos em todos: um manda o link, outro muda a fase, e a página do cliente acompanha.

## Pôr a página na internet (uma vez só)

**Já está no ar** desde 28/12/2026, na conta da empresa no Cloudflare: é o Worker `goiano-vidros`. A versão que guarda também os dados da empresa entrou em 30/12/2026. Daqui para a frente é só atualizar quando a pasta `pagina_acompanhamento` mudar, e sempre **antes** de soltar o aplicativo que precisa dela. Atualizar não apaga os links, a chave nem os dados. Por uns dois minutos, enquanto a versão nova chega a todos os servidores, a página pode responder com erro ao aplicativo, que tenta de novo sozinho. Dá para fazer de três jeitos:

- **pelo Claude**, com o conector do Cloudflare ligado: peça para ele publicar a página de novo (foi assim na primeira vez);
- **sozinha**, a cada mudança no `main`: no Cloudflare, abra **Workers & Pages > goiano-vidros > Settings > Builds > Connect**, escolha o `GOIANO_VIDROS` e ponha `pagina_acompanhamento` na pasta (*Root directory*). O resto fica como está;
- [pelo terminal](#pelo-terminal).

### Do zero, em outra conta

Precisa de uma conta no [Cloudflare](https://dash.cloudflare.com/sign-up). O plano grátis serve e não pede cartão. Há dois caminhos: pelo site ou pelo terminal.

### Pelo site do Cloudflare

Não precisa instalar nada, e a página se atualiza sozinha quando o código muda no `main`.

1. Entre no Cloudflare e abra **Workers & Pages > Create application > GitHub**. Na primeira vez, ele pede para entrar no GitHub e escolher o repositório.
2. Escolha o `GOIANO_VIDROS` e preencha:
   - nome do projeto (*Worker name*): `goiano-vidros`
   - pasta (*Root directory*): `pagina_acompanhamento`
   - o comando de publicar (*Deploy command*) fica como está: `npx wrangler deploy`
3. Clique em **Save and Deploy** e espere terminar. O endereço é `goiano-vidros.<sua conta>.workers.dev`.

O nome tem que ser igual ao `name` do `wrangler.jsonc`, senão o Cloudflare recusa.

### Pelo terminal

Precisa do [Node.js](https://nodejs.org) 22.19 ou mais novo.

```bash
cd pagina_acompanhamento
```

```bash
npm ci
```

```bash
npx wrangler login
```

```bash
npx wrangler deploy
```

O endereço aparece no fim.

### Ligar no aplicativo

Copie o endereço, abra **Ajustes > Aparelhos da empresa > Este é o primeiro** e cole no lugar do que vem escrito. O primeiro aparelho que liga fica dono da página: ela guarda a chave dele e não aceita outra. Por isso, ligue logo depois de publicar.

O `<sua conta>` do endereço dá para trocar no Cloudflare, em **Workers & Pages > Your subdomain > Change**. Troque **antes** de mandar os links: os que já foram param de funcionar.

### Com o endereço da empresa

O endereço `workers.dev` funciona bem para começar, mas o Cloudflare recomenda um domínio próprio para o que é importante para o negócio. O da empresa é o `acompanhe.goianovidros.com.br` (no Worker, em **Settings > Domains & Routes**). Os dois abrem a mesma página, e o antigo continua funcionando. No domínio há uma regra que desliga o contador de visitas do Cloudflare, para ele não guardar o endereço dos links: não apague.

O aplicativo já vem com ele escrito. O aparelho que foi ligado com o endereço antigo passa para o novo em **Ajustes > Aparelhos da empresa > Este é o primeiro**. Os links que os clientes já receberam continuam funcionando.

## Quanto custa

No plano grátis do Cloudflare, nada. Ele aguenta 100 mil pedidos por dia. Uma página de cliente aberta faz dois por minuto, e um aparelho ligado, com o aplicativo na tela, no máximo quatro: cinco aparelhos abertos dez horas por dia não passam de 12 mil. Se um dia passar do limite, a página para de responder até as 20 h (hora de Cuiabá), quando a contagem recomeça. Não gera cobrança, e o aplicativo continua funcionando com o que está no aparelho.

## Se perder a chave

A chave da página fica nos aparelhos ligados e no código de recuperação. Perdeu só um aparelho, ou perdeu todos mas guardou o código? Veja em [aparelhos.md](aparelhos.md#perdi-um-aparelho).

### Sem nenhum aparelho e sem o código de recuperação

Os dados continuam na conta da empresa no Cloudflare, mas a página não aceita ninguém. Quem entra nessa conta consegue dar uma chave nova para ela. Peça para o Claude, com o conector do Cloudflare ligado, ou faça assim:

1. Num computador com Python, rode o comando abaixo. Ele mostra um código de recuperação novo e o resumo dele.

   ```bash
   python -c "import secrets, hashlib; c = secrets.token_urlsafe(32); print('Código de recuperação: acompanhe.goianovidros.com.br#' + c); print('Resumo:', hashlib.sha256(c.encode()).hexdigest())"
   ```

2. No Cloudflare, abra a página [Durable Objects](https://dash.cloudflare.com/?to=/:account/workers/durable-objects), escolha o do `goiano-vidros` e clique em **Data Studio**. O nome do objeto é `empresa`.
3. Na aba **Query**, rode este comando, com o resumo no lugar certo. **Não apague a linha**: sem chave nenhuma, a página fica de quem ligar primeiro, com os dados junto.

   ```sql
   UPDATE ajustes SET valor = 'cole aqui o resumo' WHERE nome = 'chave';
   ```

4. No aparelho novo, abra **Ajustes > Aparelhos da empresa > Já tem outro ligado > Usar o código de recuperação** e cole o código. Guarde ele fora dos aparelhos.

## Por dentro

O aplicativo monta a **ficha** de cada serviço com os textos prontos (`src/motor/acompanhamento.py`) e manda para a página, que só guarda e mostra. Mudar uma frase não exige publicar a página de novo.

| Pedido | O que faz |
|---|---|
| `GET /a/<código>` | A página do cliente |
| `GET /api` | Diz que é a página da Goiano Vidros e o que ela sabe fazer (o aplicativo confere antes de ligar) |
| `POST /api/ligar` | Cadastra a chave; a primeira que chega fica valendo |
| `POST /api/dados` | Manda o que mudou neste aparelho e recebe o que mudou nos outros |
| `POST /api/convite` | Dá um código de 8 números para ligar outro aparelho (vale 10 minutos, ou até 10 erros) |
| `POST /api/entrar` | O outro aparelho troca o código pela chave |
| `POST /api/chave` | Troca a chave, quando um aparelho se perde |
| `PUT /api/a/<código>` | Publica a ficha de um serviço |
| `DELETE /api/a/<código>` | Tira do ar |
| `DELETE /api` | Apaga tudo: os dados, as fichas e a chave |

Fora os dois `GET` e o `/api/entrar`, todos levam a chave (`Authorization: Bearer <chave>`). A página guarda só o resumo dela (SHA-256); a chave inteira só fica lá enquanto um código de 8 números está valendo.

Na página, `src/index.js` responde aos clientes, `src/fichas.js` guarda tudo e responde ao aplicativo, e `src/pagina.js` desenha a página do cliente. Do lado do aplicativo, `aplicativo/acompanhamento.py` fala com ela, `aplicativo/tela_sincronia.py` decide a hora, e `aplicativo/tela_acompanhamento.py` publica o que falta. O arquivo `acompanhamento.json` guarda o endereço, a chave e o código de cada serviço.

O Cloudflare consegue voltar esse banco de dados para como estava em qualquer hora dos últimos 30 dias ([recuperação no tempo](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/#pitr-point-in-time-recovery-api)), mas não há botão: é preciso publicar a página com esse comando. Se um dia fizer isso, troque depois a `origem`, na tabela `ajustes`, por qualquer outro texto: assim todos os aparelhos comparam tudo de novo com ela.

Se a ficha mudar de formato, aumente `VERSAO_DA_FICHA` nos dois lados (`src/motor/acompanhamento.py` e `src/fichas.js`) e publique a página antes de soltar o aplicativo.

### Testar no computador

```bash
cd pagina_acompanhamento
```

```bash
npm test
```

```bash
npm run dev
```

Com o `npm run dev` rodando, ligue o aplicativo em `http://localhost:8787`.
