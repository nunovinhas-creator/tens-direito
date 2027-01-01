// ── calc-apoios.js — lógica de cálculo partilhada entre simuladores ────────
// Extraído de simulador-abono.html (2026-07-27, fundação do verificador
// multi-apoio) — refactor puro de "mover código", lógica idêntica à que
// vivia inline na página. Módulo de lógica pura: NUNCA contém valores
// legais hardcoded — recebe sempre `config`/`params` como argumento, lidos
// em runtime de /dados/parametros.json pelo loader de cada página (ver
// carregarParametrosAbono() em simulador-abono.html). Script clássico (sem
// type="module"), por isso as funções ficam automaticamente no âmbito
// global — os testes Playwright continuam a chamá-las via
// page.evaluate/window, exactamente como quando viviam inline.

// ── Abono de família ─────────────────────────────────────────────────────
// Funções puras, testadas em tests/test_simulador_abono_calculo.py.
function getEscalao(config, rr) {
  for (const escalao of config.escaloes) {
    if (rr <= escalao.limite) return escalao;
  }
  return config.escaloes[config.escaloes.length - 1];
}

function getValorPorIdade(escalaoObj, idadesMeses) {
  if (escalaoObj.id === 5) return 0;
  let valor = 0;
  idadesMeses.forEach(idade => {
    if (idade <= 36) valor += escalaoObj.valores.a36;
    else if (idade <= 72) valor += escalaoObj.valores.a72;
    else valor += escalaoObj.valores.mais72;
  });
  return valor;
}

function calcularAbonoValor(config, input) {
  const { rendimentoAnual, numCriancas, idadesMeses, monoparental } = input;
  const rr = rendimentoAnual / (numCriancas + 1);
  const escalaoObj = getEscalao(config, rr);

  // A Garantia para a Infância completa o abono de cada criança, até aos
  // 18 anos (Decreto Regulamentar n.º 3/2022, arts. 2.º e 6.º, n.º 1). Nunca
  // comparar a soma do agregado: o abono de um bebé tapava a Garantia dos
  // irmãos mais velhos.
  const temGarantia = escalaoObj.id === 1 && rr < config.limiteGarantia;
  let valorBase = 0;
  let garantiaAplicada = false;
  idadesMeses.forEach(idade => {
    const abono = getValorPorIdade(escalaoObj, [idade]);
    const completa = temGarantia && idade < 18 * 12 && abono < config.garantiaInfancia;
    valorBase += completa ? config.garantiaInfancia : abono;
    if (completa) garantiaAplicada = true;
  });

  const majoracao = monoparental ? valorBase * config.majoracaoMonoparentalFracao : 0;
  const valorTotal = valorBase + majoracao;

  return {
    rr, escalao: escalaoObj.id, nomeEscalao: escalaoObj.nome, cor: escalaoObj.cor,
    valorBase, majoracao, valorTotal, garantiaAplicada,
  };
}

// ── Motor de avaliação de apoios (avaliarApoios) ────────────────────────────
// PR 3 da série "simulador universal" (dados/condicoes/*.yaml compilados por
// scripts/gerar_condicoes_json.py em dados/condicoes.json). Função pura,
// testada em tests/test_avaliar_apoios_calculo.py — recebe o
// dados/condicoes.json já carregado e as respostas dadas até agora (que
// podem estar incompletas: é assim que se consegue excluir um apoio antes
// de perguntar tudo, em vez de forçar o formulário inteiro primeiro).
//
// Estado por apoio: "elegivel" | "inelegivel" | "indeterminado".
// "indeterminado" só acontece quando falta responder a uma pergunta que
// ainda pode mudar o resultado — nunca por omissão silenciosa, e vem
// sempre acompanhado de perguntasEmFalta, para o chamador (a página do
// PR 11) saber exactamente o que ainda falta perguntar.

function idadeMesesTotais(dataNascimentoISO, hojeISO) {
  const nascimento = new Date(dataNascimentoISO);
  const hoje = new Date(hojeISO);
  let meses = (hoje.getFullYear() - nascimento.getFullYear()) * 12 + (hoje.getMonth() - nascimento.getMonth());
  if (hoje.getDate() < nascimento.getDate()) meses -= 1;
  return meses;
}

function idadeAnosCompletos(dataNascimentoISO, hojeISO) {
  return Math.floor(idadeMesesTotais(dataNascimentoISO, hojeISO) / 12);
}

