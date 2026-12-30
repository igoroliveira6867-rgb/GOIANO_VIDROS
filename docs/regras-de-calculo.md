# Regras de cálculo

Como o motor (`src/motor`) chega no preço de um orçamento. Todas as medidas são em **milímetros** e todo dinheiro é calculado com centavos exatos.

## 1. Medidas de corte de cada peça

O vidro temperado não pode ser cortado depois da têmpera, então cada modelo calcula a **medida de corte** de cada folha a partir da medida do vão. Essas são as medidas que vão no **pedido para a temperadora**.

Os valores abaixo são **iniciais**. Cada kit e cada fornecedor tem os seus: as folgas mudam em **Ajustes > Modelos** e o alumínio e as ferragens de cada modelo no botão **Alumínio e ferragens** do mesmo lugar (veja a seção 1.1).

| Modelo | Peças de vidro | Alumínio (padrão) | Ferragens (padrão) |
|---|---|---|---|
| Janela de correr 2 folhas | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = vão − 15 (fixa) / − 35 (móvel) | trilho superior, trilho inferior e capa (largura do vão); perfil U nas laterais (2 × altura); perfil de transpasse (altura da folha móvel) | 2 roldanas por folha móvel, 1 fecho |
| Janela de correr 4 folhas | 2 fixas + 2 móveis. Largura = (vão + 2 × transpasse) ÷ 4. Alturas como a de 2 folhas | igual à de 2 folhas (transpasse em cada móvel) + cadeirinha onde as móveis fecham no meio | 2 roldanas por folha móvel, 1 fecho |
| Box frontal de correr | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = altura do box (fixa) / − 15 (móvel) | trilho superior; perfil U nas paredes (2 × altura) e na base da fixa | 2 roldanas e 1 puxador por folha móvel |
| Box de canto (em L) | 2 fixas + 2 móveis, uma de cada em cada lado | trilho superior nos dois lados; perfil U nas paredes e nas bases das fixas | 2 roldanas e 1 puxador por folha móvel |
| Porta de correr 2 folhas | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = vão − 15 (fixa) / − 30 (móvel) | trilho superior e capa; perfil U na base e na lateral de cada fixa; perfil de transpasse em cada móvel; **perfil U de 10 mm onde a porta fecha** | por folha móvel: 2 roldanas, 1 puxador, 1 guia de piso; 1 fechadura |
| Porta de correr 4 folhas | 2 fixas + 2 móveis. Largura = (vão + 2 × transpasse) ÷ 4 | igual à de 2 folhas, com a cadeirinha onde as móveis fecham no meio (no lugar do perfil U de 10 mm) | igual à de 2 folhas |
| Porta pivotante | 1 folha. Largura = vão − 10. Altura = vão − 15 | — | kit pivô, fechadura, puxador |
| Porta de abrir | 1 folha, mesmas folgas da pivotante | — | 2 dobradiças, fechadura, puxador |
| Vidro fixo | 1 peça. Vão − 10 na largura e na altura | perfil U em volta (2 × largura + 2 × altura) | — |
| Guarda-corpo | Painéis iguais, com no máximo 1200 mm cada, 15 mm entre eles e 10 mm de folga em cada ponta | perfil U de base e corrimão (comprimento total) | — |
| Peça avulsa | 1 peça na medida digitada | — | — |

O **transpasse** (quanto uma folha passa por cima da outra) começa em 50 mm. As medidas de corte são arredondadas **para baixo**, ao milímetro.

**Perfil U de 8 mm e de 10 mm** (o "PU" da vidraçaria). Onde a tabela diz só "perfil U", vai o de 8 mm. São duas regras:

- **Onde a porta fecha** vai o de **10 mm**, mesmo com vidro de 8: a folha precisa de folga para entrar, e o perfil tampa o vão que fica em cima e embaixo da fechadura.
- **Vidro de 10 mm ou mais** não entra no perfil de 8: todos viram o de 10 mm sozinhos.

### 1.1 Composição: alumínio e ferragens de cada modelo

Cada linha de **perfil** diz:

