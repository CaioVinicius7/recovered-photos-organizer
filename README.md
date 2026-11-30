# Como organizar as fotos recuperadas (guia completo)

Existem **duas formas de usar esta ferramenta, e as duas continuam
funcionando normalmente** — nenhuma substituiu a outra. A interface gráfica
(`gui_app.py` / o `.exe`) é só uma janela por cima do mesmo script
(`organizar_fotos.py`): as duas usam exatamente a mesma lógica por trás e
chegam no mesmo resultado. Escolha a que for mais conveniente para você:

- **Programa pronto (`.exe`), sem instalar nada** — recomendado para a maioria
  das pessoas. Veja a seção **"Usando o programa pronto (.exe)"** logo abaixo.
- **Script em Python (`organizar_fotos.py`), pela linha de comando** — para
  quem já tem familiaridade com terminal, quer automatizar, ou está num
  sistema que não seja Windows. O restante deste guia, a partir da
  **Parte 1**, explica esse caminho em detalhe, passo a passo, para quem
  **nunca programou**.

Não tem pressa: siga os passos na ordem. Cada um tem um "como saber se deu
certo" para você conferir antes de ir para o próximo.

---

## Usando o programa pronto (.exe)

Este caminho é 100% equivalente ao script por linha de comando (Partes 1 a 5
abaixo) — mesma lógica, mesmo resultado final, só que numa janela em vez do
terminal.

1. Acesse a página **["Releases"](../../releases)** deste repositório no
   GitHub (fica no menu à direita da página principal).
2. Na versão mais recente, baixe o arquivo
   `OrganizadorDeFotosRecuperadas-windows.zip`.
