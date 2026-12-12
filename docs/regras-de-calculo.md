# Regras de cálculo

Como o motor (`src/motor`) chega no preço de um orçamento. Todas as medidas são em **milímetros** e todo dinheiro é calculado com centavos exatos.

## 1. Medidas de corte de cada peça

O vidro temperado não pode ser cortado depois da têmpera, então cada modelo calcula a **medida de corte** de cada folha a partir da medida do vão. Essas são as medidas que vão no **pedido para a temperadora**.

Os valores abaixo são **iniciais**. Cada kit e cada fornecedor tem os seus: ajuste no app em **Ajustes > Medidas dos modelos**.

| Modelo | Peças de vidro | Alumínio | Ferragens |
|---|---|---|---|
| Janela de correr 2 folhas | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = vão − 15 (fixa) / − 35 (móvel) | trilho superior e inferior (2 × largura), perfil U nas laterais (2 × altura) | 2 roldanas, 1 fecho |
| Janela de correr 4 folhas | 2 fixas + 2 móveis. Largura = (vão + 2 × transpasse) ÷ 4. Alturas como a de 2 folhas | igual à de 2 folhas | 4 roldanas, 1 fecho |
| Box frontal de correr | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = altura do box (fixa) / − 15 (móvel) | trilho superior, perfil U nas paredes e na base da fixa | 2 roldanas, 1 puxador |
| Box de canto (em L) | 2 fixas + 2 móveis, uma de cada em cada lado | trilho nos dois lados, perfil U nas paredes e nas bases das fixas | 4 roldanas, 2 puxadores |
| Porta de correr 2 folhas | 1 fixa + 1 móvel. Largura = (vão + transpasse) ÷ 2. Altura = vão − 15 (fixa) / − 30 (móvel) | trilho superior, perfil U na base e na lateral da fixa | 2 roldanas, fechadura, puxador, guia de piso |
| Porta de correr 4 folhas | 2 fixas + 2 móveis. Largura = (vão + 2 × transpasse) ÷ 4 | igual, em dobro nas fixas | 4 roldanas, fechadura, 2 puxadores, 2 guias |
| Porta pivotante | 1 folha. Largura = vão − 10. Altura = vão − 15 | — | kit pivô, fechadura, puxador |
| Porta de abrir | 1 folha, mesmas folgas da pivotante | — | 2 dobradiças, fechadura, puxador |
| Vidro fixo | 1 peça. Vão − 10 na largura e na altura | perfil U em volta (perímetro) | — |
| Guarda-corpo | Painéis iguais, com no máximo 1200 mm cada, 15 mm entre eles e 10 mm de folga em cada ponta | perfil U de base e corrimão (comprimento total) | — |
| Peça avulsa | 1 peça na medida digitada | — | — |

O **transpasse** (quanto uma folha passa por cima da outra) começa em 50 mm. As medidas de corte são arredondadas **para baixo**, ao milímetro.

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
| Trilho | 2,40 m × R$ 38 | R$ 91,20 |
| Perfil U | 2,00 m × R$ 14 | R$ 28,00 |
| Ferragens | 2 roldanas × R$ 18 + 1 fecho × R$ 25 | R$ 61,00 |
| Materiais | | R$ 362,20 |
| Margem 60% | | R$ 217,32 |
| Instalação | 1,30 m² × R$ 60 = R$ 78, abaixo do mínimo de R$ 80 | R$ 80,00 |
| **Preço** | | **R$ 659,52** |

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