- **qual perfil** (os da aba Preços: trilho superior, trilho inferior, capa do trilho, perfil U de 8 e de 10 mm, cadeirinha, mão amiga, perfil de transpasse, corrimão e os que a empresa criar);
- **de que medida sai o comprimento**: largura ou altura do vão, largura da folha, altura da folha fixa ou da móvel, lado 2 (box de canto) ou uma medida fixa;
- **quanto somar** em mm (negativo para descontar). Ex.: capa = largura do vão − 20;
- **quantas** e **como conta**: no total, por folha, por folha móvel ou por folha fixa.

Cada linha de **ferragem** diz qual ferragem, quantas e como conta. Linhas que dão zero (ex.: "por folha móvel" num vidro fixo) não aparecem.

Os padrões da tabela acima são um ponto de partida: a **mão amiga** está cadastrada, mas nenhum modelo usa ainda (nos projetos ela é arrastada para entre os vidros, seção 6.7). A composição vale para os orçamentos e para os projetos (a pivotante, as portas e janelas de correr do kit e o vidro fixo usam a do modelo; o Light Holder e a bandeira têm perfis próprios).

## 2. Área cobrada

A temperadora cobra cada peça com a largura e a altura **arredondadas para cima** num múltiplo fixo e com uma **área mínima** por peça:

- arredondamento padrão: **50 mm** (de 5 em 5 cm). Ex.: 625 × 985 mm é cobrada como 650 × 1000 mm = 0,65 m²;
- área mínima padrão: **0,25 m²** por peça.

As duas regras são ajustáveis em **Ajustes > Cobrança e pagamento** (arredondamento 0 = sem arredondar).

## 3. Preço de um item

```
Vidro       = área cobrada × R$/m² (cor e espessura)
Alumínio    = metros de cada perfil × R$/m (cor do alumínio)
Ferragens   = quantidade × R$/unidade
Materiais   = vidro + alumínio + ferragens          (custo para a empresa)
Margem      = materiais × margem %
Instalação  = área cobrada × R$/m², com valor mínimo por unidade (pode ser desligada no item)
Preço       = materiais + margem + instalação
```

A quantidade do item multiplica tudo. O valor mínimo da instalação vale para cada unidade.

### Exemplo (preços de exemplo do app)

Janela de correr 2 folhas, vão 1200 × 1000 mm, vidro incolor 8 mm, alumínio branco:

| | Conta | Valor |
|---|---|---|
| Vidro | 2 folhas de 650 × 1000 = 1,30 m² × R$ 140 | R$ 182,00 |
| Trilho superior | 1,20 m × R$ 38 | R$ 45,60 |
| Trilho inferior | 1,20 m × R$ 34 | R$ 40,80 |
| Capa do trilho | 1,20 m × R$ 12 | R$ 14,40 |
| Perfil U 8 mm | 2 × 1,00 m × R$ 14 | R$ 28,00 |
| Perfil de transpasse | 0,965 m (altura da folha móvel) × R$ 20 | R$ 19,30 |
| Ferragens | 2 roldanas × R$ 18 + 1 fecho × R$ 25 | R$ 61,00 |
| Materiais | | R$ 391,10 |
| Margem 60% | | R$ 234,66 |
| Instalação | 1,30 m² × R$ 60 = R$ 78, abaixo do mínimo de R$ 80 | R$ 80,00 |
| **Preço** | | **R$ 705,76** |

## 4. Totais do orçamento

```
Subtotal  = soma dos itens
Desconto  = subtotal × desconto %
Total     = subtotal − desconto + deslocamento
À vista   = total − desconto à vista % (padrão 5%)
Parcelado = total ÷ número de parcelas sem juros (padrão 10x)
```

## 5. Balanço (uso interno)

- **Custo dos materiais**: o que a empresa paga em vidro, alumínio e ferragens.
- **Lucro bruto estimado** = total − custo dos materiais − deslocamento. Inclui o valor da instalação e ainda não desconta impostos, comissões e despesas fixas.

## 6. Projeto estrutural (aba Projetos)

Como o app monta a estrutura e conta os parafusos (`src/motor/estrutura`).

Um **projeto** é a obra (cliente, local, observações) e tem uma ou mais **estruturas**: cada vão da obra (a sala, a cozinha, o box...), escolhido nas abas em cima do desenho. Cada estrutura tem o vão, o vidro, as paredes e as peças dela; o plano de corte do alumínio e o orçamento são do projeto todo. Os projetos salvos antes desta versão (uma estrutura só) abrem como um projeto com a "Estrutura 1".

