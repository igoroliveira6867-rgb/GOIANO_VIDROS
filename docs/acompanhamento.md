# Link para o cliente acompanhar

Cada serviço da agenda pode ter um link. O cliente abre no celular e vê em que fase está; quando a fase muda no aplicativo, a página dele muda sozinha.

São duas partes:

- a **página** (pasta `pagina_acompanhamento`), que fica na internet, no Cloudflare;
- o **aplicativo**, que manda para ela o que mudou na agenda.

## No aplicativo

A página é ligada uma vez só, em **Ajustes > Página do cliente > Ligar a página** (veja [como pôr a página na internet](#pôr-a-página-na-internet-uma-vez-só)). Depois, no serviço, o cartão **Link para o cliente acompanhar** tem:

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

**Não vão para a internet:** preços, telefone e endereço do cliente, as observações e o número do pedido na têmpera.

A página não aparece no Google. O fim do link é um código sorteado de 20 letras e números, que ninguém acha tentando. Mas quem receber o link consegue abrir: ele é como uma chave, e o cliente pode mandar para outra pessoa.

## Quando a página muda

- Logo depois de qualquer mudança no serviço (fase, dia, hora, nome, o que vai ser feito) ou nos dados da empresa.
- Com a página aberta no celular do cliente, a novidade aparece em até 30 segundos, sem ele tocar em nada.
- **Sem internet**, o aplicativo avisa que o cliente ainda não vê a última mudança e tenta de novo sozinho. Se for fechado antes, manda quando abrir.
- Excluir o serviço da agenda tira a página do ar.
- Uma página que fica **um ano** sem mudar é apagada.

## Mais de um aparelho

No aparelho que já está ligado, abra **Ajustes > Ligar outro aparelho** e copie o código. No outro, **Ligar a página** e cole. Esse código tem a chave da página: é só para aparelhos da empresa.

A agenda ainda não passa de um aparelho para o outro. Cada um cuida dos links dos serviços que estão nele.

## Pôr a página na internet (uma vez só)

**Já está no ar** desde 28/12/2026, na conta da empresa no Cloudflare: é o Worker `goiano-vidros`. Daqui para a frente é só atualizar quando a pasta `pagina_acompanhamento` mudar. Atualizar não apaga os links nem a chave. Dá para fazer de três jeitos:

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

Copie o endereço, abra **Ajustes > Ligar a página** e cole. O primeiro aparelho que liga fica dono da página: ela guarda a chave dele e não aceita outra. Por isso, ligue logo depois de publicar.

O `<sua conta>` do endereço dá para trocar no Cloudflare, em **Workers & Pages > Your subdomain > Change**. Troque **antes** de mandar os links: os que já foram param de funcionar.

### Com o endereço da empresa

O endereço `workers.dev` funciona bem para começar, mas o Cloudflare recomenda um domínio próprio para o que é importante para o negócio. O da empresa é o `acompanhe.goianovidros.com.br` (no Worker, em **Settings > Domains & Routes**). Os dois abrem a mesma página, e o antigo continua funcionando. No domínio há uma regra que desliga o contador de visitas do Cloudflare, para ele não guardar o endereço dos links: não apague.

Para o aplicativo mandar os links com o endereço novo, abra **Ajustes > Página do cliente**, toque em **Desligar**, depois em **Ligar a página**, e escreva `acompanhe.goianovidros.com.br`. A chave continua a mesma. **Desligar tira do ar os links que os clientes já receberam:** faça isso antes de mandar o primeiro, ou mande de novo depois.

## Quanto custa

No plano grátis do Cloudflare, nada. Ele aguenta 100 mil pedidos por dia, e uma página aberta faz dois por minuto. Se passar disso, a página para de abrir até as 21 h, quando a contagem recomeça; não gera cobrança.

## Se perder a chave

A chave fica só nos aparelhos ligados. Se todos se perderem (computador formatado, celular perdido), a página não aceita mais nenhum. Aí ela precisa começar do zero:

1. Em `src/index.js`, mude o nome da classe `Fichas` para `Fichas2`.
2. No `wrangler.jsonc`, troque também em `class_name` e deixe o `exports` assim:

   ```jsonc
   "exports": {
     "Fichas": { "type": "durable-object", "state": "deleted" },
     "Fichas2": { "type": "durable-object", "storage": "sqlite" }
   },
   ```

3. Publique e ligue de novo no aplicativo. Os links antigos param de funcionar.

Se um aparelho com a chave for roubado, faça o mesmo: quem tem a chave consegue mudar as páginas.

## Por dentro

O aplicativo monta a **ficha** de cada serviço com os textos prontos (`src/motor/acompanhamento.py`) e manda para a página, que só guarda e mostra. Mudar uma frase não exige publicar a página de novo.

| Pedido | O que faz |
|---|---|
| `GET /a/<código>` | A página do cliente |
| `GET /api` | Diz que é a página da Goiano Vidros (o aplicativo confere antes de ligar) |
| `POST /api/ligar` | Cadastra a chave; a primeira que chega fica valendo |
| `PUT /api/a/<código>` | Publica a ficha de um serviço |
| `DELETE /api/a/<código>` | Tira do ar |
| `DELETE /api` | Apaga tudo, até a chave |

Fora os dois `GET`, todos levam a chave (`Authorization: Bearer <chave>`). A página guarda só o resumo dela (SHA-256).

Do lado do aplicativo, `aplicativo/acompanhamento.py` fala com a página e `aplicativo/tela_acompanhamento.py` decide quando publicar. O arquivo `acompanhamento.json` guarda o endereço, a chave e o código de cada serviço.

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