// Quem atinge a idade limite do abono durante o ano escolar (1 de setembro a
// 31 de agosto) mantém o direito até ao fim desse ano (DL 176/2003, art. 20.º,
// n.º 3). Conta por isso a idade no último 31 de agosto, antes de esse ano
// começar.
function idadeAnosAntesDoAnoEscolar(dataNascimentoISO, hojeISO) {
  const [ano, mes] = hojeISO.split('-').map(Number);
  return idadeAnosCompletos(dataNascimentoISO, `${mes >= 9 ? ano : ano - 1}-08-31`);
}

function compararValores(valorResposta, operador, valorAlvo) {
  switch (operador) {
    case 'eq': return valorResposta === valorAlvo;
    case 'neq': return valorResposta !== valorAlvo;
    case 'gte': return valorResposta >= valorAlvo;
    case 'lte': return valorResposta <= valorAlvo;
    case 'gt': return valorResposta > valorAlvo;
    case 'lt': return valorResposta < valorAlvo;
    default: throw new Error(`operador_comparacao desconhecido: ${operador}`);
  }
}

function juntarPerguntasEmFalta(resultados) {
  const todas = [];
  resultados.forEach(r => { if (r.perguntasEmFalta) todas.push(...r.perguntasEmFalta); });
  return [...new Set(todas)];
}

// PR 12: motivos de um "indeterminado" que não vem de uma pergunta em falta
// (a norma não decide — ver limiar_faixa_incerta). Só os dos resultados
// indeterminados contam.
function juntarMotivos(resultados) {
  const todos = [];
  resultados.forEach(r => { if (r.estado === 'indeterminado' && r.motivos) todos.push(...r.motivos); });
  return [...new Set(todos)];
}

function indeterminado(resultados) {
  const r = { estado: 'indeterminado', perguntasEmFalta: juntarPerguntasEmFalta(resultados) };
  const motivos = juntarMotivos(resultados);
  if (motivos.length) r.motivos = motivos;
  return r;
}

// Fórmulas de condição — PR 6. Uma fórmula precisa de mais do que um
// campo de resposta (ao contrário de uma folha normal), por isso tem a
// sua própria avaliação em vez de reusar compararValores(). Extensível:
// acrescentar uma fórmula nova é um novo `case`, nunca alterar as
// existentes.
function avaliarFormula(condicao, respostas) {
  if (condicao.formula === 'escala_equivalencia_rsi') {
    const campos = [condicao.campo_rendimento, condicao.campo_adultos_adicionais, condicao.campo_menores];
    const emFalta = campos.filter(c => respostas[c] === undefined || respostas[c] === null || respostas[c] === '');
    if (emFalta.length > 0) {
      return { estado: 'indeterminado', perguntasEmFalta: emFalta };
    }
    const rendimento = respostas[condicao.campo_rendimento];
    const adultosAdicionais = respostas[condicao.campo_adultos_adicionais];
    const menores = respostas[condicao.campo_menores];
    const limiar = condicao.valor_titular
      + adultosAdicionais * condicao.valor_adulto_adicional
      + menores * condicao.valor_menor;
    return { estado: rendimento <= limiar ? 'elegivel' : 'inelegivel' };
  }
  if (condicao.formula === 'psu_valor_positivo') {
    // Réplica da mecânica de calcularPSU() de simulador-psu.html (PSUglobal =
    // PSUbase + CIT − rendimentos, com mínimo). Paridade garantida por
    // tests/test_avaliar_apoios_psu_paridade.py — se as duas divergirem, o
    // teste falha. Não modela majorações (artigos 26.º/27.º) nem o art. 17.º.
    const campos = [
      condicao.campo_rendimento_trabalho,
      condicao.campo_outros_rendimentos,
      condicao.campo_adultos_adicionais,
      condicao.campo_menores,
    ];
    const emFalta = campos.filter(c => respostas[c] === undefined || respostas[c] === null || respostas[c] === '');
    if (emFalta.length > 0) {
      return { estado: 'indeterminado', perguntasEmFalta: emFalta };
    }
    const trabalho = respostas[condicao.campo_rendimento_trabalho];
    const outros = respostas[condicao.campo_outros_rendimentos];
    const adultosAdicionais = respostas[condicao.campo_adultos_adicionais];
    const menores = respostas[condicao.campo_menores];

    const adultosEquivalentes = condicao.ponderacao_titular
      + adultosAdicionais * condicao.ponderacao_maior
      + menores * condicao.ponderacao_menor;
    const psuBase = condicao.valor_referencia * adultosEquivalentes;
    const cit = Math.min(trabalho, condicao.cit_limiar)
      + condicao.cit_taxa * Math.max(0, trabalho - condicao.cit_limiar);
    const psuGlobal = Math.max(0, psuBase + cit - (trabalho + outros));
    if (psuGlobal < condicao.valor_minimo) return { estado: 'inelegivel' };
    // Rendimentos iguais ou acima da PSUbase: a lei não é clara sobre o limite
    // (artigos 3.º e 8.º/1/b) — a página avisa, sem mudar o estado.
    return trabalho + outros >= psuBase
      ? { estado: 'elegivel', avisos: ['psu_limite_rendimentos'] }
      : { estado: 'elegivel' };
  }
  throw new Error(`fórmula desconhecida: ${condicao.formula}`);
}