> ⚠️ Os números desta seção são **valores de referência** para uma conferência rápida na vidraçaria, **não um cálculo de engenheiro**. Confira sempre o catálogo do kit, da bucha e do perfil. Todos podem ser trocados em cada projeto, em **Parâmetros do cálculo** (cada um tem um limite: um número digitado errado, como 0,4 ou 40 num espaçamento em milímetros, é recusado com um aviso).

### 6.1 Medidas e vidros

- **Vão**: largura × altura, de parede a parede e do piso ao teto. Com bandeira, as portas e janelas ficam com a altura do vão menos a altura da bandeira.
- **Largura de cada peça**: a que foi digitada. As que ficam em branco dividem o que sobra em partes iguais, sem ficar menor que o mínimo de cada tipo:

  | Peça | Largura mínima |
  |---|---|
  | Light Holder | 600 mm |
  | Porta de correr 2 folhas | 600 mm |
  | Porta de correr 4 folhas | 1200 mm |
  | Porta pivotante | 500 mm |
  | Janela 2 folhas | 500 mm |
  | Janela 4 folhas | 1000 mm |
  | Vidro fixo | 200 mm |

- **Medida de corte**: portas, janelas, pivotante e vidro fixo usam as mesmas folgas do orçamento (seção 1, **Ajustes > Modelos**). O vidro fixo pode ser dividido em vários vidros, com 3 mm entre eles.
- **Transpasse por peça**: nas portas e janelas de correr e no Light Holder dá para escolher o transpasse de cada peça, deslizando a barra (0 a 200 mm) ou digitando a medida exata (0 a 500 mm). Em branco vale o do modelo (50 mm, ou o de **Ajustes > Modelos**). O desenho mostra a faixa em que um vidro passa por cima do outro, no tamanho certo.
- **Light Holder**: folha = (largura + (folhas − 1) × transpasse) ÷ folhas, transpasse de 50 mm se a peça não disser outro; altura = altura − 70 mm. Todas as folhas correm, sem furos no vidro (vidro preso no leito, 8 mm).
- **Bandeira**: 10 mm de folga na largura e na altura e 3 mm entre os vidros. Começa com um vidro em cima de cada peça; dá para escolher um número fixo de vidros iguais.
- **Junção da bandeira com as peças de baixo** (no painel da bandeira):

  | Junção | O que muda |
  |---|---|
  | **Perfil U** (como sempre) | O vidro fixo de baixo e a bandeira encaixam num perfil U de junção. |
  | **Ferragens** | Conectores de vidro prendem cada vidro fixo de baixo na bandeira, sem perfil entre eles. Quantos: **2 até 1 m de vidro e mais 1 a cada metro** (arredondar para cima(largura ÷ 1000) + 1), ou o número escolhido por vidro. A ferragem é uma das cadastradas em Preços (começa com "Conector de vidro"). Um conector arrastado para a junção fica no lugar do automático mais perto. |
  | **Tubo 5 × 5** | Um tubo de alumínio 50 × 50 × 1,5 mm de parede a parede, entre a bandeira e as peças de baixo. A bandeira fica em cima dele (o vidro fica 50 mm mais baixo, com um perfil U de baixo em cima do tubo); o perfil U de cima dos vidros fixos e o trilho das portas são parafusados no tubo. Precisa de bandeira com pelo menos 200 mm. **Arrastar o tubo 5 × 5 até embaixo da bandeira** é a mesma coisa que escolher esta junção; tirar o tubo volta para a de antes. |
- **Peso do vidro** = área (m²) × espessura (mm) × 2,5 kg. Vidro 8 mm = 20 kg/m².

### 6.2 Onde os parafusos entram

Carga de trabalho de **cada parafuso** (já é o valor recomendado, sem o fator de segurança):

| Onde | Parafuso considerado | Até |
|---|---|---|
| Concreto (laje, viga, verga) | bucha 8 + parafuso 4,8 × 50 | 80 kgf |
| Tijolo maciço ou bloco de concreto | bucha 8 + parafuso 4,8 × 50 | 50 kgf |
| Tijolo furado ou bloco cerâmico | bucha 8 longa + parafuso 4,8 × 60 | 20 kgf |
| Madeira maciça | parafuso para madeira 4,8 × 50 | 40 kgf |
| Metalon ou estrutura de aço | parafuso autobrocante 4,8 × 19 | 40 kgf |
| Forro de gesso, drywall ou PVC | bucha basculante | 8 kgf, **não segura peso** (só guia) |
| Piso (quando a escolha é parafuso, seção 6.5) | bucha 6 + parafuso 4,2 × 40 | 50 kgf |
| Vidro da bandeira | parafuso passante com bucha de nylon | 100 kgf |

