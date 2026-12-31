# Goiano Vidros

Sistema da **Goiano Vidros**, vidraçaria que trabalha com **vidro temperado**. Tudo em Python, menos a página na internet, que é em JavaScript.

| Parte | Para quem | O que faz |
|---|---|---|
| **Aplicativo** (`src/aplicativo`), no celular e no computador | Equipe da empresa | Calcula o orçamento na hora (m² de vidro, alumínio, ferragens, instalação), salva orçamentos, manda para o cliente no WhatsApp, gera o pedido para a temperadora, monta projetos (estruturas) com prancha em PDF e tem a agenda dos serviços, com um link para o cliente acompanhar |
| **Página na internet** (`pagina_acompanhamento`) | Clientes com serviço marcado e os aparelhos da empresa | Mostra ao cliente em que fase está o serviço dele. Guarda também a cópia dos dados, para o computador e os celulares da empresa ficarem iguais |
| **Site** (`site_clientes`) | Clientes | Mostra os serviços e recebe pedidos de orçamento direto no WhatsApp da empresa |
| **Motor de cálculo** (`src/motor`) | Usado pelo aplicativo e pelo site | Todas as contas, em Python puro e com testes |

## O aplicativo

Seis abas:

- **Calcular**: escolhe o modelo (janela, box, porta...), digita as medidas do vão em mm e o preço aparece na hora, com as medidas de corte de cada folha e a composição do preço.
- **Orçamentos**: orçamentos salvos com cliente, itens, desconto, deslocamento e situação (em aberto, aprovado...). Botões para **enviar ao cliente pelo WhatsApp**, **compartilhar** e gerar o **pedido de vidro para a temperadora**. O **balanço** mostra custo, margem e lucro estimado (uso interno). Em **O cliente aprovou?**, o orçamento aprovado vai para a agenda.
- **Projetos**: monta as estruturas da obra arrastando as peças para o vão (Light Holder, porta de correr 2 e 4 folhas, porta pivotante, janela 2 e 4 folhas, vidro fixo e bandeira). Um projeto pode ter **várias estruturas** (sala, cozinha, box...). Mostra na hora os vidros com a medida de corte e o **transpasse**, **quantos parafusos vão**, e confere se aguenta (peso das folhas, vento/empurrão, parede ou teto, flecha do trilho e do tubo 5 × 5). Embaixo e nas laterais a pessoa escolhe **parafuso, silicone ou nada**, e vê a conta dos três. Dá para **arrastar alumínios** (até as beiradas ou entre os vidros) e **ferragens** (puxador, fechadura, conector...) para o lugar certo: tudo entra na prancha e no orçamento. A bandeira junta com as peças de baixo por **perfil U**, **ferragens** ou **tubo 5 × 5**. O botão **Prancha (PDF)** gera a prancha com o desenho em escala, cotas, lista de corte, parafusos, a memória de cálculo e o plano de corte do projeto todo; o botão **Orçamento** gera o orçamento com um item por estrutura, com o alumínio em **kit** ou em **barra**. Feito para o computador (a janela abre maximizada), mas funciona no celular.
- **Agenda**: calendário dos serviços (instalação, medição, manutenção, entrega) e a fase de cada um: agendado, pedir o vidro, na têmpera, pronto para retirar, pronto para instalar e concluído. O serviço entra avulso ou pelo orçamento aprovado. Avisa o que atrasou, o que está sem dia e quando o vidro não fica pronto a tempo. Cada serviço pode ter um **link para o cliente acompanhar**, que muda sozinho junto com a agenda. Doze meses depois de cada instalação, lembra de **avisar o cliente da manutenção**, com a mensagem pronta no WhatsApp.
- **Preços**: quanto a empresa paga no m² de cada vidro (cor × espessura), no metro de cada perfil de alumínio (por cor: trilho superior, trilho inferior, capa, perfil U de 8 e de 10 mm, cadeirinha, mão amiga, perfil de transpasse, corrimão...) e em cada ferragem, com o tubo de silicone. Mais a margem e o valor da instalação. Os botões **Novo perfil** e **Nova ferragem** criam itens novos (os criados dá para apagar).
- **Ajustes**: atualização do aplicativo, os **aparelhos da empresa** (os mesmos dados no computador e nos celulares), as **cópias de segurança**, a página do cliente, dados da empresa, arredondamento da temperadora, área mínima, desconto à vista, parcelas, validade, o prazo do lembrete de manutenção e, em **Modelos**, as folgas de cada modelo e o botão **Alumínio e ferragens**: que perfis (de que medida sai o comprimento, quanto somar, quantos) e que ferragens o modelo leva, com um exemplo na hora. Vale para os orçamentos e para os projetos.

