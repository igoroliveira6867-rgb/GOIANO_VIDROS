# Site da Goiano Vidros

O site mostra os serviços feitos, os produtos, as cores e os contatos, e transforma o pedido de orçamento numa mensagem de WhatsApp pronta. O endereço dele é `www.goianovidros.com.br`.

São páginas prontas: um programa em Python monta tudo de uma vez, e o que vai para a internet é só o resultado. Por isso o site é rápido, não tem mensalidade no Cloudflare (o domínio é pago no Registro.br) e **não guarda nada** de quem visita: o que a pessoa escreve no formulário vai só na mensagem dela.

## Mudar os dados da empresa

Tudo o que muda fica em [`site_clientes/empresa.toml`](../site_clientes/empresa.toml): WhatsApp, horário, Instagram, cores e fotos. O que ficar vazio não aparece no site. Só o WhatsApp e a cidade são obrigatórios.

O **endereço** está vazio de propósito: a empresa pediu para a localização ficar só no Google. O site mostra a cidade, sem link para o mapa.

Os **produtos** vêm do catálogo do aplicativo (`src/motor/modelos.py`): um modelo novo lá aparece no site sozinho. O desenho dele se faz em `site_clientes/desenhos.py`.

## Marcar uma cor como esgotada

Quando uma cor acabar, escreva o nome dela no `empresa.toml`, igual ao da lista de cores:

```toml
vidros_esgotados = ["Verde"]
aluminios_esgotados = ["Bronze"]
```

Ela continua no site, riscada e com a palavra **Esgotado**, e ninguém consegue escolher. Para mais de uma, separe com vírgula: `["Verde", "Bronze"]`. Quando chegar de novo, tire o nome; se não sobrar nenhum, deixe `[]`. Depois é só publicar de novo.

## Pôr uma foto

As fotos passam por um programa antes de ir para o site. Ele:

- acerta a luz e diminui o tamanho, para abrir rápido no celular;
- põe a **marca d'água** com o nome da empresa no meio;
- tira os **dados escondidos** que o celular grava, como o lugar onde a foto foi tirada (é o endereço do cliente!).

```bash
python -m site_clientes.fotos "C:\fotos\IMG_123.jpg" box-preto
```

Depois, no fim do `empresa.toml`, diga o que é:

```toml
[[fotos]]
arquivo = "box-preto.webp"
legenda = "Box de canto com alumínio preto"
produto = "Box de canto (em L)"
```

O `produto` tem que ser um nome do catálogo, ou `Outro projeto`: é o que o botão **Quero um parecido** marca no pedido. A ordem das fotos no arquivo é a ordem no site.

**Antes de pôr:** olhe se não aparece gente (também no reflexo do vidro), placa de carro, número da casa ou papel com nome. Dá para cortar com `--recorte` (esquerda, topo, direita e base, em pontos da foto):

```bash
python -m site_clientes.fotos foto.jpg piscina --recorte 40,300,1090,1230
```

Peça para o cliente se pode usar a foto da casa dele. A marca d'água não impede ninguém de salvar a foto, mas quem copiar leva o nome da empresa junto.

## Aparecer no Google

O site avisa o Google que existe de três jeitos: pelo link na **ficha da empresa** no Google Maps, pelo **Search Console** (a ferramenta grátis do Google para donos de site, em `search.google.com/search-console`) e pelo mapa do site, que é montado sozinho em `sitemap.xml`.

O `codigo_do_google`, no `empresa.toml`, prova para o Search Console que o site é da empresa. Não é senha, mas **não apague**: o Google confere de tempos em tempos.

O Google leva de alguns dias a algumas semanas para ler um site novo, e não aceita dinheiro para melhorar a posição na busca. Pago é só anúncio.

## Ver antes de publicar

```bash
python -m site_clientes.gerar --previa
```

A prévia fica em `site_clientes/previa`. O que ainda não foi preenchido aparece com um exemplo, marcado em amarelo. Para abrir, rode o comando abaixo e entre em http://127.0.0.1:8000:

```bash
python -m http.server --directory site_clientes/previa
```

## Publicar

**O site já está na conta da empresa no Cloudflare** desde 28/12/2026: é o Worker `goiano-vidros-site`. Daqui para a frente é só atualizar quando os dados, as fotos ou o visual mudarem. Publicar de novo troca o site inteiro na hora, sem sair do ar. Dá para fazer de dois jeitos:

- **pelo Claude**, com o conector do Cloudflare ligado: peça para ele publicar o site de novo (foi assim na primeira vez);
- **pelo terminal**, como está abaixo.

Monte o site de verdade (fica em `site_clientes/publico`):

```bash
python -m site_clientes.gerar
```

E mande para o Cloudflare (precisa do [Node.js](https://nodejs.org); na primeira vez, ele abre o navegador para entrar na conta):

```bash
cd site_clientes
```

```bash
npx wrangler deploy
```

## O domínio

O `goianovidros.com.br` foi comprado no [Registro.br](https://registro.br), onde se paga a anuidade. Quem cuida dos endereços é o Cloudflare:

| Endereço | O que abre |
|---|---|
| `www.goianovidros.com.br` | o site |
| `goianovidros.com.br` | leva para o `www` |
| `acompanhe.goianovidros.com.br` | a [página do cliente](acompanhamento.md#com-o-endereço-da-empresa) |
| `goiano-vidros-site.<sua conta>.workers.dev` | o mesmo site, para testar (não aparece no Google) |

O domínio está no Cloudflare desde 28/12/2026. Publicar de novo não mexe nisso.

O Cloudflare põe um contador de visitas dele, sozinho, nos domínios do plano grátis. O nosso tem uma regra que desliga isso (no domínio, em **Rules > Configuration Rules**): **não apague**. Na página do cliente, o contador guardaria o endereço secreto de cada link.

Se um dia o site mudar de conta, ligue o endereço em **Workers & Pages > goiano-vidros-site > Settings > Domains & Routes > Add > Custom Domain**.
