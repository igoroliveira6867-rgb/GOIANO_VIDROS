# Goiano Vidros

Sistema da **Goiano Vidros**, vidraçaria que trabalha com **vidro temperado**. Tudo em Python.

| Parte | Para quem | O que faz |
|---|---|---|
| **Aplicativo** (`src/aplicativo`), no celular e no computador | Equipe da empresa | Calcula o orçamento na hora (m² de vidro, alumínio, ferragens, instalação), salva orçamentos, manda para o cliente no WhatsApp, gera o pedido para a temperadora, monta projetos (estruturas) com prancha em PDF e tem a agenda dos serviços |
| **Site** (`site_clientes`) | Clientes | Mostra os serviços e recebe pedidos de orçamento direto no WhatsApp da empresa |
| **Motor de cálculo** (`src/motor`) | Usado pelos dois | Todas as contas, em Python puro e com testes |

## O aplicativo

Seis abas:

- **Calcular**: escolhe o modelo (janela, box, porta...), digita as medidas do vão em mm e o preço aparece na hora, com as medidas de corte de cada folha e a composição do preço.
- **Orçamentos**: orçamentos salvos com cliente, itens, desconto, deslocamento e situação (em aberto, aprovado...). Botões para **enviar ao cliente pelo WhatsApp**, **compartilhar** e gerar o **pedido de vidro para a temperadora**. O **balanço** mostra custo, margem e lucro estimado (uso interno). Em **O cliente aprovou?**, o orçamento aprovado vai para a agenda.
- **Projetos**: monta as estruturas da obra arrastando as peças para o vão (Light Holder, porta de correr 2 e 4 folhas, porta pivotante, janela 2 e 4 folhas, vidro fixo e bandeira). Um projeto pode ter **várias estruturas** (sala, cozinha, box...). Mostra na hora os vidros com a medida de corte, **quantos parafusos vão no trilho de cima, nas laterais e no piso**, e confere se aguenta (peso das folhas, vento/empurrão, parede ou teto, flecha do trilho e do tubo 5 × 5). A bandeira junta com as peças de baixo por **perfil U**, **ferragens** (conectores de vidro) ou **tubo 5 × 5**. Dá para **arrastar alumínios** até a beirada das peças para mostrar onde vão (além dos automáticos). O botão **Prancha (PDF)** gera a prancha com o desenho em escala, cotas, lista de corte, parafusos, a memória de cálculo e o plano de corte do projeto todo; o botão **Orçamento** gera o orçamento com um item por estrutura, com o alumínio em **kit** ou em **barra**. Feito para o computador (a janela abre maximizada), mas funciona no celular.
- **Agenda**: calendário dos serviços (instalação, medição, manutenção, entrega) e a fase de cada um: agendado, pedir o vidro, na têmpera, pronto para retirar, pronto para instalar e concluído. O serviço entra avulso ou pelo orçamento aprovado. Avisa o que atrasou, o que está sem dia e quando o vidro não fica pronto a tempo.
- **Preços**: quanto a empresa paga no m² de cada vidro (cor × espessura), no metro de cada perfil de alumínio (por cor: trilho superior, trilho inferior, capa, perfil U, cadeirinha, mão amiga, perfil de transpasse, corrimão) e em cada ferragem. Mais a margem e o valor da instalação. Os botões **Novo perfil** e **Nova ferragem** criam itens novos (os criados dá para apagar).
- **Ajustes**: dados da empresa, arredondamento da temperadora, área mínima, desconto à vista, parcelas, validade e, em **Modelos**, as folgas de cada modelo e o botão **Alumínio e ferragens**: que perfis (de que medida sai o comprimento, quanto somar, quantos) e que ferragens o modelo leva, com um exemplo na hora. Vale para os orçamentos e para os projetos.

> ⚠️ Os preços que vêm no app são **exemplos**. Antes de usar com clientes, cadastre os valores reais na aba **Preços**.
> As folgas e transpasses dos modelos também são valores iniciais: confira com o kit que vocês usam (aba **Ajustes**).

