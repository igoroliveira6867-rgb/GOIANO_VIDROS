# Agenda

Como a aba **Agenda** funciona por dentro: as fases, a ligação com o orçamento, os avisos, o lembrete de manutenção e o que já está pronto para ligar com o site da têmpera (Blindex). As regras ficam em `src/motor/agenda.py`, e as da manutenção, em `src/motor/manutencao.py`.

## De onde vem um serviço

- **Avulso**: botão **Marcar** da aba Agenda. Não precisa de orçamento.
- **Pelo orçamento**: em **O cliente aprovou?**, no orçamento, a pessoa toca em **Aprovado** e o aplicativo pergunta se quer marcar na agenda. O serviço já vem com o cliente, o endereço, os itens, o número do orçamento e o projeto de onde ele saiu.

O serviço que vem do orçamento é uma **Instalação**, ou uma **Entrega** se nenhum item tem instalação. Ele começa em **Pedir o vidro** e sem dia: o dia pode ser combinado depois.

## Fases

| Fase | Chave gravada | Quer dizer |
|---|---|---|
| Agendado | `agendado` | Marcado na agenda |
| Pedir o vidro | `pedir_vidro` | Conferir as medidas e mandar o pedido |
| Na têmpera | `na_tempera` | Pedido feito, vidro em produção |
| Pronto para retirar | `pronto_retirar` | Buscar o vidro na têmpera |
| Pronto para instalar | `pronto_instalar` | O vidro já está na loja |
| Concluído | `concluido` | Serviço feito |
| Cancelado | `cancelado` | Não vai mais ser feito (dá para reabrir) |

Dá para ir para qualquer fase, para a frente ou para trás. Medição e manutenção vão direto de Agendado para Concluído; se a manutenção precisar de vidro, o botão **Vai precisar de vidro** põe o serviço no caminho da têmpera.

Cada mudança de fase fica no **histórico** do serviço, com o dia, a hora e quem mudou.

Com os [aparelhos ligados](aparelhos.md), a agenda é a mesma no computador e nos celulares.

## O que a agenda muda no orçamento

- Todas as instalações e entregas do orçamento concluídas: o orçamento vira **Concluído**.
- Uma delas voltou a ficar em andamento: o orçamento volta para **Aprovado**.
- Serviço cancelado não conta. Medição e manutenção não mudam o orçamento.
- Mudar o nome, o telefone ou o endereço do cliente no orçamento muda também na agenda, menos o que foi escrito direto na agenda.
- Excluir o orçamento não apaga o serviço da agenda.

## Avisos

O serviço mostra um aviso em laranja quando:

- o dia marcado já passou e ele não foi concluído;
- a previsão da têmpera já passou e ele continua em Na têmpera;
- o vidro só fica pronto depois do dia marcado;
- falta um dia (ou é hoje) e o vidro ainda não ficou pronto.

Os dois primeiros contam em **atrasados**, em cima do calendário.

## Manutenção das instalações

Doze meses depois de uma instalação, o aplicativo lembra de avisar o cliente que está na hora da manutenção. O prazo é o que o [manual da Blindex](https://www.pilkington.com/-/media/pilkington/site-content/brazil/manual-de-conservac%CC%A7a%CC%83o---2022-%281%29.pdf) pede para o box, com base na norma NBR 14207. Dá para mudar em **Ajustes > Manutenção das instalações** (0 desliga).

### Quando ele lembra

- A conta começa no dia da **Instalação** concluída: o dia marcado ou, se ela foi concluída antes dele (ou não tinha dia), o da conclusão. Entrega não conta, porque não foi a empresa que instalou.
- É um lembrete para cada **cliente e endereço**. Quem tem duas instalações na mesma casa recebe uma mensagem só, com tudo o que foi instalado. O aplicativo reconhece o cliente pelo telefone ou, se não tiver, pelo nome.
- A conta recomeça a cada manutenção concluída e a cada aviso. Quem foi avisado e não respondeu só aparece de novo depois de mais 12 meses.
- Com a manutenção já marcada na agenda, não precisa avisar. Se ela for cancelada, o lembrete volta.

### Onde ele aparece

- No **número vermelho** em cima da aba Agenda, que é quantos clientes falta avisar, e numa linha em cima do calendário. O lembrete é dentro do aplicativo: ele não toca nem aparece na tela do celular com o aplicativo fechado.
- Em **Agenda > Manutenção**, em três partes: **Para avisar**, **Avisados** (nos últimos 30 dias, esperando a resposta) e **Próximos**.
- Na instalação concluída, no cartão **Manutenção**. A chave **Lembrar a cada 12 meses** desliga o lembrete daquela instalação.

### A mensagem

**Mandar mensagem** abre o WhatsApp na conversa do cliente, com a mensagem já escrita: o nome dele, há quanto tempo foi a instalação, o que foi instalado e o endereço. Falta só tocar em enviar, porque o WhatsApp comum não deixa um programa enviar sozinho. Dá para mudar o texto antes de mandar. O modelo fica em `texto_manutencao`, em `src/motor/textos.py`.

O aplicativo anota que o cliente foi avisado assim que o WhatsApp abre. Desistiu de mandar? Toque em **Desfazer**, ou no ⋮ do cliente e em **Ainda não avisei**. Falou por telefone ou na loja? ⋮ > **Já falei com o cliente**.

Quando ele responder, **Marcar visita** abre a manutenção já preenchida: é só escolher o dia.

### Clientes de antes do aplicativo

Em **Agenda > Manutenção**, **Anotar instalação antiga** pergunta o ano, o mês e o dia, e depois o que foi instalado e para quem. Se já passou do prazo, o cliente aparece na hora em **Para avisar**.

## Link para o cliente

Cada serviço pode ter um link que o cliente abre para ver o andamento, sempre em dia com a agenda. O que ele vê, como ligar e o que não vai para a internet: [acompanhamento.md](acompanhamento.md).

Uma fase nova na agenda precisa também do nome e do texto que o cliente vai ler (`FASES_DO_CLIENTE`, em `src/motor/acompanhamento.py`); um teste confere.

## Para ligar com o site da têmpera (Blindex)

**Isto ainda não está feito.** Hoje a pessoa muda a fase à mão. O que já está pronto para a ligação:

- as **chaves** das fases (tabela acima) não mudam, mesmo que o nome na tela mude;
- o serviço guarda o **número do pedido** na têmpera (`pedido_tempera`) e a **previsão** (`previsao_tempera`);
- o histórico guarda quem mudou a fase: `manual` para uma pessoa, ou o nome que a integração usar (aparece ao lado da data, na tela do serviço).

Primeiro é preciso saber **como a Blindex (ou a têmpera) entrega essa informação**: pergunte se existe uma API ou um arquivo com os pedidos. Numa busca em dezembro de 2026 não apareceu nenhuma API pública. Se só houver o site com login, pergunte se é permitido um programa entrar nele.

Com a informação na mão, a ligação é procurar o serviço pelo número do pedido e mudar a fase:

```python
from aplicativo.armazenamento import Armazenamento

dados = Armazenamento()
for servico in dados.listar_servicos():
    if servico.pedido_tempera == "PED-4410" and servico.fase == "na_tempera":
        servico.mudar_fase("pronto_retirar", origem="blindex")
        dados.salvar_servico(servico)
        dados.acertar_orcamento(servico.orcamento)
```

A senha do site da têmpera não pode ficar no código: este repositório é público.