// Avalia uma condição ou grupo (mesma forma recursiva de
// dados/condicoes.json — um nó com `condicoes` é sempre um grupo, nunca
// tem `campo` próprio; um nó sem `condicoes` é sempre uma folha).
function avaliarCondicao(condicao, respostas, hojeISO) {
  if (condicao.condicoes) {
    const resultados = condicao.condicoes.map(c => avaliarCondicao(c, respostas, hojeISO));

    if (condicao.operador === 'any') {
      if (resultados.some(r => r.estado === 'elegivel')) return { estado: 'elegivel' };
      if (resultados.some(r => r.estado === 'indeterminado')) {
        return indeterminado(resultados.filter(r => r.estado === 'indeterminado'));
      }
      return { estado: 'inelegivel' };
    }

    // all
    if (resultados.some(r => r.estado === 'inelegivel')) return { estado: 'inelegivel' };
    if (resultados.some(r => r.estado === 'indeterminado')) {
      return indeterminado(resultados.filter(r => r.estado === 'indeterminado'));
    }
    const avisos = resultados.flatMap(r => r.avisos || []);
    return avisos.length ? { estado: 'elegivel', avisos } : { estado: 'elegivel' };
  }

  if (condicao.tipo === 'formula') {
    return avaliarFormula(condicao, respostas);
  }

  let valorResposta = respostas[condicao.campo];
  if (valorResposta === undefined || valorResposta === null || valorResposta === '') {
    return { estado: 'indeterminado', perguntasEmFalta: [condicao.campo] };
  }

  if (condicao.unidade_comparacao === 'meses_totais') {
    valorResposta = idadeMesesTotais(valorResposta, hojeISO);
  } else if (condicao.unidade_comparacao === 'anos') {
    valorResposta = idadeAnosCompletos(valorResposta, hojeISO);
  } else if (condicao.unidade_comparacao === 'anos_antes_do_ano_escolar') {
    valorResposta = idadeAnosAntesDoAnoEscolar(valorResposta, hojeISO);
  }

  // PR 12: abaixo de `valor` cumpre; a partir de `valor_exclusao` não cumpre;
  // entre os dois a norma não decide — indeterminado, com o motivo dos dados
  // e sem perguntas em falta (responder mais nada muda isto).
  if (condicao.tipo === 'limiar_faixa_incerta') {
    if (valorResposta < condicao.valor) return { estado: 'elegivel' };
    if (valorResposta >= condicao.valor_exclusao) return { estado: 'inelegivel' };
    return { estado: 'indeterminado', perguntasEmFalta: [], motivos: [condicao.motivo_indeterminado] };
  }

  // Resposta para a qual a regra não decide (ex.: ASE sem escalão do abono):
  // indeterminado com o motivo dos dados, sem perguntas em falta.
  if (condicao.indeterminado_se && condicao.indeterminado_se.indexOf(valorResposta) !== -1) {
    return { estado: 'indeterminado', perguntasEmFalta: [], motivos: [condicao.motivo_indeterminado] };
  }

  const cumpre = compararValores(valorResposta, condicao.operador_comparacao, condicao.valor);
  return { estado: cumpre ? 'elegivel' : 'inelegivel' };
}