> ⚠️ Os preços que vêm no app são **exemplos**. Antes de usar com clientes, cadastre os valores reais na aba **Preços**.
> As folgas e transpasses dos modelos também são valores iniciais: confira com o kit que vocês usam (aba **Ajustes**).

Modelos já prontos: janela de correr 2 e 4 folhas, box frontal, box de canto, porta de correr 2 e 4 folhas, porta pivotante, porta de abrir, vidro fixo, guarda-corpo e peça avulsa.
Como cada conta é feita: [docs/regras-de-calculo.md](docs/regras-de-calculo.md). Como a agenda funciona: [docs/agenda.md](docs/agenda.md). O link do cliente: [docs/acompanhamento.md](docs/acompanhamento.md). Vários aparelhos e cópias de segurança: [docs/aparelhos.md](docs/aparelhos.md).

### Projetos: como montar

1. Aba **Projetos > Novo**. Em cima do desenho, digite a largura e a altura do vão e escolha a espessura do vidro.
2. A lista da esquerda tem três abas: **Peças**, **Alumínio** e **Ferragens**. Arraste uma peça para dentro do vão (ou clique nela para pôr no fim); uma barra laranja mostra onde ela vai entrar. Arraste uma peça do desenho para mudar de lugar.
3. Clique numa peça do desenho para mudar a largura (vazio = divide sozinho), o número de folhas, o lado da folha que corre ou do pivô e onde o trilho de cima fica preso (teto, vidro da bandeira, tubo 5 × 5 ou só nas pontas). O **transpasse** entre as folhas muda deslizando a barra, e o desenho acompanha.
4. Clique na bandeira para escolher a **junção com as peças de baixo**: perfil U (como sempre), **ferragens** (conectores de vidro; escolha a ferragem e quantas por vidro, ou deixe no automático) ou **tubo 5 × 5**, que também dá para arrastar da lista até embaixo da bandeira.
5. **Alumínio**: arraste até a beirada de uma peça ou para **entre dois vidros** (a mão amiga do Light Holder vai aí). Um balão diz onde vai cair antes de soltar; depois ele aparece como A1, A2... Clique nele para mudar o alumínio, o lugar, o ajuste (ex.: −10 mm) ou **tirar**.
6. **Ferragens**: arraste o puxador, a fechadura, o conector... até o lugar no vidro. O balão mostra a que distância das beiradas está; depois ela aparece como F1, F2... Clique nela para digitar a medida exata ou **tirar**. As automáticas aparecem apagadas: arraste para o lugar certo, ou tire pela lixeira no painel da peça. No cartão **Alumínio e ferragens** dá para escolher **Só os que eu colocar**.
7. No cartão **Fixação**, escolha **parafusos, silicone ou nada** embaixo e nas laterais: cada linha mostra quanto segura e se passa. Mais abaixo, diga onde os parafusos entram (concreto, tijolo maciço, tijolo furado, madeira, metalon ou forro) e veja o resultado: parafusos (P1, P2...) e verificações em verde, laranja ou vermelho. Clique numa verificação para ver a conta.
8. **Mais estruturas**: nas abas em cima do desenho, **Nova estrutura** põe outro vão no mesmo projeto (o menu ⋮ renomeia, duplica ou exclui a estrutura escolhida).
9. No cartão **Alumínio e ferragens**, escolha **Lista de medidas** (compra em kit ou já cortado) ou **Otimizar o corte em barras**: aí a prancha diz quantas barras comprar de cada perfil e como cortar cada uma, **juntando os pedaços de todas as estruturas** (barra de 6 m e 4 mm de serra, dá para mudar).
10. **Prancha (PDF)**: no computador salva em `Documentos/Goiano Vidros/Pranchas` e abre; no celular abre o compartilhar (WhatsApp, e-mail).
11. **Orçamento**: escolha o alumínio em **kit** (os metros de cada pedaço) ou em **barra** (as barras inteiras do plano de corte, divididas entre as estruturas) e se tem instalação. O orçamento abre pronto para mandar ao cliente.

Tudo é salvo sozinho. O botão **Desfazer** (a seta curva lá em cima, ao lado de Prancha) volta a última mudança.