Começa com concreto em cima e tijolo maciço nas laterais; troque no painel **Vão e paredes**.

### 6.3 Quantos parafusos

**Primeiro pelo espaçamento.** O primeiro parafuso fica a 5 cm da ponta do trilho (10 cm nos perfis das laterais) e os outros, iguais, sem passar do espaçamento máximo: **40 cm em cima, 50 cm nas laterais e 50 cm no piso** (no piso e nas laterais, quando a escolha é parafuso: seção 6.5).

```
quantidade  = arredondar para cima((comprimento − 2 × borda) ÷ espaçamento máximo) + 1   (no mínimo 2)
espaçamento = (comprimento − 2 × borda) ÷ (quantidade − 1)
```

Trilho de 2000 mm: (2000 − 100) ÷ 400 = 4,75 → 5 + 1 = **6 parafusos a cada 38 cm**.

**Depois pela carga.** Cada parafuso recebe:

- **Peso** (só portas e janelas de correr do kit, com as folhas penduradas): cada folha móvel fica em 2 roldanas, a 10 cm das bordas, com metade do peso em cada. O app testa a folha em várias posições, de fechada a aberta, e pega o pior caso de cada parafuso. A carga de cada roldana se divide entre os dois parafusos vizinhos, conforme a distância, e soma o peso do próprio trilho. No **Light Holder** as folhas correm no trilho de baixo: em cima o trilho só guia.
- **Vento e empurrão**: 30 kgf/m² no vidro (use 60 ou mais em fachada alta). O trilho de cima segura metade da altura das folhas.

```
força no parafuso = √(peso² + vento²)
passa se          força × 1,5 (fator de segurança) ≤ carga do parafuso (tabela 6.2)
```

Se não passar, o app põe mais parafusos, um de cada vez, até passar, com no mínimo 15 cm entre eles. Se nem assim passar, fica **NÃO PASSA** com a sugestão (bucha 10, chumbador, bucha química ou travessa). Folha pendurada em forro nunca passa.

**Exemplo.** Porta de correr 2 folhas, vão 2000 × 2100, vidro 8 mm, trilho no concreto: a folha móvel tem 1025 × 2070 = 42,4 kg. O parafuso mais carregado recebe 21,4 kgf de peso e 11,9 kgf de vento, juntos 24,4 kgf; × 1,5 = 36,7 kgf, abaixo de 80 kgf. Ficam os **6 parafusos a cada 38 cm** do espaçamento. Em tijolo furado (20 kgf) não passa nem a cada 15 cm.

### 6.4 Onde o trilho de cima fica preso

| Opção | Como confere |
|---|---|
| **Teto** (laje, viga) | Parafusos no teto, como em 6.3. É a escolha automática sem bandeira. |
| **Vidro da bandeira** | O vidro da bandeira trabalha como viga e leva o peso para as paredes. Confere a flecha e a tensão no vidro (até 40 N/mm²). O trilho entra com parafusos passantes a cada 40 cm (furos na beirada de baixo da bandeira). É a escolha automática com bandeira. |
| **Só nas pontas** (vão livre) | O próprio perfil do trilho vence o vão. Confere a flecha e a tensão no alumínio (até 70 N/mm²) com o perfil escolhido em **Vão e paredes** (trilho do kit ou tubos de 50 × 30 a 100 × 50). |
| **Tubo 5 × 5** | Com a junção da bandeira em tubo, o trilho é parafusado no tubo (parafuso autobrocante 4,2 × 16, até 30 kgf cada), pelo espaçamento e pela carga como em 6.3. É a escolha automática quando a bandeira tem tubo. |

