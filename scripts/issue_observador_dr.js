// Issues do Observador do Diário da República (scripts/observador_dr.py).
// Chamado pelo passo "Issues do Observador do DR" de pipeline-diario.yml e de
// observador-dr.yml
// (actions/github-script). Separado num ficheiro para ser testado em Node
// (tests/test_observador_dr_issue.py) sem correr o workflow.
//
// Corre logo a seguir ao observador e ANTES do commit do estado: se falhar, o
// job pára, o estado não é commitado e a corrida seguinte volta a trazer os
// mesmos actos. O que já tinha sido publicado reconhece-se pelo marcador
// `<!-- dr-id:ID -->` de cada acto e não se repete.
//
// Quatro casos, todos atribuídos ao Nuno e com @menção (é o que garante o
// email, como nas Issues canal-rascunho):
//   1. correspondências novas → uma Issue por dia "📜 DR — N acto(s) a verificar";
//   2. leitura falhada 3+ dias seguidos → Issue "⚠️ Observador do DR sem
//      leitura" (fonte-bloqueada), fechada sozinha quando volta a ler;
//   3. o script nem correu (erro de código) → Issue "⚠️ Observador do DR não
//      correu", fechada sozinha na primeira corrida que termine;
//   4. dias que ficaram fora da janela de leitura (mais de 10 dias sem ler)
//      → Issue "⚠️ Observador do DR — dias nunca lidos", para ver à mão.

'use strict';

const RESPONSAVEL = 'nunovinhas-creator';
const TITULO_SEM_LEITURA = '⚠️ Observador do DR sem leitura';
const TITULO_NAO_CORREU = '⚠️ Observador do DR não correu';
const TITULO_DIAS_NAO_LIDOS = '⚠️ Observador do DR — dias nunca lidos';
// Igual a DIAS_GUARDAR_REPORTADOS (observador_dr.py).
const DIAS_PROCURAR_PUBLICADOS = 45;
const RE_MARCADOR = /<!--\s*dr-id:(\S+)\s*-->/g;

const marcador = c => `<!-- dr-id:${c.id} -->`;

function tituloDoDia(hoje, n) {
  return `📜 DR — ${n} acto${n === 1 ? '' : 's'} a verificar (${hoje})`;
}

function linhaActo(c) {
  const serie = c.serie === 'I' ? '1.ª Série' : '2.ª Série';
  return [
    `- **[${c.titulo}](${c.link})** — ${serie}, ${c.data} ${marcador(c)}`,
    `  ${c.sumario || '(sem sumário)'}`,
    ...(c.emissor ? [`  _Emitente: ${c.emissor}_`] : []),
  ];
}

function corpoCorrespondencias(dados, hoje) {
  const cs = dados.correspondencias || [];
  const pendentes = cs.filter(c => c.regras_detalhe.some(r => r.tipo === 'pendente'));
  const temas = cs.filter(c => !c.regras_detalhe.some(r => r.tipo === 'pendente'));
  const linhas = [
    `@${RESPONSAVEL} — o Observador do Diário da República encontrou ${cs.length} acto${cs.length === 1 ? '' : 's'} ` +
      `que pode${cs.length === 1 ? '' : 'm'} mudar o que o site diz (${hoje}).`,
    ``,
    `> Isto é um sinal, não uma confirmação. Abre o acto, lê o texto oficial e só depois mexe nas páginas.`,
    ``,
  ];
  const paginasDe = c => [...new Set(c.regras_detalhe.flatMap(r => r.paginas))];
  if (pendentes.length) {
    linhas.push(`## 🎯 Actos que o site estava à espera`, ``);
    for (const c of pendentes) {
      linhas.push(...linhaActo(c));
      for (const r of c.regras_detalhe.filter(r => r.tipo === 'pendente')) {
        linhas.push(`  - Pendente: **${r.titulo}**${r.nota ? ` — ${r.nota}` : ''}`);
      }
      linhas.push(`  - Páginas a rever: ${paginasDe(c).map(p => `\`${p}\``).join(', ')}`, ``);
    }
  }
  if (temas.length) {
    linhas.push(`## 🔎 Outros actos sobre temas do site`, ``);
    for (const c of temas) {
      linhas.push(...linhaActo(c));
      linhas.push(`  - Tema: ${c.regras_detalhe.map(r => r.titulo).join(', ')} — ` +
        `páginas: ${paginasDe(c).map(p => `\`${p}\``).join(', ')}`, ``);
    }
  }
  linhas.push(
    `### Depois de veres`,
    `- [ ] Lido o texto oficial de cada acto relevante`,
    `- [ ] Páginas corrigidas (com fonte e data de verificação), ou decidido que não muda nada`,
    `- [ ] Pendente cumprido retirado de \`data/vigilancia_dr.yaml\``,
    `- [ ] Falso alarme recorrente? Afinar \`data/vigilancia_dr.yaml\` (excluir/ruido_serie2)`,
    ``,
    `Fecha esta issue depois de decidires.`,
  );
  return linhas.join('\n');
}

