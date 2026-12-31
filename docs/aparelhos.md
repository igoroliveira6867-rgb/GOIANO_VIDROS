# Aparelhos da empresa e cópias de segurança

Os orçamentos, os projetos, a agenda, os preços e os ajustes ficam protegidos de dois jeitos. Os dois estão na aba **Ajustes**:

- **Aparelhos da empresa**: o computador e os celulares ficam com os mesmos dados, sempre em dia. Se um deles quebrar, está tudo nos outros.
- **Cópias de segurança**: cada aparelho guarda sozinho como estava antes. Serve para trazer de volta o que alguém excluiu ou mudou sem querer.

## Ligar os aparelhos

Todos precisam da mesma versão do aplicativo: a 0.9.0, ou uma mais nova.

### O primeiro

1. Escolha o aparelho que tem os dados mais certos. Mas, se algum já usa o [link do cliente](acompanhamento.md) (em **Ajustes > Página do cliente** aparece **Ligada**), o primeiro tem que ser ele: a página da empresa só aceita a chave dele.
2. Nesse aparelho, abra **Ajustes > Aparelhos da empresa** e toque em **Este é o primeiro**. O endereço da página já vem escrito: toque em **Ligar**.
3. Aparece o **código de recuperação**. Copie e guarde fora dos aparelhos (impresso, por exemplo). Se todos se perderem, é com ele que os dados voltam.

> ⚠️ Quem tem o código de recuperação vê e muda tudo. Guarde só para você e não mande para ninguém.

### Os outros

1. No aparelho que já está ligado, abra **Ajustes** e toque em **Ligar outro aparelho**. Ele mostra um código de 8 números, que vale por 10 minutos e para um aparelho só.
2. No outro, abra **Ajustes > Aparelhos da empresa**, toque em **Já tem outro ligado** e digite o código.

O que o aparelho novo já tinha não se perde: os orçamentos, os projetos e os serviços dele se juntam aos dos outros. Se dois orçamentos tiverem o mesmo número, um deles ganha outro, e a busca acha pelos dois números. Se os preços, os ajustes ou os dados da empresa forem diferentes, o aplicativo pergunta quais ficam.

## No dia a dia

- **O que você salva vai na hora** para a página da empresa na internet. Os outros aparelhos, com o aplicativo aberto, procuram novidades a cada 15 segundos (ou de minuto em minuto, se ninguém está mexendo). Quando o aplicativo abre, ele procura logo.
- **Sem internet**, dá para trabalhar normalmente. Aparece uma nuvem cortada na barra de cima e, quando a internet volta, ele manda e recebe sozinho.
- **Duas pessoas no mesmo orçamento**: se uma mudou o desconto e a outra o endereço, ficam as duas mudanças. Se as duas mudaram a mesma coisa antes de um aparelho saber do outro, fica a que foi salva por último, e o aplicativo mostra o que ficou e o que saiu.
- **Excluir** em um aparelho exclui em todos. Só não exclui se alguém mudou aquilo enquanto isso.
- Com uma janelinha aberta, o aplicativo espera ela fechar para mostrar as novidades.
- O **link do cliente** é o mesmo em todos: qualquer um manda, e qualquer um atualiza a página dele.

## Ao atualizar o aplicativo

Atualize **todos** os aparelhos. Às vezes a versão nova guarda coisas que a antiga não conhece, como o lembrete de manutenção, que chegou na 0.9.0. O aparelho que ficou na antiga avisa **Outro aparelho já usa uma versão mais nova do aplicativo** e para de trocar os dados com os outros. Dá para continuar trabalhando nele, e nada se perde: quando ele for atualizado, tudo se junta.

## Perdi um aparelho

Em outro aparelho ligado, toque em **Perdi um aparelho > Trocar a chave**. O perdido não recebe nem muda mais nada. O que já estava nele continua lá, por isso use senha na tela dos celulares e do computador. Faça o mesmo quando sair da empresa alguém que tem o aplicativo no celular.

Os outros aparelhos precisam ser ligados de novo, com um código. Nada se perde neles. Guarde também o código de recuperação novo: o antigo não vale mais.

**Vai vender ou dar um aparelho?** Toque em **Desligar** nele mesmo. No celular, desinstale o aplicativo. No Windows, desinstalar não apaga os dados: apague também a pasta `%APPDATA%\Goiano Vidros`.