Modelos já prontos: janela de correr 2 e 4 folhas, box frontal, box de canto, porta de correr 2 e 4 folhas, porta pivotante, porta de abrir, vidro fixo, guarda-corpo e peça avulsa.
Como cada conta é feita: [docs/regras-de-calculo.md](docs/regras-de-calculo.md). Como a agenda funciona: [docs/agenda.md](docs/agenda.md).

### Projetos: como montar

1. Aba **Projetos > Novo**. Em cima do desenho, digite a largura e a altura do vão e escolha a espessura do vidro.
2. Arraste uma peça da lista da esquerda para dentro do vão (ou clique nela para pôr no fim). Soltando na metade esquerda ou direita de uma peça, a nova entra antes ou depois. Arraste uma peça do desenho para mudar de lugar.
3. Clique numa peça do desenho para mudar a largura (vazio = divide sozinho), o número de folhas, o lado da folha que corre ou do pivô, o **transpasse** entre as folhas (portas e janelas de correr e Light Holder; vazio = o do modelo) e onde o trilho de cima fica preso (teto, vidro da bandeira, tubo 5 × 5 ou só nas pontas).
4. Clique na bandeira para escolher a **junção com as peças de baixo**: perfil U (como sempre), **ferragens** (conectores de vidro; escolha a ferragem e quantas por vidro, ou deixe no automático) ou **tubo 5 × 5** entre a bandeira e as peças.
5. **Alumínio arrastado**: na lista da esquerda, embaixo das peças, arraste um alumínio (tubo 5 × 5, perfil U...) até a beirada de uma peça ou da bandeira. A beirada fica roxa antes de soltar; depois ele aparece no desenho como A1, A2... No painel da peça dá para mudar o lado, o ajuste (ex.: −10 mm) ou tirar. Os perfis automáticos continuam; no cartão **Alumínio** dá para escolher **Só os que eu arrastar**.
6. À direita, escolha onde os parafusos entram (concreto, tijolo maciço, tijolo furado, madeira, metalon ou forro) e veja o resultado: parafusos (P1, P2...) e verificações em verde, laranja ou vermelho. Clique numa verificação para ver a conta.
7. **Mais estruturas**: nas abas em cima do desenho, **Nova estrutura** põe outro vão no mesmo projeto (o menu ⋮ renomeia, duplica ou exclui a estrutura escolhida).
8. No cartão **Alumínio**, escolha **Lista de medidas** (compra em kit ou já cortado) ou **Otimizar o corte em barras**: aí a prancha diz quantas barras comprar de cada perfil e como cortar cada uma, **juntando os pedaços de todas as estruturas** (barra de 6 m e 4 mm de serra, dá para mudar).
9. **Prancha (PDF)**: no computador salva em `Documentos/Goiano Vidros/Pranchas` e abre; no celular abre o compartilhar (WhatsApp, e-mail).
10. **Orçamento**: escolha o alumínio em **kit** (os metros de cada pedaço) ou em **barra** (as barras inteiras do plano de corte, divididas entre as estruturas) e se tem instalação. O orçamento abre pronto para mandar ao cliente.

Tudo é salvo sozinho. O botão **Desfazer** (a seta curva lá em cima, ao lado de Prancha) volta a última mudança.

> ⚠️ Os números do projeto (carga de cada bucha, vento, flecha) são **valores de referência** para conferência na vidraçaria, não um cálculo de engenheiro. Dá para trocar em **Parâmetros do cálculo**. Confira sempre o catálogo do kit, das buchas e dos perfis.

### Agenda: como usar

**Pelo orçamento** (projeto > orçamento > aprovou? > agenda):

1. Monte o projeto e toque em **Orçamento**, ou faça o orçamento direto na aba **Orçamentos**.
2. Quando o cliente responder, abra o orçamento e, em **O cliente aprovou?**, toque em **Aprovado**. O aplicativo pergunta se quer marcar na agenda.
3. O serviço entra na agenda com o cliente, o endereço e os itens, na fase **Pedir o vidro**. Escolha o dia e a hora, ou deixe sem dia até combinar.

**Avulso**: na aba **Agenda**, toque no dia e em **Marcar**. Serve para medição, manutenção ou qualquer serviço sem orçamento.