- **Flecha** (quanto o trilho desce no meio) até o vão ÷ 500, e nunca mais que 4 mm. Acima de 80% disso fica **Atenção**.
- **Pontas**: se a ponta encosta na parede, os parafusos dela seguram a reação (todas as folhas daquele lado): quantidade = arredondar para cima(1,5 × reação ÷ carga do parafuso), no mínimo 2. Mais de 6 numa ponta não passa: use cantoneira com chumbador. Com bandeira, essa carga vai para os parafusos das laterais da bandeira. Se a ponta fica em cima da peça vizinha, aparece **Atenção** para conferir a junção (perfil H, travessa ou coluna).

### 6.5 Embaixo, nas laterais e outros parafusos

**Embaixo e nas laterais, você escolhe como prender** (cartão **Fixação** do projeto, uma escolha para embaixo e outra para as laterais):

| Escolha | O que é | Começa em |
|---|---|---|
| **Parafusos** | Perfil parafusado no piso ou na parede, no máximo a cada 50 cm | laterais |
| **Silicone** | Perfil só colado, com um cordão de 8 mm em todo o comprimento | embaixo |
| **Nada** | Perfil solto | — |

Embaixo é o perfil U do vidro fixo e da folha fixa, o trilho de baixo das janelas e o trilho de 7 mm do Light Holder. A porta pivotante não entra: o pivô de baixo é chumbado.

O aplicativo faz **a conta dos três jeitos**, para ver se aguenta com e sem parafuso. Nesses lugares o peso do vidro fica no piso (com calço), então o que empurra é o vento e as pessoas:

```
força no perfil = 30 kgf/m² × metade do vidro × comprimento do perfil
                  (embaixo, metade da altura; na lateral, metade da largura do vidro que encosta na parede)

parafusos    aguenta = carga do parafuso (tabela 6.2) ÷ faixa que cada um segura
silicone  aguenta = 8 mm × comprimento × 0,85 kgf/cm²
nada         aguenta = 0,3 × peso do vidro em cima do perfil (atrito; só embaixo)
```

Tudo já dividido pelo fator de segurança 1,5. O resultado aparece em kgf/m²: quanto vento e empurrão cada jeito segura, para comparar com os **30 kgf/m²** da conta. Lateral **sem nada** fica sempre em **Atenção**: o vidro fica preso só em cima e embaixo, balança mais e passa vento e água.

**Exemplo.** Light Holder de 3000 × 2400, vidro 8 mm. Embaixo o empurrão é 30 × 1,165 × 3,00 = 105 kgf (× 1,5 = 157 kgf):

| Embaixo | Conta | Segura | |
|---|---|---|---|
| Parafusos | 7 a cada 48,3 cm; cada um recebe 16,9 kgf (× 1,5 = 25,3) e aguenta 50 | 59 kgf/m² | OK |
| Silicone | 0,8 cm × 300 cm = 240 cm² × 0,85 = 204 kgf | 39 kgf/m² | OK |
| Nada | 0,3 × 147 kg de vidro = 44 kgf | 8 kgf/m² | NÃO PASSA |

**De onde vêm os números do silicone.** Do boletim do **Siloc Silicone Acético** (ITW, 05/2020), um dos dois que a vidraçaria usa. O outro é o Soudal Multi Uso, também acético: as lojas citam cerca de 1,5 N/mm² (medido de outro jeito), então a conta fica com o do Siloc, o mais fraco dos dois.

- O boletim dá 0,6 MPa (uns 6 kgf/cm²) até rasgar. A conta usa **0,85 kgf/cm²** (1/7) para vento e empurrão, que vêm e passam.
- Para **peso pendurado o tempo todo** usa só **0,04 kgf/cm²**, porque a cola vai escorrendo. É a proporção das fachadas de vidro colado com silicone estrutural (20 psi para o vento e 1 psi para o peso). Por isso o aplicativo nunca deixa peso só na cola: em cima, nas pontas do trilho e do tubo e nas laterais da bandeira que seguram peso, sempre vão parafusos.
- O boletim diz para **não usar em colagem estrutural de vidro**, nem em superfície que oxida (ferro, aço comum). Um distribuidor do multiuso acético da Soudal avisa que ele **não serve para concreto**. Em piso de concreto, fachada alta, guarda-corpo ou lugar com muita gente encostando, use parafusos.
- Entra **1 tubo de 280 ml a cada 3,5 m** de cordão de 8 mm (rendimento do boletim; arredondado para cima em cada estrutura), na lista de ferragens e no orçamento.
- Quem usar um selante de poliuretano (PU) de verdade pode trocar os números pelos da ficha dele.