function avaliarApoios(condicoesJson, respostas, hojeISO) {
  hojeISO = hojeISO || new Date().toISOString().slice(0, 10);
  const resultado = {};
  for (const [apoioId, apoio] of Object.entries(condicoesJson.apoios)) {
    resultado[apoioId] = avaliarCondicao(
      { operador: apoio.operador, condicoes: apoio.condicoes },
      respostas,
      hojeISO
    );
    // Marca de substituição (ex.: RSI → PSU): não altera o estado, só informa
    // a página de que, a partir da data indicada, vale o apoio substituto.
    if (apoio.substituido_por) {
      resultado[apoioId].substituidoPor = apoio.substituido_por;
      resultado[apoioId].substituidoAPartirDe = apoio.substituido_a_partir_de;
    }
  }
  return resultado;
}

// ── Próxima pergunta do assistente (proximaPergunta) ────────────────────────
// PR 11 da série "simulador universal" (simulador-universal.html). Função
// pura, testada em tests/test_avaliar_apoios_calculo.py. Recebe o mesmo
// dados/condicoes.json e as respostas dadas até agora; devolve o nome do
// campo a perguntar a seguir, ou null quando já não há nenhuma pergunta
// aplicável que ainda possa mudar um resultado.
//
// Regras (por esta ordem):
//   1. Só contam campos que aparecem em perguntasEmFalta de um apoio ainda
//      "indeterminado" — apoios já decididos (elegivel/inelegivel) não
//      contam, e um campo que já não pode mudar nada nunca é perguntado.
//   2. Só perguntas aplicáveis (aplicavel_se) ainda sem resposta. Um campo
//      cuja pergunta-mãe ainda não foi respondida "sobe" para a pergunta-mãe
//      (ex.: as perguntas da criança puxam tem_filhos_a_cargo); se a mãe já
//      foi respondida com outro valor, o campo simplesmente não se pergunta.
//   3. Escalões: o ecrã de situações (grupo sim/não) antes de tudo; depois
//      perguntas sobre o requerente, depois as da criança
//      (aplicavel_se em tem_filhos_a_cargo — referem-se sempre ao filho mais
//      novo), e os campos monetários (unidade em EUR) sempre no fim.
//   4. Dentro do escalão, o campo presente em mais apoios indeterminados (o
//      que mais ajuda a decidir); desempate estável pela ordem de
//      perguntas.yaml, nunca pela ordem das respostas.
//   0. Antes de ordenar: um campo com `depois_de` espera enquanto algum dos
//      campos listados ainda for candidato (ex.: os anos de residência só
//      depois da situação de residência — a quem tem nacionalidade
//      portuguesa, muitas vezes deixam de ser precisos). Nunca muda o que
//      se pergunta, só a ordem; se o filtro deixasse tudo de fora, ignora-se.

const CAMPO_FILHOS_A_CARGO = 'tem_filhos_a_cargo';

function respostaDada(respostas, campo) {
  const v = respostas[campo];
  return v !== undefined && v !== null && v !== '';
}

// Devolve o campo que de facto se deve perguntar para chegar a `campo`
// (o próprio, ou a pergunta-mãe ainda por responder), ou null se `campo`
// não é aplicável com as respostas actuais.
function campoAPerguntar(perguntas, respostas, campo) {
  const vistos = new Set();
  let atual = campo;
  for (;;) {
    if (vistos.has(atual)) return null; // ciclo — nunca deve acontecer (guardrail no compilador)
    vistos.add(atual);
    const def = perguntas[atual];
    if (!def) return null;
    const cond = def.aplicavel_se;
    if (!cond) return atual;
    if (!respostaDada(respostas, cond.campo)) {
      atual = cond.campo;
      continue;
    }
    return respostas[cond.campo] === cond.valor ? atual : null;
  }
}

function escalaoPergunta(def) {
  // O ecrã «O que se aplica a ti?» (grupo de perguntas sim/não) vem sempre
  // primeiro: decide de uma vez que apoios ficam de fora.
  if (def.grupo && def.tipo === 'categorica') return -1;
  if (def.unidade && String(def.unidade).indexOf('EUR') !== -1) return 2;
  if (def.aplicavel_se && def.aplicavel_se.campo === CAMPO_FILHOS_A_CARGO) return 1;
  return 0;
}

