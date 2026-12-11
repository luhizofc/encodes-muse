# Pipeline de encodes no GitHub Actions — plano B da Oracle

Encodes das aulas do curso **Muse na Prática** rodando nos runners do
GitHub Actions (repositório público: minutos ilimitados em runners
padrão de **4 vCPU / 16 GB RAM**, job de até 6h), em vez da VM local
(1,5 CPU compartilhada / 6 GB, ~60–70 min por aula, um ffmpeg por vez)
ou da instância gratuita da Oracle (sem capacidade em São Paulo).

Preparado em 11 dez 2026. **Status: EM OPERAÇÃO** — conta e repo
`luhizofc/encodes-muse` criados, Onda 2 codificada aqui (teste 7min57s),
e desde 11 dez 2026 o GitHub Actions é a fábrica padrão de vídeos.

---

## REGRA PADRÃO (decisão do Luhiz, 11 dez 2026, 04:07)

**Todo encode/render de vídeo NASCE no GitHub Actions.** A VM local não
codifica mais aulas nem renders das filas — ela só roda **UMA carga
pesada por vez** (ex.: Wav2Lip do Resgate) e cuida de navegador,
automações e atendimento. Os guardiões locais da Onda 3 e do Módulo 8
foram DESARMADOS para não duplicar encodes (flag
`hidden_files/github-assumiu-encodes.flag` no goal; ver os scripts
`guardiao_*.sh`). Kaggle (GPU) e PAYG da Oracle **NÃO** foram aprovados.
Plano completo: `~/workspace/infra-plano-cargas.md`.

---

## Como funciona (o fluxo)

```
VM local (aqui)                                   GitHub Actions
───────────────                                   ──────────────
scripts/preparar_pacote.py  ──►  pacote-<slug>.tar.gz   (6–17 MB/aula)
                                 │  upload manual (1 comando gh)
                                 ▼
                          RELEASE "insumos-onda2" (assets, fora do git)
                                 │  workflow baixa o pacote da aula
                                 ▼
                          runner ubuntu-24.04 (4 vCPU / 16 GB)
                            1. instala ffmpeg + fonts-dejavu-core
                            2. pip: numpy + Pillow (versões da VM)
                            3. extrai o pacote em ~/workspace/canal-muse-em-portugues
                               (o builder usa esse caminho fixo — BASE)
                            4. copia codigo/build_motion_aula.py p/ work/
                            5. python3 work/build_motion_aula.py work/config-*.json
                               ← EXATAMENTE o comando do runner local
                            6. valida: ffprobe, duração ±5s (regra local)
                            7. QA G7: qa_aula_frames.py → folha de contato
                                 │
                                 ▼
                          ARTIFACT "aula-<slug>" p/ download:
                          mp4 final + summary-<slug>.json + frames QA + log
```

### Por que os insumos vão por RELEASE, e não pelo git

| Opção | Veredito |
|---|---|
| Commitar tudo no git | ❌ A árvore `work/` local tem 2,2 GB de intermediários; repo público gigante e lento. |
| Git LFS | ❌ Plano gratuito: 1 GB de armazenamento + 1 GB/mês de banda — estoura no primeiro mês de fila. |
| Artifact de outro workflow | ⚠️ Funciona, mas exige um workflow "sobe-insumos" antes de cada leva e os artifacts expiram (90 dias no máx.). |
| **Assets de Release** | ✅ Escolhido: até 2 GB **por arquivo**, não contam no tamanho do repo, URL estável, o workflow baixa com `gh release download`. Um pacote por aula = cada aula roda isolada e em paralelo. |

Os pacotes das 15 aulas pendentes da Onda 2 já foram gerados nesta VM
(`dist/`, 136 MB no total, 6–17 MB por aula) e conferidos arquivo a
arquivo pelo `preparar_pacote.py` (ele falha se faltar qualquer insumo).

### O que vai em cada pacote (só o que o builder lê)

config da aula · JSON de segmentos · narração mp3 · `legendas-<slug>.srt`
· telas usadas · poses do Jolly usadas · fixos `work/bg.png`,
`work/badge-v2.png` e a pose padrão
`carrosseis/work/jolly-circuito-transparente.png`.

### Paralelismo

A matriz do workflow roda **uma aula por runner**. As 15 aulas da fila
podem rodar ao mesmo tempo (o limite prático é a concorrência da conta
gratuita; `max-parallel: 15` no YAML). Se a conta limitar, as aulas
entram em fila automaticamente — sem erro. Estimativa por aula no
runner de 4 vCPU: bem abaixo dos 60–70 min da VM local (o teto do job
está em 350 min e o do passo de build em 330 min, folga enorme).

### Limites reais respeitados

- **Job:** máx. 6h por job → timeout de 350 min configurado.
- **Artifact:** mp4 de aula ≈ 10–40 MB; retenção configurada de 14 dias
  (a conta gratuita tem cota de armazenamento de artifacts — baixar e
  apagar os artifacts depois de conferir). `retention-days: 14`.
- **Release asset:** máx. 2 GB/arquivo; nossos pacotes têm ≤ 17 MB.
- **Minutos:** repositório **público** = minutos ilimitados em runners
  padrão. Se o repo for privado, o plano Free tem 2.000 min/mês — a
  fila de 15 aulas NÃO cabe com folga no privado. **Manter público.**
  Atenção: repo público = código do builder visível (os insumos das
  aulas NÃO ficam no git, só nos assets da release — que também são
  públicos num repo público; são telas/narrações do curso, avaliar se
  isso é aceitável; alternativa: release num segundo repo privado só
  para insumos, com token — fica para depois, se ele quiser).