Os valores mudam em **Parâmetros do cálculo**.

**Outros parafusos:**

- **Perfil U de cima do vidro fixo** (sem bandeira): só o espaçamento de 40 cm. O peso fica no piso.
- **Bandeira**: perfil U de cima a cada 40 cm (só vento). O peso da bandeira que não está em cima de trilho vai metade para cada lateral, somado às pontas dos trilhos presos nela. Nas laterais da bandeira: espaçamento de 50 cm, ou mais se a carga pedir. Se ficarem a menos de 4 cm um do outro, não passa. Com peso pendurado nelas, vão parafusos mesmo que as outras laterais sejam só com silicone; se o peso fica no tubo ou nos trilhos, elas seguem a escolha das laterais.
- **Pivô**: o pivô de baixo segura o peso; o de cima segura uma força para o lado. A placa do pivô de cima leva arredondar para cima(1,5 × força ÷ carga do parafuso) parafusos, no mínimo 2. Com bandeira, o pivô de cima vai na travessa da bandeira.
- **Tubo 5 × 5 da bandeira** (I = 11,4 cm⁴, W = 4,57 cm³, 0,79 kg/m): onde há vidro fixo embaixo, o tubo fica apoiado nele; nos trechos sem vidro fixo embaixo (em cima das portas) ele trabalha como viga entre os apoios. Em cada trecho o app soma o peso do próprio tubo, do trilho, da bandeira em cima e das folhas penduradas, e confere a flecha (até o vão ÷ 500 e no máximo 4 mm) e a tensão no alumínio (até 70 N/mm²), como em 6.4. As **pontas do tubo** vão presas nas paredes (cantoneira): quantidade = arredondar para cima(1,5 × reação ÷ carga do parafuso da parede), no mínimo 2. Com o tubo, o peso da bandeira vai para o tubo, e as laterais da bandeira só seguram o vento.

```
força no pivô de cima = peso da porta × (largura ÷ 2 − 70 mm) ÷ altura
```

### 6.6 Avisos e cores

- **Vermelho (não passa / erro)**: vidro maior que a temperadora faz (2400 × 3600 mm) ou com menos de 100 mm; folha mais pesada que as roldanas aguentam (80 kg por folha no kit, 150 kg no Light Holder); porta pivotante acima de 100 kg; peças que não cabem no vão.
- **Laranja (atenção)**: confira antes de fazer. Light Holder com vidro diferente de 8 mm, pivotante com vidro abaixo de 10 mm ou mais larga que 1,20 m, trilho no limite da flecha, ponta de trilho em cima da peça vizinha, lateral sem nada, puxador colocado na faixa do transpasse (a outra folha pode bater nele).
- **Verde (OK)**: passou em tudo com o fator de segurança.

A **prancha (PDF)** traz, para cada estrutura, o desenho em escala com as cotas (com o transpasse, o tubo, o silicone, o alumínio A1, A2... e as ferragens F1, F2... que a pessoa colocou), a lista de corte dos vidros com a furação, o lugar de cada ferragem no vidro, a tabela de parafusos (P1, P2...), a comparação com e sem parafuso, estas verificações com a conta de cada uma e os parâmetros usados. No fim vêm as coisas do projeto todo: o resumo das estruturas, o plano de corte, as ferragens somadas e as observações.

### 6.7 Alumínio e ferragens: automáticos ou colocados à mão

**Quais perfis.** Cada peça põe os perfis dela sozinha (trilhos, capa, perfil U, transpasse...: a composição do modelo, seção 1.1). Além disso, dá para **arrastar um alumínio** da lista (à esquerda do desenho) até a beirada de uma peça ou da bandeira (em cima, embaixo ou dos lados) ou para **entre dois vidros** (é onde vai a mão amiga do Light Holder): ele entra na lista com a etiqueta **A1, A2...**, com o comprimento da beirada (mais ou menos o **ajuste** digitado), e aparece no desenho e na prancha.

