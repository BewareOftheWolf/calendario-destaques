# Destaques do Calendário Euronete

Este repositório publica o ficheiro `destaques.json`, que o programa **Calendário Euronete** descarrega
sozinho para mostrar os destaques (posts LinkedIn da Euronete, Lankhorst Ropes, Lankhorst Offshore,
Lankhorst Yarns e WireCo). O repositório é público e não guarda chaves: os segredos ficam nos
*Secrets* do GitHub.

| Ficheiro | O quê |
|---|---|
| `destaques.json` | o ficheiro publicado (é o que o programa lê) |
| `curados.json` | cartões escritos à mão; o robô junta-lhes os posts publicados depois de `posts_ate` |
| `paginas.json` | as 5 páginas LinkedIn (`org_id` é opcional) |
| `robo_linkedin.py` | o robô: lê os posts pela API oficial do LinkedIn e monta o ficheiro |
| `destaques_schema.py` | o formato dos cartões (igual ao do programa) |
| `estado.json` | o que o robô memoriza entre corridas (versão da API, números das páginas) |
| `.github/workflows/destaques.yml` | agenda: 4 corridas por dia |

O texto dos cartões é sempre o texto original do post, cortado, nunca traduzido. Feiras, conferências e
dias comemorativos levam `mostrar_ate` e saem do ficheiro quando passam.

## Montar (uma vez)

1. **Repositório.** Em github.com, com a conta `BewareOftheWolf`: *New repository* → nome
   **`calendario-destaques`** (exactamente assim) → **Public** → *Create repository*.
   Na página que aparece, clicar em *uploading an existing file* e arrastar para lá tudo o que está dentro
   desta pasta (os ficheiros e a pasta `.github`) → *Commit changes*.
   Se a pasta `.github` não for aceite ao arrastar: *Add file → Create new file*, escrever no nome
   `.github/workflows/destaques.yml` e colar o conteúdo desse ficheiro.
   No separador *Actions*, autorizar os workflows se o GitHub pedir.
   A partir daqui o robô já publica os cartões de `curados.json`, mesmo sem LinkedIn, e o programa passa a
   ler `https://raw.githubusercontent.com/BewareOftheWolf/calendario-destaques/main/destaques.json`
   (é este o endereço que vai dentro do `.exe`; se o nome da conta ou do repositório mudar, o `.exe` tem de
   ser reconstruído).
2. **Aplicação no LinkedIn.** Em <https://www.linkedin.com/developers/apps> criar uma aplicação ligada à
   página da empresa (o nome da aplicação não pode ter «LinkedIn» nem «Microsoft») e pedir o produto **Community Management API** (nível *Development*).
   O LinkedIn pede email profissional, nome legal, morada, site e política de privacidade da empresa, e
   um super-administrador da página tem de verificar a aplicação. O pedido é revisto e pode ser recusado.
3. **Autorização.** Depois de aprovado, no portal de programadores do LinkedIn abrir
   a ferramenta de gerar tokens (*Token Generator*, em *Docs and Tools*), escolher a aplicação e a permissão `r_organization_social`, e
   aprovar com a conta que administra as páginas. Copiar o token.
4. **Segredos.** No repositório: *Settings → Secrets and variables → Actions*.
   - *Secrets*: `LINKEDIN_ACCESS_TOKEN` = o token copiado.
   - *Variables* (opcional): `LINKEDIN_TOKEN_EXPIRA` = a data em que o token expira (`AAAA-MM-DD`);
     o robô avisa nos 10 dias anteriores.
   - Se o LinkedIn der *refresh token* à aplicação, usar em vez disso os *Secrets*
     `LINKEDIN_REFRESH_TOKEN`, `LINKEDIN_CLIENT_ID` e `LINKEDIN_CLIENT_SECRET`: o robô passa a pedir um
     token novo em cada corrida.
5. **Experimentar.** *Actions → Destaques do LinkedIn → Run workflow*. O registo diz quantos cartões
   vieram da API.

## Renovar a autorização

O token de acesso dura 60 dias. Quando expira, a corrida falha com «O LinkedIn recusou a autorização»
e o GitHub avisa por email o dono do repositório. O programa continua a mostrar os últimos destaques
publicados. Para renovar: repetir o passo 3 e substituir o *Secret* `LINKEDIN_ACCESS_TOKEN`
(e a variável `LINKEDIN_TOKEN_EXPIRA`).

## Limites que convém saber

- Nível *Development*: 500 chamadas por dia por aplicação e 100 por membro. O robô faz 20 por dia
  (5 páginas × 4 corridas), mais 5 na primeira corrida para descobrir o número de cada página.
- A documentação do LinkedIn diz que no nível *Development* a integração tem de ficar concluída em doze
  meses; o nível seguinte (*Standard*) pede um formulário e uma gravação de ecrã da aplicação.
- O robô envia o cabeçalho `Linkedin-Version` (`VERSAO_API` em `robo_linkedin.py`). Cada versão dura pelo
  menos um ano; se o LinkedIn retirar a versão configurada, o robô tenta sozinho os meses mais recentes.
- Num repositório público, o GitHub desliga os workflows agendados ao fim de 60 dias sem actividade.
  O robô reescreve a data do ficheiro de 30 em 30 dias para isso não acontecer.

## Mudar os cartões à mão

Editar `curados.json` (mesmo formato dos cartões de `destaques.json`) e fazer *commit*. Na corrida
seguinte o robô volta a montar o `destaques.json`.
