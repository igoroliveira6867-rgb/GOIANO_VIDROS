# Agenda

Como a aba **Agenda** funciona por dentro: as fases, a ligação com o orçamento, os avisos e o que já está pronto para ligar com o site da têmpera (Blindex). As regras ficam em `src/motor/agenda.py`.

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