## Arquivos deste kit

```
.github/workflows/encode-aula.yml   o workflow (dispatch manual, matriz)
codigo/build_motion_aula.py         cópia IDÊNTICA do builder atual (md5 confere)
codigo/qa_aula_frames.py            cópia IDÊNTICA do QA de frames (G7)
codigo/requirements.txt             numpy 1.26.4 + Pillow 10.2.0 (versões da VM)
scripts/fila-onda2.json             as 15 aulas pendentes + duração esperada
scripts/preparar_pacote.py          monta pacote-<slug>.tar.gz por aula (ou --fila)
scripts/validar_resultado.sh        ffprobe ±5s (mesma regra do runner local)
scripts/disparar_fila.sh            dispara a fila e mostra como baixar
dist/pacote-*.tar.gz                os 15 pacotes já gerados (não vão p/ o git)
```

## Passo a passo (depois que o repo existir)

```bash
# 1. Na VM, logar o gh na conta do Luhiz (ele autoriza no navegador)
gh auth login

# 2. Criar o repo público a partir deste kit e subir o código
cd ~/workspace/github-actions-encode
git init && git add . && git commit -m "Pipeline de encodes (plano B)"
gh repo create encodes-muse --public --source=. --push

# 3. Publicar os insumos como release (uma vez por leva de aulas)
gh release create insumos-onda2 dist/pacote-*.tar.gz \
  --title "Insumos Onda 2" --notes "Pacotes por aula"

# 4. Disparar a fila (todas, ou uma aula só)
bash scripts/disparar_fila.sh
bash scripts/disparar_fila.sh aula-2-5-facebook-threads

# 5. Baixar os resultados quando terminarem
gh run list --workflow encode-aula.yml
gh run download <id-da-run> --dir resultados/
# -> resultados/aula-<slug>/… mp4 + summary + qa/ + log
```

Novas levas (Onda 3, Módulo 8…): criar `scripts/fila-<leva>.json` +
release `insumos-<leva>`, rodar `preparar_pacote.py --fila …`, subir a
release e disparar informando release E fila:
`bash scripts/disparar_fila.sh todas insumos-onda3 fila-onda3.json`
(o workflow tem o input `fila`, default `fila-onda2.json`). Levas já
criadas: `insumos-onda3` (só 0.2 e 3.2 — as 7 bloqueadas ficam fora) e
`insumos-modulo8` (8.1, 8.2, 8.3). Atenção: configs novos podem trazer
caminhos ABSOLUTOS (`/home/hatch/...`) — o `preparar_pacote.py`
normaliza para relativos dentro do pacote; o config original da árvore
do curso não é alterado.

## Teste local executado (11 dez 2026)

- YAML validado (PyYAML) e scripts com `bash -n`/`py_compile` OK.
- Lógica da matriz (jq sobre `fila-onda2.json`) testada: "todas" → 15
  aulas; filtro por slugs → subconjunto certo.
- Os 15 pacotes foram gerados sem nenhum insumo faltando.
- Builder rodado localmente com o MESMO comando do workflow, numa
  config de teste recortada da aula 4.3 (2 segmentos, narração de
  16,03 s): **build OK em 2min34s** nesta VM fraca (com `nice`), mp4 de
  23,04s vs 23,03s esperados (**diff +0,01s — aprovado na regra ±5s**
  pelo `validar_resultado.sh`), QA G7 gerou a folha de contato com o
  gabarito v2 correto (legenda na faixa própria, pose de ação do Jolly,
  pílula sem invadir a tela). Evidência em `teste-local/`:
  `teste-gh-saida.mp4`, `folha-contato-teste.png`, `summary-teste-gh.json`.
  Os arquivos temporários do teste foram removidos da árvore do curso.

## ⚠️ O ÚNICO passo que depende do Luhiz

**Criar a conta no GitHub e o repositório** — criação de conta em
plataforma é passo dele (regra da casa). Verificação feita nesta VM em
11 dez 2026:

- `gh` CLI instalado (v2.102.0), mas **não logado** em nenhuma conta;
- `git config --global` **sem identidade** configurada;
- **nenhum** repositório dele no workspace — os únicos remotos GitHub
  locais são clones de terceiros (claude-shorts, ghost-editor, Wav2Lip);
- sem `~/.git-credentials`.

Ou seja: não existe conta/repo dele acessível daqui. Ele cria a conta
em github.com (5 min), e aí o passo 1–5 acima é todo nosso.

## Riscos e observações

- **Concorrência da conta Free:** se o GitHub limitar jobs simultâneos,
  a fila anda em lotes — mais lento, mas funciona.
- **Versão do ffmpeg do runner** (ubuntu-24.04) é diferente da VM; o
  builder usa recursos estáveis (libx264, overlays, ass) — o primeiro
  encode real deve ser conferido na folha de QA antes de disparar as 15.
- **Cache do Jolly:** localmente o builder reaproveita
  `jolly-<slug>.mp4`; no runner ele regenera do zero a cada run (custo
  de alguns minutos por aula, já dentro da folga).
- **Nada aqui substitui o runner local** para aulas já em andamento;
  a fila local da Onda 2 segue como está — o GitHub é o plano B/paralelo.