- A mão amiga, a cadeirinha e o perfil de transpasse só vão em pé; trilhos, capa e corrimão, só deitados.
- O mesmo tipo de perfil arrastado para uma beirada que já tem o automático **fica no lugar dele**, não soma: um perfil U de 10 onde o aplicativo pôs um de 8, o trilho e a capa em cima, o perfil de transpasse ou a cadeirinha no encontro das folhas. Num lugar em que o modelo não leva aquele perfil, soma.
- No **Light Holder**, o trilho arrastado já vai com **uma via por folha**, e o leito, com **um pedaço embaixo de cada folha**.

**Quais ferragens.** Também dá para **arrastar uma ferragem** (puxador, fechadura, conector de vidro, dobradiça... e as que a empresa criar) até o lugar dela no vidro. Ela ganha a etiqueta **F1, F2...** e a medida **da beirada do vidro até o meio dela** (de 1 em 1 cm ao soltar; a medida exata se digita clicando nela). Se a medida do vão muda, ela continua à mesma distância da beirada.

- A colocada **fica no lugar da automática** da mesma família mais perto (um puxador da empresa troca o puxador automático). Só o que passa da quantidade automática soma. A guia de piso e a guia de cima do Light Holder são coisas diferentes: uma não troca a outra.
- O conector solto a menos de 8 cm de uma beirada encosta nela, porque ele liga dois vidros.
- O lugar entra na furação do vidro, na lista de corte e na prancha.
- O puxador, a fechadura e o trinco automáticos aparecem apagados, no lugar de costume (na beirada em que a porta fecha). É só um começo: confirme antes de furar.
- Para tirar uma automática de uma peça, use a lixeira no painel da peça (e **Pôr de volta** para voltar atrás).

No cartão **Alumínio e ferragens** há uma escolha para o alumínio e outra para as ferragens:

- **Automático + os que eu colocar** (padrão);
- **Só os que eu colocar**: a lista fica só com os A1, A2... (ou F1, F2...). Os parafusos e as verificações não mudam, e o silicone continua na lista, porque vem da fixação escolhida.

**Como comprar o alumínio** (vale para o projeto todo):

- **Lista de medidas (kit ou já cortado)**: a prancha lista cada perfil com o comprimento e a quantidade. Serve para quem compra em kit ou já cortado.
- **Otimizar o corte em barras**: além da lista, a prancha traz o **plano de corte**: quantas barras comprar de cada perfil e como cortar cada uma. Barra padrão de **6 m** e **4 mm** de serra por corte (os dois mudam no projeto). O plano **junta os pedaços de todas as estruturas do projeto**: a sobra de uma barra cortada para a sala serve para a cozinha. No Light Holder o trilho tem uma via por folha: cada número de vias é um perfil diferente no plano.

Como o plano é feito: os pedaços de cada perfil são ordenados do maior para o menor e cada um vai para a barra em que sobra menos depois do corte; se não cabe em nenhuma, abre uma barra nova. Pedaço maior que a barra aparece num aviso (precisa de emenda ou de barra maior). O **aproveitamento** é o total cortado ÷ (barras × comprimento da barra).

### 6.8 Orçamento a partir do projeto

O botão **Orçamento** do projeto gera um orçamento novo (na aba Orçamentos) com o cliente e o local do projeto e **um item para cada estrutura** que tem vidro. Cada item guarda o que a estrutura leva naquela hora (vidros com a medida de corte, pedaços de alumínio, ferragens e tubos de silicone): mudar o projeto depois não muda o orçamento já feito; para atualizar, gere de novo (vira outro número). Os preços vêm da tabela de Preços, como nos outros itens: vidro pela área cobrada (seção 2), ferragens por unidade, margem e instalação (seção 3).

O alumínio pode ser cobrado de dois jeitos, escolhidos ao gerar:

- **Kit**: os metros de cada pedaço (comprimento × quantidade × vias), como nos outros itens.
- **Barra**: as **barras inteiras** do plano de corte de todas as estruturas juntas (seção 6.7), com a sobra. O valor das barras de cada perfil é dividido entre as estruturas pelo tamanho dos pedaços de cada uma. Pedaço maior que a barra entra pelo tamanho dele.

Exemplo: um tubo 5 × 5 de 3000 mm na sala e um de 1680 mm na cozinha cabem numa barra de 6 m. No kit, a sala paga 3,00 m e a cozinha 1,68 m; na barra, os 6 m são divididos: a sala paga 3,85 m e a cozinha 2,15 m.