> ⚠️ Os números do projeto (carga de cada bucha, silicone, vento, flecha) são **valores de referência** para conferência na vidraçaria, não um cálculo de engenheiro. Dá para trocar em **Parâmetros do cálculo**. Confira sempre o catálogo do kit, das buchas e dos perfis.

### Agenda: como usar

**Pelo orçamento** (projeto > orçamento > aprovou? > agenda):

1. Monte o projeto e toque em **Orçamento**, ou faça o orçamento direto na aba **Orçamentos**.
2. Quando o cliente responder, abra o orçamento e, em **O cliente aprovou?**, toque em **Aprovado**. O aplicativo pergunta se quer marcar na agenda.
3. O serviço entra na agenda com o cliente, o endereço e os itens, na fase **Pedir o vidro**. Escolha o dia e a hora, ou deixe sem dia até combinar.

**Avulso**: na aba **Agenda**, toque no dia e em **Marcar**. Serve para medição, manutenção ou qualquer serviço sem orçamento.

**Mudar a fase**: no cartão do serviço, o botão com a seta passa para a próxima fase, e tocar no nome colorido da fase mostra todas. Tocou errado? O aviso embaixo tem o botão **Desfazer**. Ao mandar para a têmpera, o aplicativo pergunta o número do pedido e quando o vidro fica pronto.

No calendário, a bolinha cheia é um serviço marcado (com a cor da fase) e a vazada é o dia em que o vidro deve ficar pronto. Em **Fases** aparecem todos os serviços separados por fase, com busca. Tocar no serviço abre os detalhes, e dali dá para avisar o cliente pelo WhatsApp e abrir o orçamento e o projeto. Quando a instalação é concluída, o orçamento também fica como **Concluído**.