function corpoSemLeitura(dados) {
  const f = dados.ultima_falha || {};
  return [
    `@${RESPONSAVEL} — o Observador do Diário da República não conseguiu ler o DR há ` +
      `${dados.falhas_consecutivas} dias seguidos. Enquanto isto durar, nada do que sair no DR é vigiado ` +
      `(as sentinelas antigas continuam a correr).`,
    ``,
    `**Datas por ler:** ${(f.datas || []).join(', ') || '—'}`,
    ``,
    `**Motivos:**`,
    ...(f.motivos || []).map(m => `- ${m}`),
    ``,
    `Os dias por ler ficam na fila: a primeira corrida que funcione lê-os (até 10 dias para trás).`,
    `Esta issue fecha-se sozinha quando o observador voltar a ler.`,
  ].join('\n');
}

async function abertasComTitulo(github, context, titulo, label) {
  const r = await github.rest.issues.listForRepo({
    owner: context.repo.owner, repo: context.repo.repo, state: 'open', labels: label, per_page: 50,
  });
  return r.data.filter(i => i.title === titulo);
}

// Issues "dr-observador" mexidas nos últimos 45 dias, abertas ou fechadas, e
// os ids dos actos já publicados no corpo ou nos comentários delas.
async function jaPublicados(github, context, hoje) {
  const desde = new Date(`${hoje}T00:00:00Z`);
  desde.setUTCDate(desde.getUTCDate() - DIAS_PROCURAR_PUBLICADOS);
  const repo = { owner: context.repo.owner, repo: context.repo.repo };
  const issues = await github.paginate(github.rest.issues.listForRepo, {
    ...repo, state: 'all', labels: 'dr-observador', since: desde.toISOString(), per_page: 100,
  });
  const ids = new Set();
  const juntar = texto => { for (const m of (texto || '').matchAll(RE_MARCADOR)) ids.add(m[1]); };
  for (const i of issues) {
    juntar(i.body);
    const comentarios = await github.paginate(github.rest.issues.listComments, {
      ...repo, issue_number: i.number, per_page: 100,
    });
    comentarios.forEach(c => juntar(c.body));
  }
  return { issues, ids };
}

async function garantirLabel(github, context, nome, cor, descricao) {
  try {
    await github.rest.issues.getLabel({ owner: context.repo.owner, repo: context.repo.repo, name: nome });
  } catch (_) {
    await github.rest.issues.createLabel({
      owner: context.repo.owner, repo: context.repo.repo, name: nome, color: cor, description: descricao,
    });
  }
}

async function abrirOuComentar(github, context, titulo, corpo, labels, comentario) {
  const existentes = await abertasComTitulo(github, context, titulo, labels[0]);
  if (existentes.length) {
    await github.rest.issues.createComment({
      owner: context.repo.owner, repo: context.repo.repo, issue_number: existentes[0].number, body: comentario,
    });
    return 'comentada';
  }
  await github.rest.issues.create({
    owner: context.repo.owner, repo: context.repo.repo, title: titulo, body: corpo, labels,
    assignees: [RESPONSAVEL],
  });
  return 'criada';
}

async function fecharSeAberta(github, context, titulo, label, comentario) {
  for (const i of await abertasComTitulo(github, context, titulo, label)) {
    await github.rest.issues.createComment({
      owner: context.repo.owner, repo: context.repo.repo, issue_number: i.number, body: comentario,
    });
    await github.rest.issues.update({
      owner: context.repo.owner, repo: context.repo.repo, issue_number: i.number, state: 'closed',
    });
  }
}

function corpoDiasNaoLidos(dados) {
  const dias = dados.dias_nao_lidos || [];
  return [
    `@${RESPONSAVEL} — o observador esteve mais de 10 dias sem ler o DR por inteiro e estes dias ` +
      `ficaram fora da janela de leitura. Nunca vão ser lidos automaticamente:`,
    ``,
    ...dias.map(d => `- ${d}`),
    ``,
    `Verificar à mão o sumário destes dias, ou correr ` +
      `\`python scripts/observador_dr.py --datas ${dias.join(' ')} --sem-estado\`.`,
  ].join('\n');
}