**Perdeu todos?** Num aparelho novo, abra **Ajustes > Aparelhos da empresa > Já tem outro ligado > Usar o código de recuperação** e cole o código. Volta tudo. Se ninguém guardou o código, ainda dá, pela conta da empresa no Cloudflare: [como fazer](acompanhamento.md#sem-nenhum-aparelho-e-sem-o-código-de-recuperação).

## Cópias de segurança

O aplicativo guarda sozinho, em cada aparelho, como estava tudo:

| Quando ele guarda | Por quanto tempo fica |
|---|---|
| Antes de uma mudança, se já faz uma hora da última cópia | 1 dia |
| A primeira de cada dia | 30 dias |
| Antes de excluir, de ligar aos outros aparelhos ou de trazer de volta | 30 dias |
| A primeira de cada mês | 1 ano |

### Trazer de volta

1. Em **Ajustes > Cópias de segurança**, toque em **Ver as cópias** e escolha uma de antes do erro.
2. O aplicativo mostra só o que está diferente de agora: o que não está mais aqui e o que mudou. Marque o que deve voltar.
3. Toque em **Trazer de volta**. O resto não muda. Se os aparelhos estão ligados, volta em todos.

O serviço que volta para a agenda precisa de um link novo para o cliente.

### Guardar uma fora daqui

As cópias ficam no próprio aparelho: se ele quebrar, vão junto. Com outro aparelho ligado, isso não é problema. Sem outro, toque de vez em quando em **Guardar fora daqui** e escolha o Google Drive, um pen drive ou a pasta Downloads. O arquivo se chama `Goiano Vidros` e a data.

Para usar, toque em **Abrir uma de fora** e escolha o arquivo. Funciona também num aparelho novo: aí tudo já vem marcado para voltar.

> ⚠️ Esse arquivo tem os preços de custo e os dados dos clientes: não mande para ninguém de fora da empresa.

## Quem vê os dados

- Quem está com um dos aparelhos ligados.
- Quem entra na conta da empresa no Cloudflare. Ligue a verificação em duas etapas nela.

Os dados vão pela internet com criptografia e ficam [criptografados nos servidores do Cloudflare](https://developers.cloudflare.com/durable-objects/reference/data-security/), que guarda a chave dessa criptografia (não é de ponta a ponta, como a do WhatsApp). Hoje eles ficam nos Estados Unidos: esse serviço do Cloudflare [ainda não funciona na América do Sul](https://developers.cloudflare.com/durable-objects/reference/data-location/).

No Android, se o backup do Google estiver ligado, [o próprio celular guarda os dados do aplicativo](https://developer.android.com/identity/data/autobackup) na conta Google do dono dele, com criptografia. Num celular novo com essa conta, o aplicativo pode abrir já ligado, com os dados do último backup, e aí busca o resto sozinho. Não conte com isso no lugar das cópias de segurança: acima de 25 MB, o Google para de guardar.

O cliente não vê nada disso, só [a página do serviço dele](acompanhamento.md#o-que-o-cliente-vê).

**Mudou de ideia?** Em **Desligar > Quero apagar tudo da internet**, somem a cópia dos dados e as páginas dos clientes. Cada aparelho fica com o que já tem.

## Por dentro

Cada aparelho continua com os arquivos dele, e a cópia da empresa fica na [página na internet](acompanhamento.md#por-dentro). Ninguém fala direto com outro aparelho.

- Cada registro (um orçamento, um serviço, a tabela de preços...) tem um `id`. O aparelho manda só os que mudaram e diz até que versão da cópia já recebeu.
- A página só aceita de quem está em dia. Se outro mudou alguma coisa antes, ela devolve o que mudou; o aparelho junta com o dele e manda de novo.
- Para juntar, o aparelho compara os dois lados com a **base**: como o registro estava na última vez em que os dois ficaram iguais. É assim que ele sabe quem mudou cada campo. As regras estão em `src/aplicativo/sincronia.py`.
- A página guarda cada registro como um texto e não abre: um campo novo não exige publicar ela de novo. Mas exige aumentar `VERSAO_DOS_DADOS` em `sincronia.py`, porque um aplicativo antigo apagaria o campo que não conhece. Com o número maior, a página recusa os antigos até eles serem atualizados. Um teste confere.
- As cópias de segurança são arquivos `.zip` na pasta `copias`, dentro da [pasta de dados](../README.md#onde-ficam-os-dados), sem a chave da página e sem os links dos clientes. As regras estão em `src/aplicativo/copias_guardadas.py`.

### Testar com dois aparelhos no mesmo computador

Deixe a página [rodando no computador](acompanhamento.md#testar-no-computador). Depois abra o aplicativo duas vezes, em dois terminais, cada um com a sua pasta de dados:

```bash
GOIANO_DADOS=/tmp/aparelho-a flet run src/main.py
```

```bash
GOIANO_DADOS=/tmp/aparelho-b flet run src/main.py
```

No Windows, rode antes `set GOIANO_DADOS=C:\teste\aparelho-a` (e `aparelho-b` no outro terminal), e depois só `flet run src/main.py`.

Ligue o primeiro no endereço `http://localhost:8787`. O código para ligar o segundo sai com o endereço junto.