3. **Extraia o `.zip` inteiro** para uma pasta (botão direito → "Extrair
   tudo..."). O programa precisa dos outros arquivos que vêm junto na mesma
   pasta — não copie só o `.exe` sozinho para outro lugar, mova a pasta
   inteira se quiser movê-la.
4. Dentro da pasta extraída, dê **dois cliques** em
   `OrganizadorDeFotosRecuperadas.exe` para abrir o programa. O Windows pode
   mostrar um aviso de segurança ("O Windows protegeu o computador"), porque
   o arquivo não tem uma assinatura digital paga — isso é normal para
   programas pequenos e gratuitos. Clique em **"Mais informações"** e depois
   em **"Executar assim mesmo"**.
5. Na janela que abrir:
   - Clique em **"Procurar..."** para escolher a pasta com as fotos
     recuperadas.
   - Clique em **"Procurar..."** de novo para escolher a pasta de destino
     (onde o resultado vai ser criado).
   - Deixe a opção **"Apenas simular"** marcada na primeira vez, para
     conferir o resultado antes de copiar de verdade.
   - Clique em **"Iniciar"**.
6. Acompanhe o andamento na caixa de texto e na barra de progresso. No final,
   revise o resumo. Se estiver tudo certo, desmarque "Apenas simular" e clique
   em "Iniciar" de novo para copiar os arquivos de fato — o programa vai
   pedir uma confirmação antes de copiar.
7. Use o botão **"Abrir pasta de destino"** para ver o resultado direto no
   Explorador de Arquivos.

A pasta já vem com o Python e o ExifTool embutidos dentro dela — não é
necessário instalar nada a mais. Se quiser entender o que acontece por trás
(a mesma lógica explicada no restante deste guia, só que com uma janela em
vez do terminal), o código-fonte da interface está em `gui_app.py`.

---

## O que esse script faz, em resumo

Você tem uma pasta cheia de fotos recuperadas de um cartão SD (arquivos
`.jpg` e `.cr3`), fora de ordem e espalhadas em várias subpastas. O script:

1. Olha a data e a hora de cada foto (guardada dentro do próprio arquivo).
2. Coloca as fotos em ordem, da mais antiga para a mais recente.
3. Renomeia cada foto para `IMG_0001`, `IMG_0002`, `IMG_0003`... nessa ordem
   (sempre com 4 dígitos).
4. Se uma foto tiver os dois arquivos (`.jpg` e `.cr3`), os dois recebem o
   mesmo número, por exemplo `IMG_0010.JPG` e `IMG_0010.CR3`.
5. Copia tudo (sem apagar os arquivos originais) para a estrutura
   `DCIM/100CANON/`, dentro do destino que você escolher.

Arquivos que não têm informação de data (geralmente fotos corrompidas ou
sobras do processo de recuperação) vão para uma pasta separada chamada
`SEM_METADATA`, para não atrapalhar a numeração.

> **Por que `DCIM/100CANON/` e não só `DCIM/`?** Esse é o padrão (chamado DCF)
> que as câmeras usam para reconhecer fotos num cartão de memória. Seguindo
> essa estrutura, existe uma chance maior de a câmera ler o cartão de volta
> caso você queira colocar as fotos organizadas nele — mas **não há garantia**,
> já que a câmera também usa contadores internos próprios que não conseguimos
> recriar. Se passar de 9.999 fotos, o script cria automaticamente uma nova
> subpasta (`101CANON`, `102CANON`...), do mesmo jeito que a câmera faria.

---

## Antes de começar: separe as pastas

Use **duas pastas diferentes**, para não misturar nada:

- **Pasta de origem:** onde estão as fotos recuperadas bagunçadas (o que já
  existe hoje, por exemplo `D:\rec-cam-card`).
- **Pasta de destino:** uma pasta **nova e vazia**, por exemplo
  `D:\fotos-organizadas`, onde o resultado final vai aparecer.

> ⚠️ Nunca escolha como destino uma pasta que já tem arquivos importantes
> dentro dela. O script cria a subpasta `DCIM` automaticamente; se ela já
> existir e tiver algo dentro, o script para e avisa, para não haver risco de
> sobrescrever nada.

---

## Parte 1 — Instalar o Python

O Python é o programa que executa o script. Essa instalação só precisa ser
feita **uma vez**.

### Windows

1. Abra a **Microsoft Store** (ícone de sacola no menu Iniciar).
2. Na busca, digite **Python 3.13**.
3. Clique no resultado chamado **"Python 3.13"**, do publicador
   **Python Software Foundation**.
4. Clique em **Adquirir** (ou **Instalar**). É gratuito.
5. Aguarde a barra de progresso terminar e o botão mudar para **"Instalado"**.

**Como saber se deu certo:** abra o menu Iniciar, digite `PowerShell` e abra
o **Windows PowerShell**. Na janela preta/azul que abrir, digite o comando
abaixo e aperte Enter:

```
python --version
```

Deve aparecer algo como `Python 3.13.x`. Se aparecer uma mensagem de erro
dizendo que o Python não foi encontrado, feche o PowerShell, abra de novo e
tente outra vez (às vezes é preciso reabrir o terminal depois de instalar).

### macOS

1. Abra o **Terminal** (procure por "Terminal" no Spotlight, com `Cmd + Espaço`).
2. Digite `python3 --version` e aperte Enter.
3. Se aparecer uma versão (ex: `Python 3.11.x`), já está instalado — pule
   para a Parte 2.
4. Se não tiver, o próprio macOS vai oferecer para instalar as "Command Line
   Tools". Aceite e aguarde terminar. Se isso não acontecer, baixe o
   instalador em https://www.python.org/downloads/macos/ e execute-o.

---

## Parte 2 — Preparar a pasta do script

Essa pasta já deve ter dois arquivos, enviados anteriormente:

- `organizar_fotos.py` (o script)
- `LEIAME.md` (um resumo rápido)

Confirme que ela está em um lugar fixo no seu computador, por exemplo
`D:\rec-cam-card\organizador`. **Tudo o que vem a seguir deve ficar dentro
dessa mesma pasta.**

---

## Parte 3 — Instalar o ExifTool

O ExifTool é o programa que lê a data e demais informações escondidas dentro
de cada foto. Sem ele, o script não funciona.

### Windows

1. Acesse o site oficial: **https://exiftool.org**
2. Procure o link **"Windows Executable"** e clique para baixar o arquivo
   `.zip` (tem nome parecido com `exiftool-13.XX_64.zip`).
3. Vá até a pasta **Downloads** pelo Explorador de Arquivos.
4. Clique com o **botão direito** no arquivo `.zip` baixado e escolha
   **Extrair tudo...**
5. Na janela que abrir, clique em **Procurar...** e selecione a pasta do
   script (ex: `D:\rec-cam-card\organizador`).
6. Clique em **Extrair**.

Isso vai criar, dentro da pasta do script, uma subpasta com um nome parecido
com `exiftool-13.64_64`, contendo:
- um arquivo chamado `exiftool(-k).exe`
- uma pasta chamada `exiftool_files`

**Não precisa renomear nada.** O script encontra o ExifTool sozinho, esteja
ele solto na pasta ou dentro dessa subpasta extraída.

**Como saber se deu certo:** a pasta do script deve conter, no mínimo:
```
organizador/
├── organizar_fotos.py
├── LEIAME.md
└── exiftool-13.XX_64/
    ├── exiftool(-k).exe
    └── exiftool_files/
```

### macOS

1. Acesse **https://exiftool.org**.
2. Baixe o **"MacOS Package"** (arquivo `.dmg` ou `.pkg`).
3. Abra o arquivo baixado e siga o instalador clicando em "Continuar" /
   "Instalar" até o fim (pode pedir a senha do seu usuário).

**Como saber se deu certo:** abra o Terminal e digite:
```
exiftool -ver
```
Deve aparecer um número de versão, por exemplo `12.76`.

---

## Parte 4 — Rodar uma simulação (não altera nada)

Esse passo mostra o que o script faria, **sem mexer em nenhum arquivo**. É
sempre o primeiro passo antes de rodar de verdade.

1. Abra o **PowerShell** (Windows) ou o **Terminal** (macOS).
2. Entre na pasta do script. No Windows:
   ```
   cd D:\rec-cam-card\organizador
   ```
   No macOS, ajuste o caminho para onde você salvou a pasta, por exemplo:
   ```
   cd ~/Documents/organizador
   ```
3. Rode o comando abaixo, trocando os caminhos pelos seus:
   ```
   python organizar_fotos.py --source "D:\rec-cam-card" --dest "D:\fotos-organizadas" --dry-run
   ```
   No macOS, troque `python` por `python3`.

4. Aguarde. Dependendo da quantidade de fotos, a leitura pode levar de alguns
   segundos a alguns minutos. O script vai mostrar mensagens como:
   ```
   1/4 Procurando arquivos...
   2/4 Lendo metadados (pode levar alguns minutos)...
   3/4 Verificando duplicatas e pareando JPG + CR3...
   ```

5. No final, aparece um **resumo**, parecido com este:
   ```
   Resumo
     Fotos numeradas: 842 (DCIM/100CANON, de IMG_0001 até IMG_0842 por pasta)
       - pares JPG + CR3 ....... 600
       - só JPG ................ 120
       - só CR3 ................ 122
     Sem metadados (-> SEM_METADATA) .. 15
     Duplicatas ignoradas ...... 8
   ```

6. O script também cria, dentro da pasta de destino, um arquivo chamado
   `simulacao_AAAAMMDD_HHMMSS.csv`. Esse arquivo pode ser aberto no Excel e
   mostra, linha por linha, qual arquivo viraria qual (de onde para onde).

### O que conferir nesse resumo

- O número de **"sem metadados"** está muito alto? Pode ser normal (fotos
  corrompidas na recuperação), mas se parecer alto demais, copie o resumo e
  me envie para eu dar uma olhada antes de continuar.
- Abra o arquivo CSV e veja algumas linhas: os pares `IMG_XXXX.JPG` /
  `IMG_XXXX.CR3` devem ter o mesmo número.

---

## Parte 5 — Rodar de verdade (copia os arquivos)

Só faça essa parte depois de conferir a simulação e achar o resultado certo.

No mesmo terminal, rode o mesmo comando, **sem** o `--dry-run` no final:

```
python organizar_fotos.py --source "D:\rec-cam-card" --dest "D:\fotos-organizadas"
```

O script vai mostrar o mesmo resumo de antes e perguntar:

```
Copiar os arquivos para 'D:\fotos-organizadas'? [s/n]:
```

Digite `s` e aperte Enter para confirmar. Ele vai copiar os arquivos (os
originais continuam intactos na pasta de origem) e, no final, mostrar:

```
Concluído! Relatório: D:\fotos-organizadas\relatorio_AAAAMMDD_HHMMSS.csv
```

**Pronto.** Dentro de `D:\fotos-organizadas` você vai encontrar:

```
fotos-organizadas/
├── DCIM/
│   └── 100CANON/        ← suas fotos organizadas: IMG_0001.JPG, IMG_0001.CR3, IMG_0002.JPG...
├── SEM_METADATA/        ← fotos sem data (nome original mantido)
└── relatorio_....csv    ← lista de tudo que foi copiado (abre no Excel)
```

Se você tiver mais de 9.999 fotos, aparecerão subpastas extras dentro de
`DCIM/`, como `101CANON/`, `102CANON/` etc. — é esperado, e segue o mesmo
padrão que a própria câmera usaria.

---

## Opções do comando (flags)

Cada opção tem uma versão longa e uma versão curta — as duas funcionam igual,
use a que preferir:

| Versão longa | Versão curta | O que faz |
|---|---|---|
| `--source "caminho"` | `-s "caminho"` | Pasta com os arquivos recuperados (origem) |
| `--dest "caminho"` | `-d "caminho"` | Pasta onde a pasta `DCIM` será criada (destino) |
| `--dry-run` | `-n` | Só simula, não copia nada |
| `--move` | `-m` | Move os arquivos em vez de copiar |
| `--yes` | `-y` | Não pergunta "Copiar os arquivos...? [s/n]", já confirma |

Por exemplo, os dois comandos abaixo fazem exatamente a mesma coisa:
```
python organizar_fotos.py --source "D:\rec-cam-card" --dest "D:\fotos-organizadas" --dry-run
python organizar_fotos.py -s "D:\rec-cam-card" -d "D:\fotos-organizadas" -n
```

## Perguntas frequentes

**"Posso rodar de novo depois?"**
Sim, mas use uma pasta de destino diferente (ou apague o conteúdo da pasta
`DCIM` anterior) — o script se recusa a sobrescrever uma pasta `DCIM` que já
tenha arquivos dentro, por segurança.

**"Os arquivos originais somem da pasta de origem?"**
Não. Por padrão o script **copia**, nunca move nem apaga nada da origem.

**"Apareceu um erro dizendo que o ExifTool não foi encontrado."**
Confira se a pasta extraída do ExifTool (`exiftool-13.XX_64` ou similar)
está dentro da mesma pasta do `organizar_fotos.py`, igual mostrado na
Parte 3.

**"Apareceu um erro dizendo que a pasta DCIM já existe e não está vazia."**
Escolha outra pasta de destino, ou esvazie a pasta `DCIM` indicada no erro
antes de rodar de novo.

**"Quanto tempo demora?"**
Depende da quantidade de arquivos. Para poucos milhares de fotos, costuma
levar de 1 a 10 minutos na leitura dos metadados; a cópia em si depende da
velocidade do disco.

**"Posso fechar a janela no meio do processo?"**
Evite fechar enquanto estiver copiando (depois de digitar `s`). Se fechar
durante a simulação, nada é alterado, então não tem problema.

---

## Resumo visual do passo a passo

| Parte | O que fazer | Resultado esperado |
|---|---|---|
| 1 | Instalar o Python pela Microsoft Store (ou Terminal no Mac) | `python --version` mostra um número |
| 2 | Conferir a pasta com o script | `organizar_fotos.py` e `LEIAME.md` presentes |
| 3 | Baixar e extrair o ExifTool na mesma pasta do script | Subpasta `exiftool-13.XX_64` com os arquivos dentro |
| 4 | Rodar com `--dry-run` | Resumo + arquivo `simulacao_....csv` para conferir |
| 5 | Rodar sem `--dry-run` e confirmar com `s` | Pasta `DCIM` com as fotos renomeadas e numeradas |

Se qualquer mensagem de erro aparecer e você não souber o que ela significa,
copie o texto completo da mensagem e me envie — eu explico o que fazer.