// Candidatos a perguntar já pela ordem das regras acima (o primeiro é a
// próxima pergunta).
function candidatosOrdenados(condicoesJson, respostas, hojeISO) {
  const perguntas = condicoesJson.perguntas || {};
  const ordem = Object.keys(perguntas);
  const avaliacao = avaliarApoios(condicoesJson, respostas, hojeISO);

  const contagem = {};
  for (const r of Object.values(avaliacao)) {
    if (r.estado !== 'indeterminado') continue;
    const candidatosDoApoio = new Set();
    (r.perguntasEmFalta || []).forEach(campo => {
      const alvo = campoAPerguntar(perguntas, respostas, campo);
      if (alvo && !respostaDada(respostas, alvo)) candidatosDoApoio.add(alvo);
    });
    candidatosDoApoio.forEach(c => { contagem[c] = (contagem[c] || 0) + 1; });
  }

  let candidatos = Object.keys(contagem);
  const semEspera = candidatos.filter(c =>
    !(perguntas[c].depois_de || []).some(antes => antes in contagem));
  if (semEspera.length) candidatos = semEspera;
  candidatos.sort((a, b) => {
    const ea = escalaoPergunta(perguntas[a]);
    const eb = escalaoPergunta(perguntas[b]);
    if (ea !== eb) return ea - eb;
    if (contagem[a] !== contagem[b]) return contagem[b] - contagem[a];
    return ordem.indexOf(a) - ordem.indexOf(b);
  });
  return { candidatos, todos: Object.keys(contagem) };
}

function proximaPergunta(condicoesJson, respostas, hojeISO) {
  const { candidatos } = candidatosOrdenados(condicoesJson, respostas, hojeISO);
  return candidatos.length ? candidatos[0] : null;
}

// Campos a mostrar juntos no próximo ecrã: a próxima pergunta e, se ela
// pertencer a um `grupo`, os outros campos do mesmo grupo que ainda sejam
// candidatos, pela ordem de perguntas.yaml. Lista vazia no fim.
function perguntasDoEcra(condicoesJson, respostas, hojeISO) {
  const perguntas = condicoesJson.perguntas || {};
  const { candidatos, todos } = candidatosOrdenados(condicoesJson, respostas, hojeISO);
  if (!candidatos.length) return [];
  const primeira = candidatos[0];
  const grupo = perguntas[primeira].grupo;
  if (!grupo) return [primeira];
  const ordem = Object.keys(perguntas);
  return ordem.filter(c =>
    c === primeira || (todos.indexOf(c) !== -1 && perguntas[c].grupo && perguntas[c].grupo.id === grupo.id));
}

// Etapa da pergunta para o indicador de progresso da página: 0 = sobre a
// pessoa, 1 = sobre o filho mais novo, 2 = rendimentos e poupanças. É o
// mesmo escalão que ordena as perguntas, por isso as etapas só avançam.
function etapaDaPergunta(def) {
  return Math.max(0, escalaoPergunta(def));
}

// PR 12: textos próprios (motivo_inelegivel, vindos dos dados) das folhas
// que fizeram o apoio falhar, pela ordem do apoio. Vazio quando nenhuma das
// folhas que falharam tem texto próprio — a página usa então a frase genérica.
function motivosQueExcluem(apoio, respostas, hojeISO) {
  hojeISO = hojeISO || new Date().toISOString().slice(0, 10);
  const motivos = [];
  const recolher = (c) => {
    if (avaliarCondicao(c, respostas, hojeISO).estado !== 'inelegivel') return;
    if (c.condicoes) { c.condicoes.forEach(recolher); return; }
    if (c.motivo_inelegivel && motivos.indexOf(c.motivo_inelegivel) === -1) motivos.push(c.motivo_inelegivel);
  };
  apoio.condicoes.forEach(recolher);
  return motivos;
}

// Campos respondidos que fizeram um apoio falhar — para a página explicar
// o "porquê" de um "Não tens direito" sem inventar texto: devolve os
// campos das condições de topo que ficaram "inelegivel", pela ordem em
// que aparecem no apoio.
function camposQueExcluem(apoio, respostas, hojeISO) {
  hojeISO = hojeISO || new Date().toISOString().slice(0, 10);
  const campos = [];
  const recolher = (c) => {
    if (c.condicoes) { c.condicoes.forEach(recolher); return; }
    const lista = c.tipo === 'formula'
      ? Object.keys(c).filter(k => k.indexOf('campo_') === 0).map(k => c[k])
      : [c.campo];
    lista.forEach(campo => {
      if (respostaDada(respostas, campo) && campos.indexOf(campo) === -1) campos.push(campo);
    });
  };
  apoio.condicoes.forEach(c => {
    if (avaliarCondicao(c, respostas, hojeISO).estado === 'inelegivel') recolher(c);
  });
  return campos;
}