**Mudar a fase**: no cartão do serviço, o botão com a seta passa para a próxima fase, e tocar no nome colorido da fase mostra todas. Tocou errado? O aviso embaixo tem o botão **Desfazer**. Ao mandar para a têmpera, o aplicativo pergunta o número do pedido e quando o vidro fica pronto.

No calendário, a bolinha cheia é um serviço marcado (com a cor da fase) e a vazada é o dia em que o vidro deve ficar pronto. Em **Fases** aparecem todos os serviços separados por fase, com busca. Tocar no serviço abre os detalhes, e dali dá para avisar o cliente pelo WhatsApp e abrir o orçamento e o projeto. Quando a instalação é concluída, o orçamento também fica como **Concluído**.

A agenda fica salva em cada aparelho: o que for marcado no computador ainda não aparece no celular.

## Estrutura

```
src/
  main.py              entrada do aplicativo
  motor/               motor de cálculo (sem dependências)
    estrutura/         projeto estrutural: vão, peças, parafusos, prancha
    pdf.py             gerador de PDF próprio (sem dependências)
  aplicativo/          telas do aplicativo (Flet)
  assets/icon.png      ícone do aplicativo
instalador/           instalador do Windows (NSIS)
site_clientes/         site (FastAPI + HTML/CSS)
tests/                 testes automáticos (pytest)
docs/                  regras de cálculo e da agenda
```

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

O GitHub também gera o APK sozinho a cada envio que mexe no aplicativo (workflow **APK Android**, na aba **Actions**), testa num celular Android simulado e guarda o arquivo em **Artifacts**. Quando uma versão é publicada em **Releases**, o APK é anexado a ela.

Para instalar no celular: baixe o `GoianoVidros-<versão>.apk` no próprio celular e abra o arquivo. Na primeira vez, o Android pede para permitir "instalar apps desconhecidos" para o navegador ou o gerenciador de arquivos: permita e volte.

**Chave de assinatura (uma vez só):** o Android só instala uma versão nova por cima da antiga se as duas tiverem a mesma assinatura. A chave fica nos segredos do repositório (**Settings > Secrets and variables > Actions > New repository secret**):

| Nome do segredo | Conteúdo |
|---|---|
| `ANDROID_KEYSTORE_BASE64` | o arquivo da chave (`.jks`) em base64 |
| `ANDROID_KEYSTORE_PASSWORD` | a senha da chave |

Sem esses segredos, o APK sai com o nome terminando em `-TESTE`. Ele serve para experimentar, mas as versões seguintes não instalam por cima dele: é preciso desinstalar antes, e os dados do celular se perdem. Guarde uma cópia da chave e da senha num lugar seguro, fora do GitHub (o repositório é público). Sem elas, não dá mais para atualizar o aplicativo nos celulares.

