# Destaques do Calendário Euronete

Este repositório publica o ficheiro `destaques.json`, que o programa **Calendário Euronete** descarrega
sozinho para mostrar os destaques (publicações da Euronete, Lankhorst Ropes, Lankhorst Offshore,
Lankhorst Yarns e WireCo). O repositório é público e não guarda chaves.

| Ficheiro | O quê |
|---|---|
| `destaques.json` | o ficheiro publicado (é o que o programa lê) |
| `curados.json` | os cartões, escritos à mão |
| `robo_linkedin.py` | o robô: monta `destaques.json` a partir de `curados.json` |
| `destaques_schema.py` | o formato dos cartões (igual ao do programa) |
| `paginas.json`, `estado.json` | dados de apoio do robô |
| `.github/workflows/destaques.yml` | agenda: 4 corridas por dia |

O programa lê
`https://raw.githubusercontent.com/BewareOftheWolf/calendario-destaques/main/destaques.json`
(é este o endereço que vai dentro do `.exe`; se o nome da conta ou do repositório mudar, o `.exe` tem de
ser reconstruído).

## Como funciona

O robô está agendado para 4 corridas por dia. Em cada uma lê `curados.json`, tira os cartões cuja data
`mostrar_ate` já passou (feiras, conferências e dias comemorativos) e, se alguma coisa mudou, publica o
`destaques.json`.

O robô **não lê o LinkedIn**. O código para ler publicações pela API oficial continua no ficheiro, mas fica
desligado (não há segredos configurados): as regras do LinkedIn não permitem usar a *Community Management
API* para mostrar um «feed» das publicações da empresa (página oficial *Restricted Uses of LinkedIn
Marketing APIs and Data*), por isso esse acesso não foi pedido.

## Mudar os cartões

Editar `curados.json` (mesmo formato dos cartões de `destaques.json`) e fazer *commit*. Na corrida seguinte
o robô volta a montar o `destaques.json`.

- O texto de cada cartão é o texto original da publicação, cortado, nunca traduzido.
- O texto deve ser colado por quem publicou (é texto da própria empresa); não usar programas para copiar
  conteúdo do LinkedIn.
- Feiras, conferências e dias comemorativos levam `mostrar_ate` (AAAA-MM-DD) para saírem sozinhos.

## A saber

Num repositório público, o GitHub desliga os workflows agendados ao fim de 60 dias sem actividade.
O robô reescreve a data do ficheiro de 30 em 30 dias para isso não acontecer.