**Manutenção a cada 12 meses**: o número vermelho em cima da aba **Agenda** é quantos clientes está na hora de avisar. Em **Agenda > Manutenção**, toque em **Mandar mensagem**: o WhatsApp abre com o texto pronto (o nome, o que foi instalado e quando) e é só enviar. Quando o cliente responder, toque em **Marcar visita**. Para os clientes de antes do aplicativo, use **Anotar instalação antiga**. O prazo muda em **Ajustes**. As regras: [docs/agenda.md](docs/agenda.md#manutenção-das-instalações).

**Link para o cliente acompanhar**: abra o serviço e, no cartão **Link para o cliente acompanhar**, toque em **Mandar pelo WhatsApp**. O cliente abre no celular dele e vê a fase, o dia e as etapas. Quando você muda a fase na agenda, a página dele muda sozinha. Preços, endereço e observações não aparecem. Antes da primeira vez, [ligue os aparelhos](docs/aparelhos.md#ligar-os-aparelhos), em **Ajustes**.

### Os mesmos dados no computador e no celular

Em **Ajustes > Aparelhos da empresa**, ligue o primeiro aparelho (**Este é o primeiro**). Depois, nos outros, toque em **Já tem outro ligado** e digite o código de 8 números que o primeiro mostra em **Ligar outro aparelho**. Daí em diante, orçamentos, projetos, agenda, preços e ajustes ficam iguais em todos, sozinhos. Sem internet dá para trabalhar do mesmo jeito: ele junta tudo quando ela voltar.

Excluiu ou mudou alguma coisa sem querer? Em **Ajustes > Cópias de segurança**, dá para trazer de volta por 30 dias. O passo a passo, o que fazer se perder um aparelho e quem vê os dados: [docs/aparelhos.md](docs/aparelhos.md).

## Estrutura

```
src/
  main.py              entrada do aplicativo
  motor/               motor de cálculo (sem dependências)
    estrutura/         projeto estrutural: vão, peças, parafusos, prancha
    pdf.py             gerador de PDF próprio (sem dependências)
  aplicativo/          telas do aplicativo (Flet)
  assets/icon.png      ícone do aplicativo
instalador/            instalador do Windows (NSIS)
pagina_acompanhamento/ página do cliente e cópia dos dados (Cloudflare Worker), com os testes dela
site_clientes/         site: programa que monta as páginas, dados da empresa e fotos
tests/                 testes automáticos (pytest)
docs/                  regras de cálculo, agenda, link do cliente, aparelhos e site
```

## Ramos no GitHub

| Ramo | O que recebe |
|---|---|
| `aplicativo` | As mudanças do aplicativo, das contas e da página na internet |
| `site` | As mudanças do site dos clientes |
| `main` | As duas partes juntas, depois de testadas |

Assim, uma parte entra no `main` sem esperar a outra. Depois de cada junção, os dois ramos recebem o `main`, e a próxima mudança começa do projeto inteiro.

## Instalação (uma vez)

Precisa do **Python 3.11 ou mais novo**. Na pasta do projeto:

```bash
python -m venv .venv
```

Ative o ambiente. No Windows:

```bash
.venv\Scripts\activate
```

No Linux ou Mac:

```bash
source .venv/bin/activate
```

Depois instale tudo:

```bash
pip install -e ".[site,dev]" "flet[all]==1.1.4"
```

## Rodar o aplicativo

No computador, numa janela:

```bash
flet run src/main.py
```

No navegador:

```bash
flet run --web src/main.py
```

Para testar no celular Android sem gerar o APK: o comando abaixo mostra um QR code. Com o celular na mesma rede Wi-Fi do computador, leia o QR code e siga as instruções na tela.

```bash
flet run --android src/main.py
```

### Gerar o APK no próprio computador

```bash
flet build apk
```

Na primeira vez o comando baixa sozinho o Flutter, o Java e o Android SDK (demora e ocupa alguns GB). O APK fica em `build/apk`. Passe para o celular e instale.

### APK para Android (gerado pelo GitHub)

O GitHub também gera o APK sozinho a cada envio que mexe no aplicativo (workflow **APK Android**, na aba **Actions**), testa num celular Android simulado e guarda o arquivo em **Artifacts**. Quando uma versão é publicada em **Releases**, o APK é anexado a ela, se a chave de assinatura estiver cadastrada.

Para instalar no celular: baixe o `GoianoVidros-<versão>.apk` no próprio celular e abra o arquivo. Na primeira vez, o Android pede para permitir "instalar apps desconhecidos" para o navegador ou o gerenciador de arquivos: permita e volte.

**Chave de assinatura (uma vez só):** o Android só instala uma versão nova por cima da antiga se as duas tiverem a mesma assinatura. A chave fica nos segredos do repositório (**Settings > Secrets and variables > Actions > New repository secret**):

| Nome do segredo | Conteúdo |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | o arquivo da chave (`.jks`) em base64 |
| `ANDROID_KEYSTORE_PASSWORD` | a senha da chave |

Sem esses segredos, o APK sai com o nome terminando em `-TESTE`. Ele serve para experimentar, mas as versões seguintes não instalam por cima dele: é preciso desinstalar antes, e os dados do celular se perdem (menos se ele estiver [ligado a outro aparelho](docs/aparelhos.md) ou se você guardar uma cópia fora dele antes). Guarde uma cópia da chave e da senha num lugar seguro, fora do GitHub (o repositório é público). Sem elas, não dá mais para atualizar o aplicativo nos celulares.

**Verificação de desenvolvedor do Android:** desde 30 de setembro de 2026, no Brasil, o Google exige que os aplicativos de celulares Android certificados sejam registrados por um desenvolvedor verificado. Pelas páginas do Google, a exigência começou pelos apps baixados de lojas (Play Store, Galaxy Store...) e ainda não vale para APK instalado direto, mas isso deve mudar ([perguntas frequentes](https://developer.android.com/developer-verification/guides/faq)). Se o celular disser que o app é de um "desenvolvedor não verificado", há dois caminhos:

- no celular: ligar o "fluxo avançado" (opções do desenvolvedor, reiniciar e esperar 24 horas, uma vez só). Se ele for desligado, as atualizações do app falham;
- de uma vez para todos os celulares: registrar a empresa no [Android Developer Console](https://developer.android.com/developer-verification/guides/android-developer-console) (taxa de US$ 25, número D-U-N-S gratuito que pode levar até 28 dias, site verificado e documentos da empresa) e registrar o pacote `br.com.goianovidros.goiano_vidros` com a impressão digital SHA-256 da chave de assinatura (está no `LEIA-ME.txt` da chave).

### Instalador para Windows (.exe)

O GitHub gera o instalador sozinho, numa máquina Windows, a cada envio que mexe no aplicativo (workflow **Instalador Windows**, na aba **Actions**). Para baixar:

1. Na aba **Actions** do repositório, clique na execução mais recente de **Instalador Windows** que terminou com sucesso.
2. No fim da página, em **Artifacts**, baixe `GoianoVidros-Instalador-<versão>`. Vem um .zip com o instalador dentro.
3. Abra o `GoianoVidros-Instalador-<versão>.exe`. Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e depois em **Executar assim mesmo** (o instalador ainda não tem assinatura digital).

Para ter um link direto de download, publique uma versão em **Releases** (**Draft a new release**, com a tag `v` + a versão do `pyproject.toml`, por exemplo `v0.2.0`): o instalador é anexado sozinho em uns 10 minutos.

O instalador não pede senha de administrador, cria o atalho no menu Iniciar e, se a pessoa quiser, na área de trabalho. Os arquivos do instalador ficam na pasta `instalador/`.

### Atualizar o aplicativo (botão no próprio aplicativo)

Em **Ajustes > Atualização do aplicativo > Procurar atualização**, o aplicativo pergunta ao GitHub qual é a última versão publicada em **Releases**. No Windows, se houver uma mais nova, ele baixa o instalador, fecha, instala e abre de novo sozinho; os orçamentos, a agenda e os preços continuam. No celular, o botão abre a página para baixar o APK novo. Ao abrir, o aplicativo do Windows também procura sozinho e mostra um aviso (e um ícone amarelo na barra de cima) quando há versão nova.

Para soltar uma versão nova para todo mundo:

1. Mudar a versão em dois lugares iguais: `version` no `pyproject.toml` e `VERSAO` em `src/aplicativo/versao.py` (um teste confere), e juntar no `main`.
2. Abrir o formulário da versão, que já vem preenchido por este link: [versão 0.9.0](https://github.com/igoroliveira6867-rgb/GOIANO_VIDROS/releases/new?tag=v0.9.0&target=main&title=Goiano%20Vidros%200.9.0). Para outra versão, troque o número nos dois lugares do endereço (ou use **Releases > Draft a new release**, com a tag `v` + a versão, no `main`).
3. Enquanto a [chave de assinatura](#apk-para-android-gerado-pelo-github) não estiver nos segredos do GitHub, anexar o `GoianoVidros-<versão>.apk` assinado na caixa **Attach binaries**. Sem ele, os celulares não têm o que baixar.
4. Clicar em **Publish release**. O botão de atualização passa a encontrar a versão nova na hora, e o instalador do Windows aparece anexado sozinho uns 10 minutos depois (o APK também, se a chave estiver nos segredos).

Também dá para instalar a versão nova por cima da antiga, baixando o instalador pela página.

### Onde ficam os dados

Os preços, ajustes, orçamentos, projetos e a agenda ficam salvos no próprio aparelho: no celular, dentro do aplicativo; no Windows, na pasta de dados do usuário (`%APPDATA%\Goiano Vidros`), separada do programa, então atualizar não apaga nada. Rodando com `flet run`, ficam em `~/.goiano_vidros` (ou na pasta da variável `GOIANO_DADOS`).

Vão para a internet só se você quiser: com os [aparelhos ligados](docs/aparelhos.md), fica uma cópia de tudo na página da empresa, que só os aparelhos ligados abrem; e o cliente que recebe um link vê [a página do serviço dele](docs/acompanhamento.md#o-que-o-cliente-vê).

## O site

São páginas prontas, montadas por um programa em Python com os dados de `site_clientes/empresa.toml` e os produtos do catálogo. Para ver como está ficando:

```bash
python -m site_clientes.gerar --previa
```

```bash
python -m http.server --directory site_clientes/previa
```

Abra http://127.0.0.1:8000. Como mudar os dados, pôr fotos (com a marca d'água) e publicar: [docs/site.md](docs/site.md).

## Testes

```bash
pytest
```

O formulário do site e a página na internet têm testes à parte (precisa do Node.js):

```bash
node --test site_clientes/testes/site.test.mjs
```

```bash
cd pagina_acompanhamento
```

```bash
npm ci
```

```bash
npm test
```

Todos também rodam sozinhos no GitHub a cada envio (aba **Actions**).

## Próximos passos (ideias)

- Orçamento em PDF com a logo (o gerador de PDF já existe, `src/motor/pdf.py`).
- Projeto: mais modelos (box, guarda-corpo, porta de abrir).
- Ligar a agenda com o site da Blindex, para a fase mudar sozinha ([o que já está pronto](docs/agenda.md#para-ligar-com-o-site-da-têmpera-blindex)).
- Fotos e medidas da obra dentro do orçamento.
- Logo oficial no app e no site (o nome no site foi desenhado a partir da placa da loja).