**Verificação de desenvolvedor do Android:** desde 30 de setembro de 2026, no Brasil, o Google exige que os aplicativos de celulares Android certificados sejam registrados por um desenvolvedor verificado. Pelas páginas do Google, a exigência começou pelos apps baixados de lojas (Play Store, Galaxy Store...) e ainda não vale para APK instalado direto, mas isso deve mudar ([perguntas frequentes](https://developer.android.com/developer-verification/guides/faq)). Se o celular disser que o app é de um "desenvolvedor não verificado", há dois caminhos:

- no celular: ligar o "fluxo avançado" (opções do desenvolvedor, reiniciar e esperar 24 horas, uma vez só). Se ele for desligado, as atualizações do app falham;
- de uma vez para todos os celulares: registrar a empresa no [Android Developer Console](https://developer.android.com/developer-verification/guides/android-developer-console) (taxa de US$ 25, número D-U-N-S gratuito que pode levar até 28 dias, site verificado e documentos da empresa) e registrar o pacote `br.com.goianovidros.goiano_vidros` com a impressão digital SHA-256 da chave de assinatura (está no `LEIA-ME.txt` da chave).

### Instalador para Windows (.exe)

O GitHub gera o instalador sozinho, numa máquina Windows, a cada envio que mexe no aplicativo (workflow **Instalador Windows**, na aba **Actions**). Para baixar:

1. Na aba **Actions** do repositório, clique na execução mais recente de **Instalador Windows** que terminou com sucesso.
2. No fim da página, em **Artifacts**, baixe `GoianoVidros-Instalador-<versão>`. Vem um .zip com o instalador dentro.
3. Abra o `GoianoVidros-Instalador-<versão>.exe`. Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações** e depois em **Executar assim mesmo** (o instalador ainda não tem assinatura digital).

Para ter um link direto de download, publique uma versão em **Releases** (**Draft a new release**, com a tag `v` + a versão do `pyproject.toml`, por exemplo `v0.2.0`): o instalador é anexado sozinho em uns 20 minutos.

O instalador não pede senha de administrador, cria o atalho no menu Iniciar e, se a pessoa quiser, na área de trabalho. Os arquivos do instalador ficam na pasta `instalador/`.

### Atualizar o aplicativo (botão no próprio aplicativo)

Em **Ajustes > Atualização do aplicativo > Procurar atualização**, o aplicativo pergunta ao GitHub qual é a última versão publicada em **Releases**. No Windows, se houver uma mais nova, ele baixa o instalador, fecha, instala e abre de novo sozinho; os orçamentos, a agenda e os preços continuam. No celular, o botão abre a página para baixar o APK novo. Ao abrir, o aplicativo do Windows também procura sozinho e mostra um aviso (e um ícone amarelo na barra de cima) quando há versão nova.

Para soltar uma versão nova para todo mundo:

1. Mudar a versão em dois lugares iguais: `version` no `pyproject.toml` e `VERSAO` em `src/aplicativo/versao.py` (um teste confere), e juntar no `main`.
2. Em **Releases > Draft a new release**, criar a tag `v` + a versão (ex.: `v0.2.0`) no `main` e clicar em **Publish release**.
3. Uns 20 minutos depois o instalador (e o APK, se a chave estiver nos segredos) aparece anexado, e o botão de atualização passa a encontrar a versão nova.

Também dá para instalar a versão nova por cima da antiga, baixando o instalador pela página.

### Onde ficam os dados

Os preços, ajustes, orçamentos, projetos e a agenda ficam salvos no próprio aparelho: no celular, dentro do aplicativo; no Windows, na pasta de dados do usuário (AppData), separada do programa, então atualizar não apaga nada. Rodando com `flet run`, ficam em `~/.goiano_vidros` (ou na pasta da variável `GOIANO_DADOS`).

## Rodar o site

```bash
uvicorn site_clientes.main:app --reload
```

Abra http://127.0.0.1:8000. Os dados da empresa vêm de variáveis de ambiente, assim não é preciso mexer no código para publicar:

| Variável | Exemplo |
|---|---|
| `GOIANO_WHATSAPP` | `(62) 90000-0000` (para onde vão os pedidos do site) |
| `GOIANO_TELEFONE` | `(62) 3000-0000` |
| `GOIANO_ENDERECO` | `Rua ..., nº ...` |
| `GOIANO_CIDADE` | `Cidade - GO` |
| `GOIANO_INSTAGRAM` | `@goianovidros` |
| `GOIANO_NOME` | `Goiano Vidros` (padrão) |

Sem `GOIANO_WHATSAPP` (nem telefone), o formulário não tem para onde mandar o pedido.

## Testes

```bash
pytest
```

Os testes também rodam sozinhos no GitHub a cada envio (aba **Actions**).

## Próximos passos (ideias)

- Orçamento em PDF com a logo (o gerador de PDF já existe, `src/motor/pdf.py`).
- Projeto: mais modelos (box, guarda-corpo, porta de abrir).
- Ligar a agenda com o site da Blindex, para a fase mudar sozinha ([o que já está pronto](docs/agenda.md#para-ligar-com-o-site-da-têmpera-blindex)).
- Backup (exportar e importar) e os mesmos dados em mais de um aparelho: a agenda do computador aparecer no celular.
- Fotos e medidas da obra dentro do orçamento.
- Galeria de trabalhos no site e publicação do site num domínio próprio.
- Logo oficial no app e no site.