async function executar({ github, context, fs, hoje, correu, caminho = '/tmp/dr_correspondencias.json' }) {
  await garantirLabel(github, context, 'dr-observador', '0E8A16',
    'Acto do Diário da República que pode mudar uma página do site');

  if (!correu || !fs.existsSync(caminho)) {
    const corpo = [
      `@${RESPONSAVEL} — o passo do Observador do DR terminou com erro e não deixou resultado (${hoje}).`,
      ``,
      `É um erro do próprio script, não do DR: ver o log do passo "Observador do Diário da República" ` +
        `desta corrida. Enquanto não for corrigido, nada do que sair no DR é vigiado pelo observador.`,
      ``,
      `Fecha-se sozinha na primeira corrida que termine.`,
    ].join('\n');
    return abrirOuComentar(github, context, TITULO_NAO_CORREU, corpo, ['dr-observador', 'verificar'],
      `🔁 O observador continua sem correr — ${hoje}.`);
  }
  await fecharSeAberta(github, context, TITULO_NAO_CORREU, 'dr-observador',
    `✅ O observador voltou a correr — ${hoje}.`);

  const dados = JSON.parse(fs.readFileSync(caminho, 'utf8'));
  const resultado = {};

  if ((dados.falhas_consecutivas || 0) >= (dados.limiar_issue || 3)) {
    resultado.semLeitura = await abrirOuComentar(github, context, TITULO_SEM_LEITURA, corpoSemLeitura(dados),
      ['fonte-bloqueada', 'dr-observador'],
      `🔁 Continua sem ler (${dados.falhas_consecutivas} dias seguidos) — ${hoje}.\n\n` +
        ((dados.ultima_falha || {}).motivos || []).map(m => `- ${m}`).join('\n'));
  } else if (dados.estado === 'OK') {
    await fecharSeAberta(github, context, TITULO_SEM_LEITURA, 'fonte-bloqueada',
      `✅ O observador voltou a ler o DR — ${hoje} (${(dados.datas_lidas || []).join(', ')}).`);
  }

  if ((dados.dias_nao_lidos || []).length) {
    resultado.diasNaoLidos = await abrirOuComentar(github, context, TITULO_DIAS_NAO_LIDOS,
      corpoDiasNaoLidos(dados), ['dr-observador', 'verificar'],
      `🔁 Mais dias fora da janela — ${hoje}:\n\n` + dados.dias_nao_lidos.map(d => `- ${d}`).join('\n'));
  }

  const encontrados = dados.correspondencias || [];
  const publicados = encontrados.length ? await jaPublicados(github, context, hoje) : null;
  const cs = encontrados.filter(c => !publicados.ids.has(String(c.id)));
  if (cs.length < encontrados.length) resultado.jaPublicados = encontrados.length - cs.length;
  if (cs.length) {
    const titulo = tituloDoDia(hoje, cs.length);
    const corpo = corpoCorrespondencias({ ...dados, correspondencias: cs }, hoje);
    const doDia = publicados.issues.find(i => i.title.startsWith('📜 DR —') && i.title.endsWith(`(${hoje})`));
    if (doDia) {
      await github.rest.issues.createComment({
        owner: context.repo.owner, repo: context.repo.repo, issue_number: doDia.number,
        body: corpo,
      });
      // Fechada de manhã, com um acto novo à tarde: volta a ficar por ver.
      if (doDia.state === 'closed') {
        await github.rest.issues.update({
          owner: context.repo.owner, repo: context.repo.repo, issue_number: doDia.number, state: 'open',
        });
      }
      resultado.correspondencias = 'comentada';
    } else {
      await github.rest.issues.create({
        owner: context.repo.owner, repo: context.repo.repo, title: titulo,
        body: corpo, labels: ['dr-observador', 'verificar'],
        assignees: [RESPONSAVEL],
      });
      resultado.correspondencias = 'criada';
    }
  }
  return resultado;
}

module.exports = {
  executar, corpoCorrespondencias, corpoSemLeitura, corpoDiasNaoLidos, tituloDoDia,
  TITULO_SEM_LEITURA, TITULO_NAO_CORREU, TITULO_DIAS_NAO_LIDOS, RESPONSAVEL,
};
