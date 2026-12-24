/* Atlas dos direitos: dados, câmara, interação e texto. A cena em WebGL2 está em atlas-cena.js; sem ela desenha-se tudo
   aqui, em 2D.
   Lê-se de fora para dentro: a situação da pessoa, os apoios e as condições. A subir a montanha: quem trata, o IAS e as leis.
   No cume, a Constituição. O verde-lima só marca o que mudou, e só o que já saiu em Diário da República larga luz pelo
   mapa. O céu e as estrelas são cenário.
   Abre parado: a câmara e a luz só andam em resposta a quem usa o mapa, ou com «Animar». A lista por baixo do mapa diz
   tudo o que ele diz e não precisa de canvas.
   Só lê data/atlas.json: não envia nada e não guarda nada no navegador. */
(function () {
  'use strict';
  const CFG = Object.assign({gl: true, forca: false, nivel: null}, window.ATLAS || {}); // para os testes
  const $ = id => document.getElementById(id),
    raiz = $('atlas'),
    tela = $('atlas-tela'),
    fita = $('atlas-fita'),
    g = tela.getContext ? tela.getContext('2d') : null,
    q = g ? fita.getContext('2d') : null,
    menos = window.matchMedia('(prefers-reduced-motion: reduce)'); // a pessoa pediu menos movimento
  const TAU = Math.PI * 2,
    DIA = 864e5,
    ALT = 250,
    LIMA = [205, 239, 106],
    CLARO = [226, 250, 241],
    MENTA = [120, 240, 200];

  // A ordem à volta da montanha põe lado a lado as áreas com mais ligações entre si
  const AREAS = {
    parentalidade: {nome: 'Parentalidade', curto: 'Parentalidade', cor: [255, 163, 168]},
    protecao: {nome: 'Proteção social', curto: 'Proteção social', cor: [126, 242, 160]},
    desemprego: {nome: 'Desemprego', curto: 'Desemprego', cor: [70, 230, 212]},
    carreira: {nome: 'Carreira e reforma', curto: 'Reforma', cor: [255, 209, 102]},
    incapacidade: {nome: 'Incapacidade', curto: 'Incapacidade', cor: [196, 184, 255]},
    doenca: {nome: 'Doença', curto: 'Doença', cor: [128, 204, 255]}
  };
  // nos textos, as áreas seguem a ordem das situações de vida
  const ORDEM = ['desemprego', 'doenca', 'parentalidade', 'incapacidade', 'carreira', 'protecao'],
    ANEL = {situacao: 'situacao', prestacao: 'apoio', direito: 'apoio', requisito: 'condicao', instituicao: 'quem', valor: 'quem', diploma: 'lei'},
    TIPOS = {situacao: 'Situação de vida', prestacao: 'Apoio', direito: 'Direito', requisito: 'Condição', instituicao: 'Quem trata', valor: 'Valor de referência', diploma: 'Lei'},
    GRUPOS = {situacao: 'Situações de vida', apoio: 'Apoios', condicao: 'Condições', valor: 'Valores de referência', quem: 'Quem trata', lei: 'Leis', cume: 'Constituição'},
    RELACOES = {
      GIVES_ACCESS_TO: ['Pode dar acesso a', 'Pode resultar de'],
      REQUIRES: ['Exige', 'É condição de'],
      CALCULATED_WITH: ['As contas usam', 'Entra nas contas de'],
      REGULATED_BY: ['Regulado por', 'Regula'],
      ADMINISTERED_BY: ['Quem trata', 'Trata de'],
      CAN_ACCUMULATE_WITH: ['Pode acumular com', 'Pode acumular com'],
      REPLACES: ['Substitui', 'Substituído por'],
      AMENDED_BY: ['Alterado por', 'Altera']
    };
  const RAIO = {condicao: 246, apoio: 372, situacao: 500};

  const css = (c, a) => 'rgba(' + c[0] + ',' + c[1] + ',' + c[2] + ',' + a + ')',
    prende = (x, a, b) => (x < a ? a : x > b ? b : x),
    mistura = (a, b, k) => a + (b - a) * k,
    suave = k => k * k * (3 - 2 * k),
    entre = (a, b, k) => [0, 1, 2].map(i => Math.round(mistura(a[i], b[i], k))),
    semAcento = s =>
      s
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase(),
    anel = n => (n.cume ? 'cume' : ANEL[n.tipo]),
    grupo = n => (n.tipo === 'valor' ? 'valor' : anel(n)); // o IAS está na encosta, mas não é quem trata
  const sorte = (s, n) => {
    let h = 2166136261 ^ n;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    h ^= h >>> 13;
    h = Math.imul(h, 1540483477);
    return ((h ^ (h >>> 15)) >>> 0) / 4294967296;
  };

  // ---------------------------------------------------------------- datas
  const MESES = 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro'.split(' '),
    partes = iso => iso.split('-').map(Number),
    curta = iso => iso.split('-').reverse().join('/'),
    longa = iso => partes(iso)[2] + ' de ' + MESES[partes(iso)[1] - 1] + ' de ' + partes(iso)[0],
    diaMes = iso => partes(iso)[2] + ' ' + MESES[partes(iso)[1] - 1].slice(0, 3);
  // O dia é sempre o de Lisboa, porque é a essa hora que as leis começam a aplicar-se. Se hoje-lisboa.js não chegar, faz-se
  // aqui a mesma conta: nunca a data do aparelho nem a da hora universal
  function hoje() {
    const h = window.tdHojeLisboa && window.tdHojeLisboa();
    if (h) return h.chave + '-' + String(h.dia).padStart(2, '0');
    const p = {};
    new Intl.DateTimeFormat('en-GB', {timeZone: 'Europe/Lisbon', year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(new Date()).forEach(x => (p[x.type] = x.value));
    return p.year + '-' + p.month + '-' + p.day;
  }

  // ---------------------------------------------------------------- estado
  const S = {
    nos: [],
    lig: [],
    eventos: [],
    por: new Map(),
    leis: {},
    quando: '', // o dia de Lisboa com que o mapa foi montado
    dias: [], // as alterações do período, juntas por dia, da mais antiga para a mais recente
    janela: 365,
    explora: 'situacao',
    sel: null,
    area: null,
    dia: null,
    visita: null, // número da paragem da visita guiada
    sobre: null, // debaixo do rato
    foco: null, // o que fica aceso; o resto apaga-se
    plano: 0,
    planoAlvo: 0,
    calmo: menos.matches, // sem voos nem luz a correr
    parado: true, // «Animar» desliga isto
    ritmo: 0, // velocidade do relógio da cena: 0 parado, 1 a andar
    t: 40, // relógio da cena, em segundos
    W: 0,
    H: 0,
    dpr: 1,
    pe: 110,
    pega: 0,
    nivel: CFG.nivel || 0, // 0 é o detalhe todo; sobe quando o aparelho não acompanha
    gl: false,
    cometas: [],
    ondas: [],
    choques: [],
    bandas: [],
    chamada: null,
    rever: 0,
    aberta: false, // painel do telemóvel aberto
    visivel: true,
    pronto: false,
    quadros: 0,
    acordado: 0, // desenha só até esta hora; depois fica a última imagem
    ultToque: 0
  };
  const cam = {yaw: 0.3, pitch: 0.4, dist: 950, x: 0, y: 62, z: 0, voo: null},
    tel = () => S.W < 820,
    escolhido = () => S.sel || S.area || S.dia || S.visita !== null;

  // ---------------------------------------------------------------- lugar de cada nó
  const serra = y => 180 * Math.pow(1 - prende(y, 0, ALT - 1) / ALT, 1.24) + 2.5,
    rugas = (y, a) =>
      1 +
      0.16 * Math.sin(3 * a + y * 0.012 + 0.6) * (1 - y / 300) +
      0.1 * Math.sin(5 * a - y * 0.021 + 2.1) +
      0.055 * Math.sin(9 * a + y * 0.035) +
      0.03 * Math.sin(14 * a - y * 0.05 + 1);
  const vizinhos = (n, soDoc) => n.liga.filter(l => !soDoc || l.doc).map(l => (l.a === n ? l.b : l.a));

  function dispoe() {
    const apoios = a => S.nos.filter(n => n.area === a && anel(n) === 'apoio'),
      peso = a => Math.max(1.7, apoios(a).length + 0.6),
      ordem = Object.keys(AREAS),
      soma = ordem.reduce((s, a) => s + peso(a), 0),
      meio = {};
    let ini = 0;
    ordem.forEach(a => {
      const w = (peso(a) / soma) * TAU,
        l = apoios(a);
      meio[a] = ini + w / 2;
      l.forEach((n, i) => {
        n.a = ini + ((i + 0.5) / l.length) * w;
      });
      ini += w;
    });
    // condições, leis e quem trata ficam do lado dos apoios a que se ligam
    const media = l => Math.atan2(l.reduce((s, n) => s + Math.sin(n.a), 0), l.reduce((s, n) => s + Math.cos(n.a), 0));
    S.nos.forEach(n => {
      if (n.a != null) return;
      const v = vizinhos(n).filter(x => anel(x) === 'apoio'),
        daArea = v.filter(x => x.area === n.area);
      n.a = n.tipo === 'situacao' || !v.length ? meio[n.area] : media(daArea.length ? daArea : v);
    });
    // num anel, dois vizinhos nunca ficam colados
    const separa = (l, min) => {
      l.forEach(n => {
        n.a = n.a0 = ((n.a % TAU) + TAU) % TAU;
      });
      for (let k = 0; k < 240; k++) {
        l.sort((x, y) => x.a - y.a);
        l.forEach((n, i) => {
          const m = l[(i + 1) % l.length],
            d = m.a - n.a + (i === l.length - 1 ? TAU : 0);
          if (d < min) {
            n.a -= (min - d) / 4;
            m.a += (min - d) / 4;
          }
          n.a += (n.a0 - n.a) * 0.03;
        });
      }
    };
    const nos = k => S.nos.filter(n => anel(n) === k);
    separa(nos('condicao'), 0.42);
    separa(nos('quem'), 0.9);
    separa(nos('lei'), 0.62);
    ['situacao', 'apoio', 'condicao', 'quem', 'lei', 'cume'].forEach(k => {
      nos(k)
        .sort((x, y) => x.a - y.a)
        .forEach((n, i) => {
          const par = i % 2;
          n.py = {situacao: 0, apoio: par ? 10 : 2, condicao: 2, quem: 62, lei: par ? 118 : 168, cume: ALT + 9}[k];
          n.r = RAIO[k] || (k === 'cume' ? 0 : serra(n.py) * rugas(n.py, n.a) + 16);
          n.rp = {situacao: 500, apoio: par ? 414 : 366, condicao: 284, quem: 208, lei: par ? 148 : 100, cume: 0}[k]; // de cima, a montanha fica rasa
          if (k === 'apoio') n.r += par ? 20 : -16;
        });
    });
    S.nos.forEach(n => {
      n.fase = sorte(n.id, 1);
      Object.assign(n, {tom: n.cume ? CLARO : AREAS[n.area].cor, foc: 1, calor: 0, cor: LIMA, tapa: 0, rot: 0, giro: n.fase * 6, mud: 0, pend: false});
    });
  }
  function poe_nos() {
    const pl = suave(S.plano);
    S.nos.forEach(n => {
      const r = mistura(n.r, n.rp, pl),
        o = n.tipo === 'situacao' || anel(n) === 'apoio' ? Math.sin(S.t * 0.5 + n.fase * 40) * 2.6 : 0;
      n.x = Math.cos(n.a) * r;
      n.y = (n.py + o) * (1 - pl);
      n.z = Math.sin(n.a) * r;
    });
  }

  // ---------------------------------------------------------------- cena em WebGL2, se o aparelho a tiver
  const C = window.AtlasCena,
    PAL = new Float32Array(24);
  let cena = null;
  function criaCena() {
    // a poeira e o chão são verdes, com um tom da área que está desse lado
    const verdes = [
      [16, 128, 118],
      [20, 170, 140],
      [40, 200, 150],
      [18, 140, 128]
    ];
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * TAU,
        perto = S.nos.filter(n => anel(n) === 'apoio').sort((x, y) => Math.cos(y.a - a) - Math.cos(x.a - a))[0];
      PAL.set(
        entre(verdes[k % 4], perto.tom, 0.26).map(x => x / 255),
        k * 3
      );
    }
    try {
      cena = C && CFG.gl ? C.cria($('atlas-cena'), {alt: ALT, raio: (y, a) => serra(y) * rugas(y, a), pal: PAL, forca: CFG.forca, perdeu: () => acorda()}) : null;
    } catch {
      cena = null;
    }
  }

  // ---------------------------------------------------------------- câmara
  const T = {}; // resultado de uma projeção passageira
  let cY = 1,
    sY = 0,
    cP = 1,
    sP = 0,
    F = 900,
    D = 950,
    cx = 0,
    cy = 0;
  function lente() {
    const tele = 1 + S.plano * 3,
      p = mistura(cam.pitch, Math.PI / 2, suave(S.plano));
    cY = Math.cos(cam.yaw);
    sY = Math.sin(cam.yaw);
    cP = Math.cos(p);
    sP = Math.sin(p);
    F = 900 * tele;
    D = cam.dist * tele;
    const R = palco(),
      k = cx && !S.calmo ? 0.16 : 1;
    cx += (R.x - cx) * k;
    cy += (R.y - cy) * k;
  }
  // O retângulo que os botões e o painel deixam livre
  function palco() {
    if (tel()) {
      const topo = S.aberta ? 48 : 84,
        pe = S.aberta ? S.H * 0.56 : S.pe + S.pega + 54,
        h = Math.max(120, S.H - pe - topo);
      return {x: S.W / 2, y: topo + h * mistura(0.46, 0.5, S.plano), w: S.W, h: h, topo: topo};
    }
    const w = S.W - 340,
      h = S.H - S.pe - 16 - (S.W < 1420 ? 52 : 0); // nos ecrãs médios, os botões ficam em baixo
    return {x: w / 2, y: 16 + h * mistura(0.5, 0.53, S.plano), w: w, h: h, topo: 16};
  }
  function projeta(n, x, y, z) {
    x -= cam.x;
    y -= mistura(cam.y, 0, S.plano);
    z -= cam.z;
    const X = x * cY - z * sY,
      Z = x * sY + z * cY,
      d = y * sP + Z * cP,
      s = F / Math.max(60, D - d);
    n.sx = cx + X * s;
    n.sy = cy - (y * cP - Z * sP) * s;
    n.s = s;
    n.d = d;
    n.Z = Z + cam.x * sY + cam.z * cY; // à frente (positivo) ou atrás do eixo da montanha
    return n;
  }
  const emPe = () => tel() || palco().h > palco().w, // palco mais alto do que largo: vê-se mais de cima e mais de perto
    inclina = () => (emPe() ? 0.6 : 0.4);
  function distBase() {
    const a = S.aberta;
    S.aberta = false;
    const p = palco();
    S.aberta = a;
    if (S.planoAlvo) return prende((900 * 2 * (RAIO.situacao + 42)) / Math.min(p.w, p.h), 560, 2600); // de cima, cabe o mapa todo
    return prende((900 * 1130) / Math.max(Math.min(p.w * (emPe() ? 1.5 : 1), p.h * 1.7), 260), 560, 2100);
  }
  // Quem mexe na câmara manda: pára o voo
  function toma() {
    cam.voo = null;
    S.ultToque = performance.now();
    acorda();
  }
  const perto = (a, b) => a + Math.round((b - a) / TAU) * TAU; // o mesmo ângulo, pelo caminho mais curto
  function voa(o) {
    const de = {x: cam.x, y: cam.y, z: cam.z, dist: cam.dist, pitch: cam.pitch, yaw: cam.yaw};
    if (o.yaw != null) o.yaw = perto(o.yaw, cam.yaw);
    cam.voo = {t0: performance.now(), dur: S.calmo ? 1 : 900, de: de, para: Object.assign({}, cam.voo ? cam.voo.para : de, o)};
    acorda();
  }
  // f < 1 aproxima. Cliques seguidos somam-se
  const zoom = f => voa({dist: prende((cam.voo ? cam.voo.para.dist : cam.dist) * f, 300, 3000)});
  function centra() {
    voa({x: 0, y: 62, z: 0, dist: distBase(), pitch: inclina()});
  }
  // Põe um grupo de nós à frente da montanha e procura o centro e a distância em que cabem todos no palco, com os nomes
  let olhar = null;
  function olha(nos, frente) {
    olhar = [nos, frente];
    const l = nos.filter(n => !n.cume),
      base = distBase();
    if (!l.length) return voa({x: 0, y: S.planoAlvo ? 0 : 190, z: 0, dist: base * 0.62, pitch: 0.24});
    const antes = Object.assign({}, cam),
      plano = S.plano,
      centro = [cx, cy],
      deCima = S.planoAlvo,
      sitio = l.map(n => [Math.cos(n.a) * (deCima ? n.rp : n.r), deCima ? 0 : n.py, Math.sin(n.a) * (deCima ? n.rp : n.r)]),
      m = k => sitio.reduce((s, p) => s + p[k], 0) / l.length,
      t = tel(),
      a = frente ? frente.a : Math.atan2(m(2), m(0));
    S.plano = deCima;
    const R = palco(),
      folga = {x: Math.min(R.w * 0.2, t ? 72 : 100), cima: t ? 16 : 124, baixo: t ? 34 : 44};
    Object.assign(cam, {x: m(0), y: m(1), z: m(2), dist: base, pitch: t ? 0.52 : 0.38, yaw: Math.PI / 2 - a + 0.16});
    for (let i = 0; i < 14; i++) {
      lente();
      cx = R.x;
      cy = R.y;
      let x0 = 1e9,
        x1 = -1e9,
        y0 = 1e9,
        y1 = -1e9;
      sitio.forEach(p => {
        projeta(T, p[0], p[1], p[2]);
        x0 = Math.min(x0, T.sx);
        x1 = Math.max(x1, T.sx);
        y0 = Math.min(y0, T.sy);
        y1 = Math.max(y1, T.sy);
      });
      const s = F / D,
        dx = ((x0 + x1) / 2 - R.x) / s,
        dy = ((y0 + y1) / 2 - (R.topo + (R.h + folga.cima - folga.baixo) / 2)) / s;
      cam.x += dx * cY + dy * sY * sP;
      cam.y -= dy * cP;
      cam.z += -dx * sY + dy * cY * sP;
      cam.dist = prende(cam.dist * mistura(1, Math.max((x1 - x0) / (R.w - 2 * folga.x), (y1 - y0) / (R.h - folga.cima - folga.baixo)), 0.6), t ? 420 : 440, base * 1.7);
    }
    const para = {x: cam.x, y: cam.y, z: cam.z, dist: cam.dist, pitch: cam.pitch, yaw: cam.yaw};
    Object.assign(cam, antes);
    S.plano = plano;
    [cx, cy] = centro;
    voa(para);
  }

  // ---------------------------------------------------------------- luz que corre
  function cometa(a, b, cor, forca, fim) {
    if (S.calmo || S.cometas.length > 80) return;
    const d = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z);
    S.cometas.push({a: a, b: b, cor: cor, forca: forca, t0: S.t, dur: 0.7 + d / 560, sobe: 26 + d * 0.2, fim: fim});
  }
  function onda(n, cor, forca) {
    if (S.calmo) return;
    n.calor = Math.min(1.3, n.calor + 0.45 + forca * 0.6);
    n.cor = cor;
    S.ondas.push({n: n, cor: cor, t0: S.t, f: forca});
  }
  function choque(n, cor, forca) {
    S.choques.push({x: n.x, z: n.z, t0: S.t, cor: cor, f: forca});
    if (S.choques.length > 8) S.choques.shift();
  }
  // Da situação ao apoio, e do apoio às condições e às leis: na cor da área, porque nada mudou
  function percurso(n) {
    const de = vizinhos(n).filter(x => x.tipo === 'situacao'),
      para = n.liga.filter(l => l.doc && l.a === n && (l.tipo === 'REQUIRES' || l.tipo === 'REGULATED_BY')).map(l => l.b),
      segue = () => {
        onda(n, n.tom, 0.35);
        para.forEach(x => cometa(n, x, n.tom, 0.35, () => onda(x, n.tom, 0.2)));
      };
    if (!de.length) segue();
    de.forEach((x, i) => cometa(x, n, n.tom, 0.45, i ? null : segue));
  }
  // Uma alteração publicada desce do cume, passa pela lei que a traz, se estiver no mapa, e chega ao que mudou.
  // O que ainda não saiu em Diário da República nunca larga luz.
  function larga(ev) {
    if (ev.estado !== 'confirmada') return;
    const cume = S.por.get('constituicao'),
      chega = de =>
        ev.nos
          .filter(n => n !== de)
          .forEach(n =>
            cometa(de, n, LIMA, 0.95, () => {
              onda(n, LIMA, 0.55);
              choque(n, LIMA, 0.4);
            })
          );
    if (!S.calmo) S.bandas.push({t0: S.t, cor: LIMA});
    if (!ev.de) return chega(cume);
    cometa(cume, ev.de, LIMA, 0.8, () => {
      onda(ev.de, LIMA, 0.7);
      chega(ev.de);
    });
  }

  // ---------------------------------------------------------------- legenda junto ao nó
  function chama(n, cor, tit, sub, num) {
    const dur = 5400;
    S.chamada = {n: n, t0: performance.now(), dur: dur, cor: cor, tit: tit, sub: sub, num: num};
    acorda(1800);
    clearTimeout(S.sai);
    S.sai = setTimeout(() => acorda(700), dur - 500); // enquanto se lê, nada se desenha
  }
  const chamaMudanca = (ev, n, mais) =>
    chama(n, ev.estado === 'confirmada' ? LIMA : CLARO, ev.titulo, ev.fonte + (mais ? ' · mais ' + plural(mais, 'alteração', 'alterações') : ''), ev.estado === 'confirmada' ? curta(ev.data) : 'Por publicar');

  // ---------------------------------------------------------------- o que fica aceso
  function luzDe(n) {
    const s = new Set([n]);
    vizinhos(n).forEach(v => {
      s.add(v);
      if (n.tipo === 'situacao' && anel(v) === 'apoio') vizinhos(v, true).forEach(w => w.tipo !== 'valor' && s.add(w));
    });
    return s;
  }
  function foca() {
    const n = S.sel || S.sobre;
    if (n) S.foco = luzDe(n);
    else if (S.area) {
      S.foco = new Set();
      S.nos.forEach(x => {
        if (x.area !== S.area || x.cume) return;
        S.foco.add(x);
        vizinhos(x, true).forEach(v => S.foco.add(v));
      });
    } else if (S.dia) S.foco = new Set(S.dia.ev.flatMap(e => e.nos.concat(e.de || [])));
    else if (S.visita !== null) S.foco = new Set(S.nos.filter(PARAGENS[S.visita].quais));
    else S.foco = null;
    acorda();
  }
  function acende(l) {
    const f = S.foco,
      n = S.sel || S.sobre;
    if (!f) return 1;
    if (n && (l.a === n || l.b === n)) return 2.4;
    if (f.has(l.a) && f.has(l.b)) return n && n.tipo !== 'situacao' ? 0.7 : 1.7;
    return 0.13;
  }

  // ---------------------------------------------------------------- pintura
  // Desenhos pequenos que se repetem ficam guardados como imagem, ao tamanho exato. Cada guarda recomeça quando passa de
  // 6 milhões de píxeis (24 MB)
  const selos = new Map(),
    letras = new Map(),
    esvazia = m => {
      m.clear();
      m.px = 0;
    },
    guarda = (m, k, c) => {
      if ((m.px || 0) + c.width * c.height > 6e6) esvazia(m);
      m.px = (m.px || 0) + c.width * c.height;
      m.set(k, c);
      return c;
    },
    grosso = cor => cor.map(x => Math.min(255, Math.round(x / 16) * 16));
  function brilho(cor, r) {
    const p = r < 14 ? 1 : r < 40 ? 2 : 8;
    r = Math.max(1, Math.round(r / p)) * p;
    cor = grosso(cor);
    const k = cor + '|' + r;
    let c = selos.get(k);
    if (c) return c;
    c = document.createElement('canvas');
    c.width = c.height = 2 * Math.ceil(r * S.dpr) + 1;
    const x = c.getContext('2d'),
      f = x.createRadialGradient(0, 0, 0, 0, 0, r),
      w = cor.map(v => Math.min(255, v + 90));
    x.setTransform(S.dpr, 0, 0, S.dpr, c.width / 2, c.height / 2);
    f.addColorStop(0, css(w, 1));
    f.addColorStop(0.13, css(w, 0.95));
    f.addColorStop(0.2, css(cor, 0.55));
    f.addColorStop(0.42, css(cor, 0.16));
    f.addColorStop(1, css(cor, 0));
    x.fillStyle = f;
    x.fillRect(-r, -r, 2 * r, 2 * r);
    return guarda(selos, k, c);
  }
  function carimba(c, x, y) {
    const e = S.dpr;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(c, Math.round(x * e - c.width / 2), Math.round(y * e - c.height / 2));
    g.setTransform(e, 0, 0, e, 0, 0);
  }
  // Cada texto é uma imagem guardada, feita ao tamanho exato do ecrã. «modo»: contorno escuro (nomes), nada, ou luz à volta
  function letreiro(txt, tam, peso, cor, modo) {
    const k = txt + '|' + tam + '|' + peso + '|' + cor + '|' + (modo || '');
    let c = letras.get(k);
    if (c) return c;
    const f = peso + ' ' + tam + 'px "TD Titulos", system-ui, -apple-system, "Segoe UI", sans-serif',
      e = S.dpr,
      m = modo === 'luz' ? 14 : 5;
    c = document.createElement('canvas');
    let x = c.getContext('2d');
    x.font = f;
    c.width = Math.ceil((x.measureText(txt).width + 2 * m) * e);
    c.height = Math.ceil((tam * 1.5 + 2 * m - 4) * e);
    c.w = c.width / e;
    c.h = c.height / e;
    c.m = m;
    x = c.getContext('2d');
    x.scale(e, e);
    x.font = f;
    x.lineJoin = 'round';
    const y = Math.round((c.h / 2 + tam * 0.34) * e) / e;
    if (!modo) {
      x.lineWidth = 4;
      x.strokeStyle = 'rgba(2,20,18,.86)';
      x.strokeText(txt, m, y);
    } else if (modo === 'luz') {
      x.shadowColor = cor;
      x.shadowBlur = 11 * e;
    }
    x.fillStyle = cor;
    x.fillText(txt, m, y);
    return guarda(letras, k, c);
  }
  // «parte» mostra só o início: o texto a ser escrito
  function escreve(c, x, y, parte) {
    const e = S.dpr,
      w = parte == null ? c.width : Math.round(c.width * prende(parte, 0, 1));
    if (w < 1) return;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.drawImage(c, 0, 0, w, c.height, Math.round(x * e), Math.round(y * e), w, c.height);
    g.setTransform(e, 0, 0, e, 0, 0);
  }
  function curva(a, b, sobe, u, o) {
    const v = 1 - u,
      mx = (a.x + b.x) / 2,
      mz = (a.z + b.z) / 2,
      k = sobe < 0 ? 1 : 1.12,
      my = (a.y + b.y) / 2 + Math.max(0, sobe) * (1 - S.plano);
    return projeta(
      o,
      v * v * a.x + 2 * u * v * mx * k + u * u * b.x,
      v * v * a.y + 2 * u * v * my + u * u * b.y,
      v * v * a.z + 2 * u * v * mz * k + u * u * b.z
    );
  }
  // «n» arcos iguais à volta de um ponto, num só traço
  function arcos(x, y, r, de, n, l) {
    g.beginPath();
    for (let k = 0; k < n; k++) {
      const w = de + (k * TAU) / n;
      g.moveTo(x + Math.cos(w) * r, y + Math.sin(w) * r);
      g.arc(x, y, r, w, w + l);
    }
    g.stroke();
  }

  // ---------------------------------------------------------------- detalhe
  // A imagem tem sempre a resolução do ecrã, até «denso» píxeis por ponto e «teto» píxeis ao todo. Para aliviar um
  // aparelho lento tiram-se efeitos. «alvo» é o tempo por imagem, em ms, a partir do qual se desce um degrau
  const NIVEIS = [
      {denso: 2, teto: 9e6, poeira: 900, estrelas: 520, brilho: 5, simples: 0, alvo: 23},
      {denso: 1.75, teto: 6e6, poeira: 600, estrelas: 420, brilho: 5, simples: 0, alvo: 27},
      {denso: 1.5, teto: 4e6, poeira: 300, estrelas: 320, brilho: 4, simples: 1, alvo: 36},
      {denso: 1.5, teto: 3e6, poeira: 0, estrelas: 220, brilho: 3, simples: 1, alvo: 44, calma: true},
      {denso: 1.25, teto: 2.2e6, poeira: 0, estrelas: 140, brilho: 3, simples: 2, alvo: 70, calma: true}
    ],
    NIVEIS_2D = [
      {estrelas: 110, curvas: 1, alvo: 30},
      {estrelas: 60, curvas: 2, alvo: 46, calma: true},
      {estrelas: 0, curvas: 3, alvo: 1e9, calma: true}
    ],
    niveis = () => (S.gl ? NIVEIS : NIVEIS_2D),
    nivel = () => niveis()[Math.min(S.nivel, niveis().length - 1)];

  // ---------------------------------------------------------------- ligações, nós e luz: iguais em WebGL2 e em 2D
  const MAX_FITAS = 400,
    MAX_ORBES = 260,
    FITAS = C ? new Float32Array(C.FITA * MAX_FITAS) : null,
    ORBES = C ? new Float32Array(C.ORBE * MAX_ORBES) : null,
    ONDAS = C ? new Float32Array(C.ONDAS * 4) : null,
    ONDA_COR = C ? new Float32Array(C.ONDAS * 3) : null,
    BANDAS = C ? new Float32Array(C.BANDAS * 4) : null;
  let nFitas = 0,
    nOrbes = 0,
    nIcones = 0;
  // modo 0: ligação (com «tracos», só junta temas); 1: cometa; 2: coluna de luz
  function feixe(a, b, cor, alfa, o) {
    if (alfa < 0.008) return;
    if (!S.gl) return feixe2D(a, b, cor, alfa, o);
    if (nFitas >= MAX_FITAS) return;
    FITAS.set(
      [a.x, a.y, a.z, b.x, b.y, b.z, cor[0] / 255, cor[1] / 255, cor[2] / 255, alfa, o.sobe == null ? -1 : o.sobe, o.larg || 1, o.modo || 0, o.fase || 0, o.x0 || 1, o.x1 || 0, o.vel || 0, 0],
      nFitas++ * C.FITA
    );
  }
  function feixe2D(a, b, cor, alfa, o) {
    const sobe = o.sobe == null ? -1 : o.sobe,
      n = 12;
    g.strokeStyle = css(cor, 1);
    g.globalAlpha = Math.min(0.9, alfa);
    if (!o.modo) {
      g.lineWidth = (o.larg || 1) * 1.05;
      if (o.x1) g.setLineDash([3, 5]);
      g.beginPath();
      g.moveTo(a.sx, a.sy);
      for (let i = 1; i <= n; i++) {
        curva(a, b, sobe, i / n, T);
        g.lineTo(T.sx, T.sy);
      }
      g.stroke();
      g.setLineDash([]);
      if (o.x1 || S.parado) return;
      curva(a, b, sobe, (S.t * o.vel + o.fase) % 1, T);
      g.globalAlpha = Math.min(1, alfa * 2.2);
      carimba(brilho(cor, 6), T.sx, T.sy);
    } else if (o.modo === 1) {
      const passos = 9;
      g.lineWidth = o.larg * 0.8;
      for (let i = 0; i < passos; i++) {
        const u0 = o.x0 - (o.x1 * (i + 1)) / passos,
          u1 = o.x0 - (o.x1 * i) / passos;
        if (u1 <= 0) break;
        g.globalAlpha = Math.min(1, alfa * Math.pow(1 - i / passos, 1.6));
        g.beginPath();
        curva(a, b, sobe, Math.max(0, u0), T);
        g.moveTo(T.sx, T.sy);
        curva(a, b, sobe, u1, T);
        g.lineTo(T.sx, T.sy);
        g.stroke();
        if (!i) carimba(brilho(cor, 11), T.sx, T.sy);
      }
    } else {
      projeta(T, b.x, b.y, b.z);
      const f = g.createLinearGradient(a.sx, a.sy, T.sx, T.sy);
      f.addColorStop(0, css(cor, 0.8));
      f.addColorStop(1, css(cor, 0));
      g.strokeStyle = f;
      g.lineWidth = o.larg * a.s;
      g.beginPath();
      g.moveTo(a.sx, a.sy);
      g.lineTo(T.sx, T.sy);
      g.stroke();
    }
  }
  // tipo 0 apoio, 1 condição, 2 situação, 3 halo de uma lei ou de quem trata, 4 cume
  function orbe(n, tam, tipo, vida) {
    if (vida < 0.008) return;
    const mud = n.mud * 0.62 * (0.86 + 0.14 * Math.sin(S.t * 2 + n.fase * 9)),
      calor = Math.max(n.calor, mud),
      cor = n.calor > mud ? n.cor : LIMA;
    if (!S.gl) return orbe2D(n, tam, tipo, vida, calor, cor);
    if (nOrbes >= MAX_ORBES - 60) return;
    ORBES.set(
      [n.x, n.y, n.z, tam, n.tom[0] / 255, n.tom[1] / 255, n.tom[2] / 255, tipo, cor[0] / 255, cor[1] / 255, cor[2] / 255, Math.min(1.1, calor), vida, n.fase, 0],
      nOrbes++ * C.ORBE
    );
  }
  function orbe2D(n, tam, tipo, vida, calor, cor) {
    const r = tam * prende(n.s, 0.55, 1.9) * 0.5;
    g.globalAlpha = Math.min(1, vida * (tipo > 2 ? 0.5 : 1));
    carimba(brilho(n.tom, tipo === 0 ? r * 0.78 : tipo === 4 ? r * 0.42 : r * 0.7), n.sx, n.sy);
    if (calor > 0.05) {
      g.globalAlpha = Math.min(1, vida * calor);
      carimba(brilho(cor, Math.min(60, r * 0.9)), n.sx, n.sy);
    }
    g.strokeStyle = css(n.tom, 1);
    g.globalAlpha = Math.min(1, vida);
    if (tipo === 1) {
      g.lineWidth = 1.4;
      arcos(n.sx, n.sy, r * 0.44, 0, 1, TAU);
    } else if (tipo === 2) {
      g.lineWidth = 1.8;
      arcos(n.sx, n.sy, r * 0.32, 0, 1, TAU);
      g.lineWidth = 1.2;
      arcos(n.sx, n.sy, r * 0.5, S.t * 0.45, 3, 1.2);
    }
  }
  const ICONE = {lei: 0, quem: 1, cume: 2, onda: 3, valor: 4};
  function icone(n, tipo, cor, vida, giro, forca) {
    if (vida < 0.02) return;
    if (!S.gl) return icone2D(n, tipo, cor, vida, giro, forca);
    if (nOrbes + nIcones >= MAX_ORBES) return;
    ORBES.set([n.x, n.y, n.z, 0, cor[0] / 255, cor[1] / 255, cor[2] / 255, ICONE[tipo], giro, 0, 0, 0, vida, forca || 0, 0], (nOrbes + nIcones++) * C.ORBE);
  }
  function icone2D(n, tipo, cor, vida, giro, forca) {
    const s = prende(n.s, 0.74, 1.7);
    g.globalAlpha = vida;
    g.strokeStyle = css(cor, 1);
    if (tipo === 'onda') {
      g.globalAlpha = vida * Math.pow(1 - giro, 1.6);
      g.lineWidth = 1.6;
      return arcos(n.sx, n.sy, (5 + giro * (15 + forca * 20)) * s, 0, 1, TAU);
    }
    if (tipo === 'cume') {
      g.lineWidth = 1.5;
      [31, 41, 52].forEach((r, i) => {
        g.strokeStyle = css([[108, 255, 200], CLARO, [40, 214, 178]][i], 1);
        g.beginPath();
        g.ellipse(n.sx, n.sy, r * n.s, r * n.s * (0.3 + 0.12 * i), 0.5 * i + S.t * (i === 1 ? -0.16 : 0.12), 0, 5.35);
        g.stroke();
      });
      return;
    }
    const lados = tipo === 'lei' ? 6 : 40;
    g.lineWidth = 1.6;
    g.fillStyle = 'rgba(3,30,27,.86)';
    g.beginPath();
    for (let i = 0; i <= lados; i++) g[i ? 'lineTo' : 'moveTo'](n.sx + Math.cos(giro + (i / lados) * TAU) * 9.4 * s, n.sy + Math.sin(giro + (i / lados) * TAU) * 9.4 * s);
    g.fill();
    g.stroke();
    g.fillStyle = css(entre(cor, [255, 255, 255], 0.45), 1);
    if (tipo === 'valor') return [-3.1, 1.1].forEach(y => g.fillRect(n.sx - 4.2 * s, n.sy + y * s, 8.4 * s, 2 * s));
    g.beginPath();
    g.arc(n.sx, n.sy, 2.6 * s, 0, TAU);
    g.fill();
  }
  const aceso = n => 0.16 + 0.84 * n.foc;
  function ligacoes() {
    nFitas = nOrbes = nIcones = 0;
    S.lig.forEach(l => {
      const v = acende(l) * (S.gl ? 1 : 1 - 0.6 * Math.max(l.a.tapa, l.b.tapa));
      feixe(l.a, l.b, l.tom, (l.doc ? 0.46 : l.a.cume ? 0.3 : 0.24) * v, {
        sobe: l.sobe,
        larg: l.doc ? 1.35 : 0.9,
        x0: 1.2,
        x1: l.doc ? 0 : l.tracos,
        vel: 0.1 + l.fase * 0.07,
        fase: l.fase
      });
    });
    S.nos.forEach(n => {
      if (n.tipo !== 'situacao') return;
      feixe(n, {x: n.x, y: n.y + 78 * (1 - S.plano), z: n.z}, n.tom, aceso(n) * 0.26 * (1 - S.plano), {modo: 2, larg: 4, fase: n.fase});
    });
    S.cometas.forEach(c => {
      const u = prende((S.t - c.t0) / c.dur, 0, 1);
      if (u > 0) feixe(c.a, c.b, c.cor, 0.75 + c.forca * 0.6, {modo: 1, sobe: c.sobe, larg: 2.6 + c.forca * 3.6, x0: mistura(u, suave(u), 0.6), x1: 0.34});
    });
    S.nos.forEach(n => {
      const v = aceso(n) * (S.gl ? 1 : 1 - 0.8 * n.tapa),
        k = anel(n);
      if (k === 'apoio') orbe(n, (3.3 + n.peso * 0.8) * 10.5, 0, v);
      else if (k === 'condicao') orbe(n, 25 + n.peso * 1.6, 1, v);
      else if (k === 'situacao') orbe(n, 56, 2, v * 1.05);
      else if (k === 'cume') orbe(n, 300, 4, v * (0.9 + n.calor * 0.3));
      else orbe(n, 58, 3, v * 0.85);
    });
    S.nos
      .filter(n => anel(n) === 'lei' || anel(n) === 'quem' || n.cume)
      .sort((a, b) => a.d - b.d)
      .forEach(n => icone(n, grupo(n), n.calor > 0.08 ? entre(n.tom, n.cor, Math.min(1, n.calor)) : n.tom, aceso(n) * (1 - 0.86 * n.tapa), n.giro));
    S.ondas.forEach(o => icone(o.n, 'onda', o.cor, 1, prende((S.t - o.t0) / 0.95, 0, 1), o.f));
  }
  // A montanha fica entre este nó e a câmara?
  function tapado(n) {
    const tx = sY * cP * D + cam.x - n.x,
      ty = sP * D + mistura(cam.y, 0, S.plano) - n.y,
      tz = cY * cP * D + cam.z - n.z,
      l = Math.sqrt(tx * tx + ty * ty + tz * tz);
    for (let k = 1; k <= 14; k++) {
      const u = (k * 26) / l,
        y = n.y + ty * u;
      if (y > ALT) return false;
      if (y >= 0 && Math.hypot(n.x + tx * u, n.z + tz * u) < serra(y) * 0.92) return true;
    }
    return false;
  }
  // Leva um valor até ao alvo, no mesmo tempo com 30 ou com 120 imagens por segundo. Perto do alvo fica nele: é o que
  // deixa o desenho parar com tudo no sítio
  let passou = 16, // desde a imagem anterior, em ms
    mexe = false; // há transições a meio
  function chega(v, alvo, ms) {
    if (S.calmo || !S.quadros) return alvo;
    v += (alvo - v) * (1 - Math.exp(-passou / ms));
    if (Math.abs(alvo - v) < 0.02) return alvo;
    mexe = true;
    return v;
  }
  function projetaTudo() {
    lente();
    S.nos.forEach(n => {
      projeta(n, n.x, n.y, n.z);
      if (!n.cume) n.tapa = chega(n.tapa, S.plano < 0.6 && tapado(n) ? 1 : 0, 110);
    });
  }

  // ---------------------------------------------------------------- com WebGL2
  function pintaGL() {
    projetaTudo();
    ligacoes();
    ONDAS.fill(0);
    S.choques.forEach((c, i) => {
      ONDAS.set([c.x, c.z, c.t0, c.f], i * 4);
      ONDA_COR.set([c.cor[0] / 255, c.cor[1] / 255, c.cor[2] / 255], i * 3);
    });
    BANDAS.fill(-99);
    S.bandas.slice(-C.BANDAS).forEach((b, i) => BANDAS.set([b.t0, b.cor[0] / 255, b.cor[1] / 255, b.cor[2] / 255], i * 4));
    const pl = suave(S.plano),
      N = nivel();
    cena.quadro({
      rot: [cY, sY, cP, sP],
      len: [F, D, cx, cy],
      cam: [cam.x, mistura(cam.y, 0, S.plano), cam.z],
      t: S.t,
      anda: S.parado ? 0 : 1, // a luz só corre pelas linhas com o mapa animado
      pl: pl,
      foco: S.foco ? 0.55 : 1,
      aneis: ['condicao', 'apoio', 'situacao'].map(k => mistura(RAIO[k], {condicao: 284, apoio: 390, situacao: 500}[k], pl)),
      ondas: ONDAS,
      ondaCor: ONDA_COR,
      bandas: BANDAS,
      fitas: FITAS,
      nFitas: nFitas,
      orbes: ORBES,
      nOrbes: nOrbes,
      nIcones: nIcones,
      poeira: N.poeira,
      estrelas: N.estrelas,
      brilho: N.brilho,
      simples: N.simples
    });
    g.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    g.globalAlpha = 1;
    g.clearRect(0, 0, S.W, S.H);
    porCima();
  }

  // ---------------------------------------------------------------- sem WebGL2: tudo em 2D
  const ENCOSTA = [
      [0, [6, 62, 57]],
      [0.26, [15, 118, 110]],
      [0.56, [32, 200, 160]],
      [0.84, [130, 246, 188]],
      [1, [232, 255, 240]]
    ],
    PTS = 56,
    CURVAS = [];
  for (let i = 0; i < 17; i++) {
    const h = i / 16,
      y = 3 + Math.pow(h, 0.94) * (ALT - 14),
      p = new Float32Array(PTS * 2);
    let k = 0;
    while (k < ENCOSTA.length - 2 && h > ENCOSTA[k + 1][0]) k++;
    for (let n = 0; n < PTS; n++) {
      const a = (n / PTS) * TAU,
        r = serra(y) * rugas(y, a);
      p[n * 2] = Math.cos(a) * r;
      p[n * 2 + 1] = Math.sin(a) * r;
    }
    CURVAS.push({y: y, p: p, cor: entre(ENCOSTA[k][1], ENCOSTA[k + 1][1], (h - ENCOSTA[k][0]) / (ENCOSTA[k + 1][0] - ENCOSTA[k][0]))});
  }
  let fundo = null;
  function pintaFundo() {
    fundo = null;
    if (S.gl) return;
    // nebulosas: manchas de cor, feitas em ponto pequeno porque são difusas
    const c = document.createElement('canvas'),
      w = (c.width = Math.max(1, (S.W / 4) | 0)),
      h = (c.height = Math.max(1, (S.H / 4) | 0)),
      x = c.getContext('2d');
    x.fillStyle = '#031613';
    x.fillRect(0, 0, w, h);
    x.globalCompositeOperation = 'lighter';
    [
      [0.16, 0.2, 0.26, '10,120,104'],
      [0.82, 0.16, 0.22, '16,140,100'],
      [0.6, 0.66, 0.26, '8,96,92'],
      [0.1, 0.84, 0.22, '60,120,40'],
      [0.44, 0.36, 0.2, '20,160,130']
    ].forEach((m, k) => {
      for (let i = 0; i < 12; i++) {
        const a = sorte('n' + k, i) * TAU,
          d = Math.sqrt(sorte('d' + k, i)) * m[2] * 1.3,
          X = (m[0] + Math.cos(a) * d) * w,
          Y = m[1] * h + Math.sin(a) * d * w * 0.55,
          R = m[2] * w * (0.25 + 0.75 * sorte('r' + k, i)),
          r = x.createRadialGradient(X, Y, 0, X, Y, R);
        r.addColorStop(0, 'rgba(' + m[3] + ',.08)');
        r.addColorStop(0.5, 'rgba(' + m[3] + ',.03)');
        r.addColorStop(1, 'rgba(' + m[3] + ',0)');
        x.fillStyle = r;
        x.fillRect(X - R, Y - R, 2 * R, 2 * R);
      }
    });
    fundo = document.createElement('canvas');
    fundo.width = tela.width;
    fundo.height = tela.height;
    const f = fundo.getContext('2d');
    f.imageSmoothingQuality = 'high';
    f.drawImage(c, 0, 0, fundo.width, fundo.height);
    f.fillStyle = '#c9f5e6';
    for (let i = 0; i < nivel().estrelas; i++) {
      f.globalAlpha = 0.12 + 0.5 * sorte('h', i) * sorte('g', i);
      f.fillRect(sorte('e', i) * fundo.width, sorte('f', i) * fundo.height, S.dpr * (0.6 + sorte('t', i)), S.dpr * (0.6 + sorte('t', i)));
    }
  }
  function anelDoChao(r, cor, a) {
    g.strokeStyle = css(cor, 1);
    g.globalAlpha = a;
    g.beginPath();
    for (let i = 0; i <= 72; i++) {
      const w = (i / 72) * TAU;
      projeta(T, Math.cos(w) * r, 0, Math.sin(w) * r);
      g[i ? 'lineTo' : 'moveTo'](T.sx, T.sy);
    }
    g.stroke();
  }
  function pinta2D() {
    const pl = suave(S.plano),
      salto = nivel().curvas;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalAlpha = 1;
    g.drawImage(fundo, 0, 0);
    g.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    g.lineCap = g.lineJoin = 'round';
    projetaTudo();
    g.lineWidth = 1.2;
    anelDoChao(mistura(500, 500, pl), [24, 150, 136], 0.6);
    anelDoChao(mistura(372, 390, pl), [46, 214, 176], 0.6);
    anelDoChao(mistura(246, 284, pl), [168, 255, 216], 0.6);
    // montanha: cada curva de nível tapa as que ficam atrás
    CURVAS.forEach((c, i) => {
      if (i % salto && i !== CURVAS.length - 1) return;
      let luz = 0;
      S.bandas.forEach(b => {
        luz = Math.max(luz, Math.exp(-Math.pow((c.y - (((S.t - b.t0) / 1.9) * (ALT + 50) - 20)) / 17, 2)));
      });
      g.beginPath();
      for (let k = 0; k <= PTS; k++) {
        const j = (k % PTS) * 2;
        projeta(T, c.p[j], c.y * (1 - pl), c.p[j + 1]);
        g[k ? 'lineTo' : 'moveTo'](T.sx, T.sy);
      }
      g.globalAlpha = 0.5 * (1 - pl);
      g.fillStyle = '#042420';
      g.fill();
      g.globalAlpha = Math.min(1, (i % 4 ? 0.5 : 0.85) * (S.foco ? 0.55 : 1) + luz);
      g.strokeStyle = css(luz > 0.2 ? LIMA : c.cor, 1);
      g.lineWidth = i % 4 ? 1 : 1.6;
      g.stroke();
    });
    g.globalCompositeOperation = 'lighter';
    S.choques.forEach(c => {
      const u = S.t - c.t0,
        o = Math.exp(-u * 1.5) * c.f;
      if (u < 0 || o < 0.03) return;
      g.lineWidth = 2;
      g.strokeStyle = css(c.cor, 1);
      g.globalAlpha = o * 0.7;
      g.beginPath();
      for (let i = 0; i <= 40; i++) {
        const w = (i / 40) * TAU;
        projeta(T, c.x + Math.cos(w) * u * 250, 0, c.z + Math.sin(w) * u * 250);
        g[i ? 'lineTo' : 'moveTo'](T.sx, T.sy);
      }
      g.stroke();
    });
    ligacoes();
    g.globalCompositeOperation = 'source-over';
    porCima();
  }

  // ---------------------------------------------------------------- por cima: anéis do que mudou, mira, nomes e legenda
  function porCima() {
    g.lineCap = g.lineJoin = 'round';
    S.nos.forEach(n => {
      if (!n.mud && !n.pend) return;
      const r = {apoio: 11 + n.peso, condicao: 11, situacao: 17, quem: 15, lei: 15, cume: 30}[anel(n)] * prende(n.s, 0.62, 1.5),
        a = aceso(n) * (1 - 0.75 * n.tapa);
      if (n.mud) {
        g.globalAlpha = a * (0.4 + 0.6 * n.mud);
        g.strokeStyle = css(LIMA, 1);
        g.lineWidth = 1.2 + n.mud;
        arcos(n.sx, n.sy, r, 0, 1, TAU);
      }
      if (n.pend) {
        g.globalAlpha = a;
        g.strokeStyle = css(CLARO, 1);
        g.lineWidth = 1.7;
        arcos(n.sx, n.sy, r + (n.mud ? 5 : 1), S.t * 0.25, 9, 0.4);
      }
    });
    if (S.sel) {
      const n = S.sel,
        r = {cume: 34, situacao: 25, apoio: 22}[anel(n)] || 21,
        s = prende(n.s, 0.8, 1.6);
      g.globalAlpha = 1;
      g.strokeStyle = '#ffffff';
      g.lineWidth = 1.8;
      arcos(n.sx, n.sy, r * s, 0.35 + S.t * 0.6, 4, 0.86);
      g.lineWidth = 1;
      g.globalAlpha = 0.7;
      arcos(n.sx, n.sy, r * s + 7, -S.t * 1.1, 3, 0.7);
    }
    nomes();
    legendaDeCinema();
    g.globalAlpha = 1;
  }

  let zonasR = [],
    zonasDe = -1e9;
  function zonas(tm) {
    if (tm - zonasDe > 600) {
      zonasDe = tm;
      const o = raiz.getBoundingClientRect();
      zonasR = ['.atlas-topo h1', '#atlas-estado', '.atlas-entrada', '.atlas-cmd', '.atlas-zoom', '.atlas-pe', '.atlas-procura', tel() ? '.atlas-painel' : '']
        .map(s => s && raiz.querySelector(s))
        .filter(Boolean)
        .map(e => e.getBoundingClientRect())
        .filter(r => r.width)
        .map(r => [r.left - o.left - 6, r.top - o.top - 4, r.width + 12, r.height + 8]);
    }
    return zonasR;
  }
  // Um apoio que já não aceita pedidos novos. A marca concorda com o nome: «Subsídios sociais… (antigos)»
  const varios = n => /^\S+s\s/.test(n.nome),
    antigo = n => (n.antigo ? (varios(n) ? ' (antigos)' : ' (antigo)') : ''),
    fechado = n => (varios(n) ? 'Já não aceitam' : 'Já não aceita') + ' pedidos novos',
    rotulo = n => (n.curto || n.nome) + antigo(n);
  // Nomes por ordem de importância; um nome que tape outro não aparece até haver espaço
  function nomes() {
    const L = [],
      p = palco(),
      t = tel(),
      f = S.foco,
      amplia = mistura(1, 1.7, S.plano);
    S.nos.forEach(n => {
      n.quero = false;
      if (n.sx < 0 || n.sx > p.w || n.sy < 0 || n.sy > S.H) return;
      const em = f && f.has(n),
        k = anel(n);
      let pr = 0;
      if (n === S.sel || n === S.sobre) pr = 1000;
      else if (f && !em) return;
      else if (em) pr = 420 + n.peso * 14;
      else if (n.tapa > 0.5) return;
      else if (k === 'situacao') pr = 330;
      else if (k === 'cume') pr = 320;
      else if (k === 'apoio') pr = n.s * amplia * (t ? 1.7 : 1.35) > 0.72 + (5 - n.peso) * 0.11 ? 200 + n.peso * 14 + n.mud * 30 : 0;
      else if (n.s * amplia > (t ? 0.8 : 0.86)) pr = 90 + n.peso * 8;
      if (pr) L.push([pr + n.d * 0.06 - n.tapa * 60, n]);
    });
    L.sort((a, b) => b[0] - a[0]);
    const R = zonas(performance.now()).slice();
    if (S.caixa) R.push(...S.caixa);
    S.nos.forEach(n => {
      if ((f && !f.has(n)) || n.tapa > 0.6) return;
      const m = (n.cume ? 12 : 6) * prende(n.s, 0.8, 1.5);
      R.push([n.sx - m, n.sy - m, 2 * m, 2 * m]);
    });
    const livre = (x, y, w, h) => R.every(r => !(x < r[0] + r[2] && x + w > r[0] && y < r[1] + r[3] && y + h > r[1]));
    L.forEach(o => {
      const n = o[1],
        k = anel(n),
        grande = n === S.sel || n === S.sobre,
        tam = (t ? 12 : 13.5) + (k === 'situacao' || k === 'cume' ? 1 : k === 'apoio' ? 0.5 : -0.5) + (grande ? 1 : 0);
      if (S.chamada && S.chamada.n === n) return; // a legenda já o diz
      const c = letreiro(rotulo(n), tam, k === 'condicao' || (k === 'lei' && !grande) ? 600 : 700, k === 'situacao' ? css(entre(n.tom, [255, 255, 255], 0.5), 1) : '#f1faf7'),
        dy = ({cume: 42, situacao: 17, apoio: 13, condicao: 10}[k] || 14) * prende(n.s, 0.75, 1.5),
        x0 = n.sx - c.w / 2,
        lado = l =>
          k === 'cume'
            ? [x0, n.sy - dy - c.h + 4]
            : [
                [x0, n.sy + dy - 4],
                [x0, n.sy - dy - c.h + 5],
                [n.sx + dy - 5, n.sy - c.h / 2],
                [n.sx - dy + 5 - c.w, n.sy - c.h / 2]
              ][l],
        serve = z => z[0] > -4 && z[0] + c.w < p.w + 4 && livre(z[0] + 4, z[1] + 5, c.w - 8, c.h - 10);
      let l = n.lado || 0,
        z = lado(l);
      if (!serve(z)) {
        const m = k === 'cume' ? undefined : [0, 1, 2, 3].find(i => i !== l && serve(lado(i)));
        if (m !== undefined) {
          l = n.lado = m;
          n.rot = 0;
          z = lado(l);
        } else if (!grande) return;
        else z = [prende(x0, 2, Math.max(2, p.w - c.w - 2)), n.sy + dy - 4]; // o que está escolhido tem sempre o nome inteiro
      }
      R.push([z[0] + 4, z[1] + 5, c.w - 8, c.h - 10]);
      n.quero = true;
      n.ox = z[0] - n.sx;
      n.oy = z[1] - n.sy;
      n.lc = c;
    });
    S.nos.forEach(n => {
      n.rot = chega(n.rot, n.quero ? 1 : 0, 75);
      if (!n.rot || !n.lc) return;
      g.globalAlpha = n.rot * (n === S.sel || n === S.sobre ? 1 : 1 - (f && f.has(n) ? 0.35 : 0.7) * n.tapa);
      escreve(n.lc, n.sx + n.ox, n.sy + n.oy);
    });
    if (f && S.visita === null) return;
    // o que é cada anel, no primeiro sítio livre do lado de quem olha
    ANEIS.forEach(o => {
      const c = letreiro(o.nome, t ? 11.5 : 12.5, 600, '#a5dccd'),
        r = mistura(o.r, o.rp, suave(S.plano)),
        z = [o.w].concat(VOLTAS).find(w => {
          const wx = Math.cos(Math.PI / 2 + w) * r,
            wz = Math.sin(Math.PI / 2 + w) * r;
          projeta(T, wx * cY + wz * sY, 0, -wx * sY + wz * cY);
          o.x = T.sx - c.w / 2;
          o.y = T.sy - c.h / 2;
          return o.x > 0 && o.x + c.w < p.w && livre(o.x, o.y + 2, c.w, c.h - 4);
        });
      if (z === undefined) return;
      o.w = z;
      R.push([o.x, o.y, c.w, c.h]);
      g.globalAlpha = 0.95;
      escreve(c, o.x, o.y);
    });
  }
  const ANEIS = [
      {nome: 'A tua situação', r: RAIO.situacao, rp: 500, w: -0.5},
      {nome: 'Apoios', r: RAIO.apoio, rp: 390, w: -0.55},
      {nome: 'Condições', r: RAIO.condicao, rp: 284, w: -0.6}
    ],
    VOLTAS = [-0.5, 0.5, -0.32, 0.32, -0.7, 0.7, -0.15, 0.15, -0.9, 0.9, -1.1, 1.1];

  // Parte um título em duas linhas, a meio, quando não cabe numa
  function quebra(txt, cabe) {
    if (txt.length <= cabe) return [txt];
    let i = -1;
    for (let k = 0; k < txt.length; k++) if (txt[k] === ' ' && (i < 0 || Math.abs(k - txt.length / 2) < Math.abs(i - txt.length / 2))) i = k;
    return i < 0 ? [txt] : [txt.slice(0, i), txt.slice(i + 1)];
  }
  // Uma linha sai do nó e escreve o que há para dizer
  function legendaDeCinema() {
    const c = S.chamada;
    S.caixa = null;
    if (!c) return;
    const u = performance.now() - c.t0,
      n = c.n,
      p = palco(),
      t = tel();
    if (u > c.dur || (S.sel && S.sel !== n)) {
      S.chamada = null;
      return;
    }
    const a = (S.calmo ? 1 : Math.min(1, u / 200)) * prende((c.dur - u) / 500, 0, 1),
      abre = S.calmo ? 1 : suave(prende(u / 380, 0, 1)),
      vai = (de, k) => (S.calmo ? 1 : prende((u - de) / (120 + k.w * 1.9), 0, 1)),
      tt = t ? 14 : 17,
      tn = t ? 19 : 23,
      TT = quebra(c.tit, t ? 34 : 46).map(x => letreiro(x, tt, 700, '#ffffff', 'liso')),
      T2 = letreiro(c.sub, t ? 12 : 13.5, 600, '#bfe9dc', 'liso'),
      T3 = letreiro(c.num, tn, 800, css(entre(c.cor, [255, 255, 255], 0.18), 1), 'luz'),
      w = Math.max(...TT.map(x => x.w), T2.w, T3.w - 18, 120) + 10,
      linha = Math.round(tt * 1.28),
      cima = tt + 12 + linha * (TT.length - 1), // da linha para cima, o título
      alto = cima + tn + 30,
      px = v => Math.round(v * S.dpr) / S.dpr,
      topo = (t ? 90 : 140) + cima,
      base = Math.max(topo, p.topo + p.h - alto + cima - 6),
      // ao lado do nó, se couber; senão por cima dele ou, sem espaço, por baixo
      lado = n.sx + 40 + w < p.w - 8 ? 1 : n.sx - 40 - w > 8 ? -1 : 0,
      cimaDele = n.sy - 34 - alto + cima,
      // com vários apoios acesos e sem espaço ao lado, vai para cima ou para baixo de todos, para não tapar a luz
      ys = !lado && S.dia && S.foco.size > 3 ? [...S.foco].filter(m => !m.cume).map(m => m.sy) : [],
      cimaDeTodos = ys.length ? Math.min(...ys) - 24 - alto + cima : -1,
      baixoDeTodos = ys.length ? Math.max(...ys) + 40 + cima : 1e9,
      livre = cimaDeTodos >= topo ? cimaDeTodos : baixoDeTodos <= base ? baixoDeTodos : 0,
      emCima = lado || (livre ? livre === cimaDeTodos : cimaDele >= topo),
      x0 = px(lado ? (lado > 0 ? n.sx + 36 : n.sx - 36 - w) : prende(n.sx - w / 2, 8, Math.max(8, p.w - w - 8))),
      ey = px(lado ? prende(n.sy - 62, topo, base) : livre || (emCima ? cimaDele : Math.min(n.sy + 36 + cima, base))),
      y0 = ey - cima,
      l = w * suave(prende((abre - 0.6) / 0.4, 0, 1)),
      de = (larg, k) => (lado > 0 ? x0 : lado < 0 ? x0 + w - larg : x0 + (k - larg) / 2); // abre do lado do nó
    S.caixa = [[x0 - 6, y0 - 4, w + 12, alto + 8]];
    if (!lado) S.caixa.push([n.sx - 4, Math.min(n.sy, y0), 8, Math.abs(n.sy - y0)]); // o fio também não passa por cima de nomes
    const f = g.createLinearGradient(x0, 0, x0 + w, 0);
    f.addColorStop(lado < 0 ? 1 : 0, 'rgba(2,24,21,.94)');
    f.addColorStop(lado < 0 ? 0 : 1, lado ? 'rgba(2,24,21,.62)' : 'rgba(2,24,21,.94)');
    g.globalAlpha = a * abre;
    g.fillStyle = f;
    g.fillRect(de(w * abre, w), y0, w * abre, alto);
    g.globalAlpha = a;
    g.strokeStyle = g.fillStyle = css(c.cor, 1);
    g.lineWidth = 1.5;
    g.beginPath();
    if (lado) {
      g.moveTo(n.sx + lado * 11, n.sy - 11);
      g.lineTo(mistura(n.sx + lado * 11, lado > 0 ? x0 : x0 + w, abre), mistura(n.sy - 11, ey, abre));
    } else {
      const s = emCima ? -1 : 1;
      g.moveTo(n.sx, n.sy + 16 * s);
      g.lineTo(n.sx, mistura(n.sy + 16 * s, emCima ? y0 + alto : y0, abre));
    }
    g.stroke();
    g.fillRect(de(l, w), ey, l, Math.max(1, Math.round(1.5 * S.dpr)) / S.dpr);
    arcos(n.sx, n.sy, 18 + 9 * (1 - abre), S.t * 1.6, 3, 1.25);
    TT.forEach((x, i) => escreve(x, x0 + 3, ey - 3 - x.h / 2 - tt / 2 - linha * (TT.length - 1 - i), vai(260 + i * 240, x)));
    escreve(T2, x0 + 3, ey + 13 - T2.h / 2, vai(620, T2));
    escreve(T3, x0 + 8 - T3.m, ey + 21 + tn / 2 - T3.h / 2, vai(900, T3));
  }

  // ---------------------------------------------------------------- linha do tempo
  let fitaW = 0,
    fitaH = 0,
    fitaPor = true;
  function dominio() {
    const h = Date.parse(S.quando),
      todas = S.eventos.filter(e => e.data <= S.quando),
      ini = S.janela ? h - S.janela * DIA : Math.min(...todas.map(e => Date.parse(e.data))) - 60 * DIA,
      efeitos = todas.map(e => Date.parse(e.efeitos || e.data)).filter(d => d > h);
    return {h: h, ini: ini, fim: Math.max(h + (h - ini) * 0.05, ...efeitos.map(d => d + (h - ini) * 0.035)), efeitos: [...new Set(efeitos)]};
  }
  function pintaFita() {
    if (!q || !fitaPor || !S.pronto || !fitaW) return;
    fitaPor = false;
    const e = S.dpr,
      d = dominio(),
      x = t => 8 + ((t - d.ini) / (d.fim - d.ini)) * (fitaW - 16),
      h = fitaH - 17,
      px = v => Math.round(v * e) / e;
    q.setTransform(e, 0, 0, e, 0, 0);
    q.clearRect(0, 0, fitaW, fitaH);
    q.fillStyle = 'rgba(143,217,198,.4)';
    q.fillRect(0, h, fitaW, 1);
    // datas por baixo: dias, meses ou anos, conforme o período
    const dias = (d.fim - d.ini) / DIA,
      marcas = [],
      a = new Date(d.ini);
    a.setUTCHours(0, 0, 0, 0);
    if (dias < 45) {
      const passo = dias < 20 ? 2 : 7;
      for (let t = d.h - Math.ceil((d.h - d.ini) / DIA / passo) * passo * DIA; t < d.fim; t += passo * DIA) marcas.push([t, diaMes(new Date(t).toISOString().slice(0, 10))]);
    } else if (dias < 500) {
      const passo = fitaW < 420 ? 2 : 1;
      for (let i = 1; i < 15; i++) {
        const t = Date.UTC(a.getUTCFullYear(), a.getUTCMonth() + i, 1),
          m = new Date(t).getUTCMonth();
        if (m % passo === 0) marcas.push([t, m ? MESES[m].slice(0, 3) : String(new Date(t).getUTCFullYear())]);
      }
    } else for (let y = a.getUTCFullYear() + 1; Date.UTC(y, 0, 1) < d.fim; y++) marcas.push([Date.UTC(y, 0, 1), String(y)]);
    q.font = '600 11px "TD Titulos", system-ui, sans-serif';
    q.textBaseline = 'alphabetic';
    let livre = -1e9;
    marcas.forEach(m => {
      const X = x(m[0]),
        w = q.measureText(m[1]).width;
      if (m[0] < d.ini || X - w / 2 < Math.max(0, livre) || X + w / 2 > fitaW) return;
      livre = X + w / 2 + 6;
      q.fillStyle = 'rgba(143,217,198,.6)';
      q.fillRect(px(X), h, 1, 4);
      q.fillStyle = '#a5dccd';
      q.fillText(m[1], px(X - w / 2), fitaH - 2);
    });
    // uma barra por dia com alterações: mais alta quando toca em mais nós
    const larg = Math.max(3, Math.min(7, fitaW / 90));
    d.efeitos.forEach(t => {
      q.fillStyle = css(MENTA, 0.75);
      q.beginPath();
      q.arc(x(t), h - 5, 3, 0, TAU);
      q.fill();
    });
    S.dias.forEach(o => {
      const X = px(x(Date.parse(o.data)) - larg / 2),
        n = new Set(o.ev.flatMap(v => v.nos)).size,
        alto = px(h * prende(0.34 + 0.2 * Math.sqrt(n), 0.4, 0.92)),
        so = o.ev.every(v => v.estado !== 'confirmada');
      if (so) {
        q.strokeStyle = css(CLARO, 0.95);
        q.lineWidth = 1.4;
        q.setLineDash([2.5, 2.5]);
        q.strokeRect(X + 0.7, h - alto + 0.7, larg - 1.4, alto - 1.4);
        q.setLineDash([]);
      } else {
        q.fillStyle = css(LIMA, 1);
        q.fillRect(X, h - alto, larg, alto);
      }
    });
    q.fillStyle = 'rgba(241,250,247,.55)';
    q.fillRect(px(x(d.h)), 2, 1, h - 2);
    if (S.dia) {
      const X = x(Date.parse(S.dia.data));
      q.fillStyle = 'rgba(241,250,247,.12)';
      q.fillRect(0, 0, X, h);
      q.fillStyle = '#ffffff';
      q.fillRect(px(X) - 1, 0, 2, h + 2);
      q.beginPath();
      q.arc(X, 5, 4.5, 0, TAU);
      q.fill();
    }
  }
  function textoDoDia(d) {
    return longa(d.data) + ': ' + d.ev.map(e => e.titulo).join('; ');
  }
  function acertaFita() {
    const n = S.dias.length,
      i = S.dia ? S.dias.indexOf(S.dia) : n - 1;
    fita.setAttribute('aria-valuemin', n ? 1 : 0);
    fita.setAttribute('aria-valuemax', n);
    fita.setAttribute('aria-valuenow', n ? i + 1 : 0);
    fita.setAttribute('aria-valuetext', n ? textoDoDia(S.dias[i]) : 'Sem alterações neste período');
    fitaPor = true;
    acorda();
  }

  // ---------------------------------------------------------------- texto
  const el = (tag, o, ...f) => {
    const n = document.createElement(tag);
    Object.keys(o || {}).forEach(k => {
      if (k === 'cls') n.className = o[k];
      else if (k === 'on') n.addEventListener('click', o[k]);
      else if (k === 'cor') n.style.setProperty('--c', css(o[k], 1));
      else if (o[k] != null) n.setAttribute(k, o[k]);
    });
    n.append(...f.filter(x => x != null && x !== false));
    return n;
  };
  const maiuscula = s => s.charAt(0).toUpperCase() + s.slice(1),
    artigos = x => (/ [ea] /.test(x) ? 'artigos ' : 'artigo ') + x,
    carimbo = v => (v.includes('/') ? longa(v.split('/').reverse().join('-')) : v), // os guias escrevem a data das duas formas
    plural = (n, um, varios) => n + ' ' + (n === 1 ? um : varios);
  function botaoNo(n, meta) {
    return el('button', {type: 'button', cls: 'atlas-no', cor: n.tom, 'data-no': n.id, on: ev => abre(n, ev.currentTarget)}, el('b', {}, n.nome + antigo(n)), meta ? el('small', {}, meta) : null);
  }
  // Uma lista de nós. No painel, cada um abre no mapa
  const listaDe = (l, nome, meta) => el('ul', {cls: 'atlas-nos', 'aria-label': nome}, ...l.map(x => el('li', {'data-lig': x.id}, botaoNo(x.n || x, meta ? meta(x) : x.meta))));
  const quandoFoi = e =>
    e.estado === 'confirmada'
      ? 'Publicação em Diário da República: ' + curta(e.publicada || e.data) + (e.efeitos ? '. Produz efeitos a ' + curta(e.efeitos) + '.' : '.')
      : 'Promulgada a ' + curta(e.data) + '. Falta publicar em Diário da República: ainda não está em vigor.';
  function linhaMudanca(e) {
    return el(
      'li',
      {},
      el(
        'button',
        {type: 'button', cls: 'atlas-ev' + (e.estado === 'confirmada' ? '' : ' por-publicar'), 'data-ev': e.id, on: ev => vaiAoDia(S.dias.find(d => d.data === e.data), {ficha: true, volta: ev.currentTarget})},
        el('time', {datetime: e.data}, el('b', {}, diaMes(e.data)), ' ' + e.data.slice(0, 4)),
        el('span', {}, el('b', {}, e.titulo), el('small', {}, e.estado === 'confirmada' ? e.fonte : 'Por publicar: ainda não está em vigor'))
      )
    );
  }
  function blocoMudanca(e, lista) {
    return el(
      'div',
      {cls: 'atlas-mudanca' + (e.estado === 'confirmada' ? '' : ' por-publicar')},
      el('h3', {}, e.titulo),
      el('p', {}, e.resumo),
      e.antes ? el('p', {}, el('b', {}, 'Antes: '), e.antes) : null,
      el('p', {cls: 'atlas-mudo'}, 'Fonte: ' + e.fonte + (e.artigo ? ', ' + artigos(e.artigo) : '') + '. ' + quandoFoi(e)),
      el('p', {}, el('a', {href: '/' + e.pagina}, 'Ver no guia')),
      el('p', {cls: 'atlas-rotulo'}, 'No mapa'),
      lista(e.nos.map(n => ({n: n})), 'O que esta alteração muda')
    );
  }
  const fechar = () => el('button', {type: 'button', cls: 'atlas-fechar', 'aria-label': 'Fechar e voltar ao mapa', on: () => limpa(true)}, '×');
  function poeFicha(...f) {
    $('atlas-ficha').replaceChildren(fechar(), ...f.filter(Boolean));
    mostra('ficha');
  }
  // O texto de um nó, igual na ficha e na lista. «titulo» faz os títulos, «lista» as ligações a outros nós e «mudancas» as
  // alterações: no painel abrem no mapa, na lista saltam dentro dela
  const soAte = dia => 'Pedidos novos só até ' + curta(dia),
    fase = n => n.transicao && (S.quando < n.transicao.data ? n.transicao.antes : n.transicao.depois),
    aviso = t => el('p', {cls: 'atlas-nota'}, t);
  function corpoDoNo(n, titulo, lista, mudancas) {
    const grupos = new Map(),
      junta = (k, x) => grupos.set(k, (grupos.get(k) || []).concat(x)),
      exige = RELACOES.REQUIRES[0],
      apoio = anel(n) === 'apoio',
      evs = S.eventos.filter(e => e.nos.includes(n) && e.data <= S.quando);
    n.liga.forEach(l => {
      const outro = l.a === n ? l.b : l.a,
        fonte = l.artigo ? l.fonte + ', ' + artigos(l.artigo) : l.tipo !== 'REGULATED_BY' && l.fonte, // «Regulado por» já diz a lei
        prazo = l.desde > S.quando ? 'A partir de ' + curta(l.desde) : l.ate && soAte(l.ate);
      junta(l.doc || l.tipo === 'ADMINISTERED_BY' ? RELACOES[l.tipo][l.a === n ? 0 : 1] : GRUPOS[grupo(outro)], {n: outro, id: l.id, meta: [fonte, prazo, l.nota].filter(Boolean).join('. ')});
    });
    return [
      el('p', {}, n.desc),
      fase(n) && aviso(fase(n)),
      n.tipo === 'situacao' && aviso('Estares nesta situação não chega para teres direito. Vê as condições de cada apoio.'),
      n.pagina && el('p', {}, el('a', {cls: 'atlas-guia', href: '/' + n.pagina, 'aria-label': 'Ler o guia: ' + n.nome}, 'Ler o guia')),
      ...(evs.length ? [titulo('O que mudou'), mudancas(evs)] : []),
      ...[...grupos].flatMap(o => [titulo(o[0]), lista(o[1], o[0]), apoio && o[0] === exige && aviso('Estas são as condições principais. A lei pode pedir mais: lê o guia antes de pedires.')]),
      apoio && !grupos.has(exige) && aviso('Este apoio também tem condições que o mapa não mostra. Lê o guia antes de pedires.'),
      fontesDoNo(n)
    ].filter(Boolean);
  }
  // A lei e o guia com que o texto foi conferido, com as datas
  function fontesDoNo(n) {
    const fora = (url, t) => el('a', {href: url, target: '_blank', rel: 'noopener'}, t),
      leis = (n.lei || []).flatMap((x, i) => [i ? '; ' : 'Lei: ', fora(S.leis[x.id].url, S.leis[x.id].nome), ', ' + artigos(x.artigos)]),
      sua = S.leis[n.id];
    return el(
      'p',
      {cls: 'atlas-mudo'},
      ...leis,
      leis.length ? '. Lei verificada a ' + longa(n.lei.map(x => S.leis[x.id].lida).sort()[0]) + '. ' : '',
      n.verificado ? 'Guia verificado a ' + carimbo(n.verificado) + '. ' : '',
      ...(n.tipo === 'diploma'
        ? ['Lê o texto em ', fora(sua ? sua.url : 'https://diariodarepublica.pt', 'diariodarepublica.pt')]
        : ['Confirma o teu caso em ', fora('https://www.seg-social.pt', 'seg-social.pt')]),
      '.'
    );
  }
  const subtitulo = n =>
    n.cume ? 'No cume do mapa' : TIPOS[n.tipo] + ' · ' + AREAS[n.area].nome + (n.antigo ? ' · ' + fechado(n) : '') + (n.estado === 'historico' ? ' · Já não está em vigor' : '');
  function fichaNo(n) {
    poeFicha(
      el('h2', {tabindex: '-1'}, n.nome),
      el('p', {cls: 'atlas-mudo'}, subtitulo(n)),
      ...corpoDoNo(n, t => el('h3', {cls: 'atlas-rotulo'}, t), listaDe, evs => el('ol', {cls: 'atlas-lista'}, ...evs.map(linhaDaFicha)))
    );
  }
  // fora do período escolhido, a alteração continua a abrir
  const linhaDaFicha = e => {
    const li = linhaMudanca(e),
      b = li.firstChild.cloneNode(true);
    b.addEventListener('click', () => {
      if (!S.dias.some(d => d.data === e.data)) mudaJanela(0);
      vaiAoDia(S.dias.find(d => d.data === e.data), {ficha: true, volta: b});
    });
    li.replaceChildren(b);
    return li;
  };
  function fichaArea(a) {
    const l = S.nos.filter(n => n.area === a && !n.cume);
    poeFicha(
      el('h2', {tabindex: '-1'}, AREAS[a].nome),
      el('p', {cls: 'atlas-mudo'}, 'Tudo o que este mapa tem sobre esta área.'),
      ...['situacao', 'apoio', 'condicao', 'valor', 'quem', 'lei'].flatMap(k => {
        const d = l.filter(n => grupo(n) === k);
        return d.length ? [el('h3', {cls: 'atlas-rotulo'}, GRUPOS[k]), listaDe(d, GRUPOS[k], n => n.desc)] : [];
      })
    );
  }
  function fichaDia(d) {
    poeFicha(el('h2', {tabindex: '-1'}, maiuscula(longa(d.data))), ...d.ev.map(e => blocoMudanca(e, listaDe)));
  }
  function mostra(qual) {
    ['mudancas', 'ficha', 'legenda'].forEach(k => {
      $('atlas-' + k).hidden = k !== qual;
    });
    $('atlas-ler').setAttribute('aria-expanded', String(qual === 'legenda'));
    $('atlas-corpo').scrollTop = 0;
  }
  function gaveta(sim) {
    S.aberta = sim;
    if (!sim && !$('atlas-legenda').hidden) mostra(escolhido() ? 'ficha' : 'mudancas');
    raiz.classList.toggle('atlas-aberta', sim);
    $('atlas-pega').setAttribute('aria-expanded', String(sim));
    acertaTapado();
    zonasDe = -1e9;
    acertaPega();
    acorda();
  }
  // No telemóvel, o painel aberto tapa a barra de baixo: enquanto a tapa, o teclado e a leitura em voz alta saltam-na
  const acertaTapado = () => {
    raiz.querySelector('.atlas-pe').inert = !!g && S.aberta && tel();
  };
  // No telemóvel, a barra do painel diz o que faz: fechado, a última alteração; aberto, voltar ao mapa
  function acertaPega() {
    const ult = S.dias[S.dias.length - 1];
    $('atlas-pega-texto').replaceChildren(
      ...(S.aberta ? [el('b', {}, 'Voltar ao mapa')] : [el('b', {}, 'O que mudou'), ult ? ' ' + diaMes(ult.data) + ' · ' + ult.ev[0].titulo : ' Nada neste período'])
    );
  }
  function frase() {
    const c = S.dias.flatMap(d => d.ev),
      n = c.filter(e => e.estado === 'confirmada').length,
      p = c.length - n,
      quando = S.janela === 0 ? 'desde ' + S.eventos[S.eventos.length - 1].data.slice(0, 4) : S.janela === 365 ? 'nos últimos 12 meses' : 'nos últimos ' + S.janela + ' dias';
    return (n ? plural(n, 'alteração ', 'alterações ') : 'Sem alterações ') + quando + (p ? ' · ' + p + '\u00a0por\u00a0publicar' : '') + '.';
  }
  function diz() {
    const que = S.sel ? S.sel.nome : S.area ? AREAS[S.area].nome : S.dia ? longa(S.dia.data) : S.visita !== null ? 'visita guiada, passo ' + (S.visita + 1) + ' de ' + PARAGENS.length : '';
    $('atlas-estado').textContent = que ? (S.rever ? 'A rever: ' : 'A mostrar: ') + que + '.' : frase();
  }

  // ---------------------------------------------------------------- escolhas
  // Ao abrir uma ficha a partir de um botão, o foco vai para o título dela; ao fechar, volta a esse botão
  let volta = null;
  const veioDe = de => {
      if (de && !$('atlas-ficha').contains(de)) volta = de;
    },
    focaTitulo = de => de && $('atlas-ficha').querySelector('h2').focus({preventScroll: true});
  function abre(n, de) {
    paraRever();
    veioDe(de);
    S.sel = n;
    S.area = S.dia = S.visita = S.chamada = null;
    foca();
    fichaNo(n);
    acertaChips();
    acertaFita();
    diz();
    if (tel()) gaveta(true);
    olha([...luzDe(n)], n);
    percurso(n);
    history.replaceState(null, '', '#' + n.id);
    focaTitulo(de);
  }
  function abreArea(a, de) {
    paraRever();
    veioDe(de);
    S.area = a;
    S.sel = S.dia = S.visita = S.chamada = null;
    foca();
    fichaArea(a);
    acertaChips();
    acertaFita();
    diz();
    if (tel()) gaveta(true);
    olha(S.nos.filter(n => n.area === a && !n.cume));
    focaTitulo(de);
  }
  function vaiAoDia(d, o) {
    if (!d) return;
    if (!o.rever) paraRever();
    veioDe(o.volta);
    S.dia = d;
    S.sel = S.area = S.visita = null;
    foca();
    acertaChips();
    acertaFita();
    diz();
    const nos = [...new Set(d.ev.flatMap(e => e.nos.concat(e.de || [])))];
    olha(nos);
    d.ev.forEach(larga);
    const ev = d.ev[0];
    if (!tel() || !o.ficha) chamaMudanca(ev, ev.nos[0], d.ev.length - 1);
    if (o.ficha || (!tel() && !o.rever)) {
      fichaDia(d);
      if (tel()) gaveta(true);
    } else {
      mostra('mudancas');
      d.ev.forEach(assinala);
    }
    focaTitulo(o.volta);
  }
  // Na lista, a alteração que o mapa está a mostrar
  function assinala(e) {
    const b = $('atlas-lista').querySelector('[data-ev="' + e.id + '"]');
    if (!b || $('atlas-mudancas').hidden) return;
    b.classList.add('atual');
    setTimeout(() => b.classList.remove('atual'), 5200);
  }
  function limpa(comFoco) {
    const tinha = escolhido();
    paraRever();
    S.sel = S.area = S.dia = S.visita = S.chamada = null;
    foca();
    mostra('mudancas');
    acertaChips();
    acertaFita();
    diz();
    if (tel()) gaveta(false);
    if (tinha) centra();
    history.replaceState(null, '', location.pathname + location.search);
    if (comFoco) (volta && volta.isConnected && volta.offsetParent ? volta : tel() ? $('atlas-pega') : tela).focus({preventScroll: true});
    volta = null;
  }
  function rever() {
    if (S.rever) return limpa();
    if (!S.dias.length) return;
    limpa();
    let i = 0;
    const passo = () => {
      if (i >= S.dias.length) return limpa();
      vaiAoDia(S.dias[i++], {rever: true});
      S.rever = setTimeout(passo, 5000);
      diz();
      acertaRever();
    };
    passo();
  }
  function paraRever() {
    clearTimeout(S.rever);
    S.rever = 0;
    acertaRever();
  }
  function acertaRever() {
    $('atlas-rever').querySelector('span').textContent = S.rever ? 'Parar' : 'Rever';
    $('atlas-rever')
      .querySelector('path')
      .setAttribute('d', S.rever ? 'M4 4h8v8H4z' : 'M4 2.5v11l9-5.5z');
  }

  // ---------------------------------------------------------------- visita guiada
  // Seis paragens, ao ritmo de quem vê: nada avança sozinho. O texto está no painel e o mapa só o acompanha
  const PARAGENS = [
    {
      nome: 'A tua situação',
      quais: n => n.tipo === 'situacao',
      texto: () => 'No anel de fora estão as situações de vida: ' + S.nos.filter(n => n.tipo === 'situacao').map(n => '«' + rotulo(n) + '»').join(', ') + '. É por aí que se começa: no fim da visita, escolhe a tua nos botões por baixo do mapa.'
    },
    {
      nome: 'Os apoios',
      quais: n => anel(n) === 'apoio',
      texto: () => 'No anel do meio estão os apoios ligados a cada situação. Estares numa situação não chega para teres direito: cada apoio tem as suas condições.'
    },
    {
      nome: 'As condições',
      quais: n => anel(n) === 'condicao',
      texto: () => 'No anel de dentro estão as condições principais, como os dias de descontos, a idade ou um atestado. A lei pode pedir mais. Por isso, lê o guia de cada apoio antes de o pedires.'
    },
    {
      nome: 'Quem trata, o IAS e as leis',
      quais: n => ['quem', 'lei'].includes(anel(n)),
      texto: () => 'Na encosta da montanha estão os serviços que tratam dos apoios, o Indexante dos Apoios Sociais (IAS), que entra nas contas de muitos deles, e as leis.'
    },
    {nome: 'A Constituição', quais: n => n.cume, texto: () => 'No cume está a Constituição. ' + S.por.get('constituicao').desc},
    {
      nome: 'O que mudou',
      quais: n => n.mud || n.pend,
      texto: () => 'O anel verde-lima marca o que mudou no período escolhido. O anel branco a tracejado é uma lei aprovada que ainda não está em vigor. As datas estão na lista «O que mudou».'
    }
  ];
  function paragem(i, de) {
    const P = PARAGENS[i],
      ultima = i === PARAGENS.length - 1,
      vai = (k, t, cls) => el('button', {type: 'button', cls: cls, on: ev => (k === null ? limpa(true) : paragem(k, ev.currentTarget))}, t);
    paraRever();
    veioDe(de);
    S.visita = i;
    S.sel = S.area = S.dia = S.chamada = null;
    foca();
    poeFicha(
      el('h2', {tabindex: '-1'}, P.nome),
      el('p', {cls: 'atlas-mudo'}, 'Visita guiada · passo ' + (i + 1) + ' de ' + PARAGENS.length),
      el('p', {}, P.texto()),
      el('div', {cls: 'atlas-passos'}, i ? vai(i - 1, 'Anterior', 'atlas-passo') : null, vai(ultima ? null : i + 1, ultima ? 'Terminar' : 'Seguinte', 'atlas-guia'))
    );
    acertaChips();
    acertaFita();
    diz();
    if (tel()) gaveta(true);
    olha([...S.foco]);
    focaTitulo(de);
  }

  // ---------------------------------------------------------------- período
  function mudaJanela(dias) {
    S.janela = dias;
    raiz.querySelectorAll('[data-janela]').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.janela) === dias)));
    const h = S.quando,
      de = dias ? new Date(Date.parse(h) - dias * DIA).toISOString().slice(0, 10) : '',
      por = new Map();
    S.eventos
      .filter(e => e.data <= h && e.data >= de)
      .forEach(e => {
        if (!por.has(e.data)) por.set(e.data, {data: e.data, ev: []});
        por.get(e.data).ev.push(e);
      });
    S.dias = [...por.values()].sort((a, b) => (a.data < b.data ? -1 : 1));
    // quanto mais recente, mais brilha
    const alcance = dias || (Date.parse(h) - Date.parse((S.dias[0] || {data: h}).data)) / DIA || 1;
    S.nos.forEach(n => {
      n.mud = 0;
      n.pend = false;
    });
    S.dias.forEach(d =>
      d.ev.forEach(e =>
        e.nos.forEach(n => {
          if (e.estado === 'confirmada') n.mud = Math.max(n.mud, mistura(1, 0.25, Math.min(1, (Date.parse(h) - Date.parse(d.data)) / DIA / alcance)));
          else n.pend = true;
        })
      )
    );
    const lista = S.dias
      .slice()
      .reverse()
      .flatMap(d => d.ev)
      .map(linhaMudanca);
    $('atlas-lista').replaceChildren(...(lista.length ? lista : [el('li', {cls: 'atlas-mudo'}, 'Este mapa não regista alterações neste período.')]));
    acertaPega();
    if (S.dia && !S.dias.includes(S.dia)) S.dia = null;
    acertaFita();
    diz();
  }

  // ---------------------------------------------------------------- situação ou área
  function chips() {
    const area = S.explora === 'area',
      itens = area
        ? ORDEM.map(a => [a, AREAS[a].curto, AREAS[a].cor, de => (S.area === a ? limpa() : abreArea(a, de))])
        : S.nos.filter(n => n.tipo === 'situacao').map(n => [n.id, rotulo(n), n.tom, de => (S.sel === n ? limpa() : abre(n, de))]);
    raiz.querySelectorAll('[data-por]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.por === S.explora)));
    $('atlas-chips').setAttribute('aria-label', area ? 'Escolhe uma área' : 'Escolhe a tua situação');
    $('atlas-chips').replaceChildren(...itens.map(i => el('button', {type: 'button', 'data-chip': i[0], 'aria-pressed': 'false', cor: i[2], on: ev => i[3](ev.currentTarget)}, i[1])));
    acertaChips();
  }
  function acertaChips() {
    const k = S.area || (S.sel && S.sel.id);
    const c = $('atlas-chips');
    c.querySelectorAll('button').forEach(b => {
      b.setAttribute('aria-pressed', String(b.dataset.chip === k));
      if (b.dataset.chip === k) c.scrollLeft = b.offsetLeft - c.offsetLeft - (c.clientWidth - b.offsetWidth) / 2;
    });
  }

  // ---------------------------------------------------------------- como ler
  function legenda() {
    const svg = d => {
        const n = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
        n.setAttribute('viewBox', '0 0 24 24');
        n.setAttribute('aria-hidden', 'true');
        d.forEach(x => {
          const c = document.createElementNS('http://www.w3.org/2000/svg', x[0]);
          Object.keys(x[1]).forEach(k => c.setAttribute(k, x[1][k]));
          n.append(c);
        });
        return n;
      },
      roda = (r, traco, cheio, mais) => ['circle', Object.assign({cx: 12, cy: 12, r: r, fill: cheio || 'none', stroke: traco || 'none', 'stroke-width': 1.7}, mais)],
      linha = mais => ['path', Object.assign({d: 'M2 12h20', stroke: '#9fe8d4', 'stroke-width': 2, fill: 'none'}, mais)],
      it = (d, forte, t) => el('li', {}, svg(d), el('span', {}, el('b', {}, forte), t)),
      lista = (...x) => el('ul', {cls: 'atlas-leg'}, ...x);
    $('atlas-legenda').replaceChildren(
      el('button', {type: 'button', cls: 'atlas-fechar', 'aria-label': 'Fechar', on: () => fechaLegenda()}, '×'),
      el('h2', {tabindex: '-1'}, 'Como ler o mapa'),
      el('p', {}, 'Lê-se de fora para dentro: a tua situação, os apoios e as condições. Na montanha estão quem trata deles, o Indexante dos Apoios Sociais (IAS) e as leis. No cume, a Constituição.'),
      lista(
        it([roda(4, '#46e6d4'), roda(9, '#46e6d4', '', {'stroke-dasharray': '12 7'})], 'A tua situação. ', 'Começa por aqui.'),
        it([roda(3.6, '', '#d9fff2'), ['path', {d: 'M12 2v20M2 12h20', stroke: '#46e6d4', 'stroke-width': 1.2}]], 'Um apoio. ', 'Os maiores são os principais.'),
        it([roda(5, '#46e6d4'), roda(1.8, '', '#d9fff2')], 'Uma condição ', 'para teres o apoio.'),
        it([roda(7.5, '#46e6d4'), ['path', {d: 'M12 8.4 15.6 12 12 15.6 8.4 12z', fill: '#d9fff2'}]], 'Quem trata ', 'do apoio.'),
        it([roda(7.5, '#46e6d4'), ['path', {d: 'M8.6 10.3h6.8M8.6 13.7h6.8', stroke: '#d9fff2', 'stroke-width': 1.8}]], 'Um valor de referência. ', 'O IAS entra nas contas de muitos apoios.'),
        it([['path', {d: 'M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z', fill: 'none', stroke: '#46e6d4', 'stroke-width': 1.7}]], 'Uma lei. ', '«DL» quer dizer decreto-lei.')
      ),
      el('h3', {}, 'As linhas'),
      lista(
        it([linha()], 'Linha cheia: ', 'ligação com uma lei citada no nosso guia.'),
        it([linha({'stroke-dasharray': '3 3'})], 'Linha a tracejado: ', 'junta temas. Não quer dizer que tens direito, nem que podes acumular apoios.')
      ),
      el('h3', {}, 'O que mudou'),
      lista(
        it([roda(8, '#cdef6a'), roda(3, '', '#cdef6a')], 'Anel verde-lima: ', 'mudou no período escolhido. Quanto mais recente, mais brilha.'),
        it([roda(8, '#e2faf1', '', {'stroke-dasharray': '3 3'}), roda(3, '', '#e2faf1')], 'Anel branco a tracejado: ', 'lei aprovada, por publicar. Ainda não está em vigor.'),
        it([roda(3.4, '', css(MENTA, 1))], 'Ponto na linha do tempo: ', 'dia em que uma lei já publicada começa a aplicar-se. Nesse dia, o mapa volta a mostrá-la.')
      ),
      el('h3', {}, 'As cores'),
      lista(...ORDEM.map(a => it([roda(6, '', css(AREAS[a].cor, 1))], AREAS[a].nome, ''))),
      el('h3', {}, 'Os botões'),
      el('p', {}, '«3D» mostra a montanha e «De cima» mostra o mapa raso. Arrasta para rodar. «Aproximar» e «Afastar» mudam a distância; no computador, também Ctrl com a roda do rato. O mapa está parado: «Animar» põe a luz a correr pelas linhas.'),
      el('p', {cls: 'atlas-mudo'}, 'O céu e as estrelas são cenário. Esta é uma versão piloto: faltam apoios, condições e leis.'),
      el('p', {}, el('button', {type: 'button', cls: 'atlas-guia', on: verLista}, 'Ver em lista'))
    );
  }

  // ---------------------------------------------------------------- lista
  // Tudo o que o mapa diz, em texto e sem canvas: cada nó com o mesmo corpo da ficha, e as ligações a saltar dentro da lista
  function fazLista() {
    const salta = (id, t) => el('a', {href: '#' + id}, t),
      ligacoes = (l, nome) => el('ul', {'aria-label': nome}, ...l.map(x => el('li', {'data-lig': x.id}, salta('lista-' + x.n.id, x.n.nome + antigo(x.n)), x.meta ? el('small', {}, x.meta) : null))),
      titulo = t => el('p', {cls: 'atlas-rotulo'}, t),
      mudancas = evs => el('ul', {'aria-label': 'O que mudou'}, ...evs.map(e => el('li', {}, salta('lista-ev-' + e.id, e.titulo), el('small', {}, quandoFoi(e))))),
      dobra = (id, nome, nota, ...corpo) => el('details', {id: 'lista-' + id}, el('summary', {}, el('b', {}, nome), nota ? el('small', {}, nota) : null), ...corpo),
      noMapa = n => g && el('p', {}, el('button', {type: 'button', 'data-mapa': n.id, 'aria-label': 'Ver no mapa: ' + n.nome}, 'Ver no mapa')),
      // o que importa saber antes de abrir: que lei é, ou o dia em que um apoio começa ou acaba
      nota = n => {
        const t = n.transicao;
        if (n.tipo === 'diploma') return n.cume ? '' : n.desc;
        if (n.antigo) return fechado(n);
        if (!t || S.quando >= t.data) return '';
        return t.acaba ? soAte(new Date(Date.parse(t.data) - DIA).toISOString().slice(0, 10)) : 'Começa a ' + curta(t.data);
      },
      areas = ORDEM.map(a => [
        el('h3', {id: 'lista-area-' + a, tabindex: '-1'}, AREAS[a].nome),
        ...['situacao', 'apoio', 'condicao', 'valor', 'quem', 'lei', 'cume'].flatMap(k => {
          const l = S.nos.filter(n => n.area === a && grupo(n) === k);
          return l.length ? [el('h4', {}, GRUPOS[k]), ...l.map(n => dobra(n.id, n.nome + antigo(n), nota(n), ...corpoDoNo(n, titulo, ligacoes, mudancas), noMapa(n)))] : [];
        })
      ]),
      evs = S.eventos.filter(e => e.data <= S.quando);
    $('atlas-texto-corpo').replaceChildren(
      el('nav', {'aria-label': 'Partes da lista'}, ...ORDEM.map(a => salta('lista-area-' + a, AREAS[a].nome)), salta('lista-mudancas', 'O que mudou'), g ? salta('atlas', 'Voltar ao mapa') : ''),
      ...areas.flat(),
      el('h3', {id: 'lista-mudancas', tabindex: '-1'}, 'O que mudou'),
      ...evs.map(e => dobra('ev-' + e.id, e.titulo, longa(e.data), blocoMudanca(e, ligacoes)))
    );
    $('atlas-texto').hidden = false;
  }
  // Leva o ecrã e o foco a um sítio da lista, e abre-o
  function vaiA(id) {
    const e = $(id);
    if (e.tagName === 'DETAILS') e.open = true;
    e.scrollIntoView();
    (e.tagName === 'DETAILS' ? e.firstChild : id === 'atlas' ? tela : e).focus({preventScroll: true});
  }
  function verLista() {
    const n = S.sel;
    cheio(false);
    if (S.aberta) gaveta(false);
    vaiA(n ? 'lista-' + n.id : 'atlas-texto-titulo');
  }
  function gestosDaLista() {
    $('atlas-ver-lista').onclick = e => {
      e.preventDefault();
      verLista();
    };
    $('atlas-texto').addEventListener('click', e => {
      const a = e.target.closest('a[href^="#"]'),
        b = e.target.closest('[data-mapa]');
      if (a) {
        e.preventDefault();
        vaiA(a.getAttribute('href').slice(1));
      } else if (b) {
        raiz.scrollIntoView();
        abre(S.por.get(b.dataset.mapa), b);
      }
    });
  }
  function fechaLegenda() {
    mostra(escolhido() ? 'ficha' : 'mudancas');
    if (tel()) gaveta(false);
    $('atlas-ler').focus({preventScroll: true});
  }

  // ---------------------------------------------------------------- comandos
  function vista(plano) {
    S.planoAlvo = plano;
    raiz.classList.toggle('atlas-raso', !!plano);
    $('atlas-3d').setAttribute('aria-pressed', String(!plano));
    $('atlas-plano').setAttribute('aria-pressed', String(!!plano));
    if (escolhido()) olha(...olhar);
    else centra();
    acorda(2200);
  }
  // Com o mapa animado, a luz corre pelas linhas e as marcas dos anéis rodam. A câmara nunca anda sozinha
  function anima(sim) {
    S.parado = !sim;
    const b = $('atlas-pausa');
    b.querySelector('span').textContent = sim ? 'Parar' : 'Animar';
    b.setAttribute('aria-label', sim ? 'Parar o movimento' : 'Animar o mapa');
    b.querySelector('path').setAttribute('d', sim ? 'M4 3h3v10H4zM9 3h3v10H9z' : 'M4 2.5v11l9-5.5z');
    acorda();
  }
  function cheio(sim) {
    if (sim === raiz.classList.contains('atlas-cheio')) return;
    raiz.classList.toggle('atlas-cheio', sim);
    document.documentElement.classList.toggle('atlas-sem-deslizar', sim);
    $('atlas-cheio').setAttribute('aria-pressed', String(sim));
    $('atlas-cheio').querySelector('span').textContent = sim ? 'Sair do ecrã inteiro' : 'Ecrã inteiro';
    if (g) mede();
  }
  function comandos() {
    $('atlas-visita').onclick = e => paragem(0, e.currentTarget);
    $('atlas-3d').onclick = () => vista(0);
    $('atlas-plano').onclick = () => vista(1);
    $('atlas-pausa').onclick = () => anima(S.parado);
    $('atlas-perto').onclick = () => zoom(0.72);
    $('atlas-longe').onclick = () => zoom(1.39);
    $('atlas-centrar').onclick = () => (escolhido() ? limpa() : centra());
    $('atlas-cheio').onclick = () => cheio(!raiz.classList.contains('atlas-cheio'));
    $('atlas-ler').onclick = () => {
      if (!$('atlas-legenda').hidden) return fechaLegenda();
      mostra('legenda');
      if (tel()) gaveta(true);
      $('atlas-legenda').querySelector('h2').focus({preventScroll: true});
    };
    $('atlas-pega').onclick = () => {
      if (S.aberta && escolhido()) return limpa(true);
      if (!S.aberta && !escolhido()) mostra('mudancas');
      gaveta(!S.aberta);
    };
    $('atlas-rever').onclick = rever;
    raiz.querySelectorAll('[data-janela]').forEach(b => {
      b.onclick = () => mudaJanela(Number(b.dataset.janela));
    });
    raiz.querySelectorAll('[data-por]').forEach(b => {
      b.onclick = () => {
        S.explora = b.dataset.por;
        if (S.area || (S.sel && S.sel.tipo === 'situacao')) limpa();
        chips();
      };
    });
    const campo = $('atlas-pesquisa'),
      achados = $('atlas-resultados'),
      esconde = () => {
        achados.hidden = true;
      };
    campo.oninput = () => {
      const texto = semAcento(campo.value.trim()),
        l = texto.length < 2 ? [] : S.nos.filter(n => semAcento(n.nome + ' ' + n.desc).includes(texto)).slice(0, 7);
      achados.hidden = texto.length < 2;
      $('atlas-achados').textContent = achados.hidden ? '' : l.length ? plural(l.length, 'resultado', 'resultados') : 'Sem resultados neste mapa';
      achados.replaceChildren(...(l.length ? l.map(n => el('li', {}, botaoNo(n, TIPOS[n.tipo]))) : [el('li', {cls: 'atlas-mudo'}, 'Sem resultados neste mapa.')]));
    };
    campo.onkeydown = e => {
      const b = !achados.hidden && achados.querySelector('button');
      if (!b || !['Enter', 'ArrowDown'].includes(e.key)) return;
      e.preventDefault();
      if (e.key === 'Enter') b.click();
      else b.focus();
    };
    achados.addEventListener('click', e => {
      if (!e.target.closest('button')) return;
      campo.value = '';
      volta = campo;
      esconde();
    });
    document.addEventListener('click', e => {
      if (!e.target.closest('.atlas-procura')) esconde();
    });
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      if (!achados.hidden) esconde();
      else if (!$('atlas-legenda').hidden) fechaLegenda();
      else if (escolhido() || S.aberta) limpa(true);
      else if (raiz.classList.contains('atlas-cheio')) cheio(false);
    });
    if (q) linhaDoTempo();
  }
  function linhaDoTempo() {
    let arrasta = false;
    const escolhe = e => {
      const r = fita.getBoundingClientRect(),
        d = dominio(),
        t = d.ini + prende((e.clientX - r.left - 8) / (r.width - 16), 0, 1) * (d.fim - d.ini),
        o = S.dias.slice().sort((a, b) => Math.abs(Date.parse(a.data) - t) - Math.abs(Date.parse(b.data) - t))[0];
      if (o && o !== S.dia) vaiAoDia(o, {});
    };
    fita.addEventListener('pointerdown', e => {
      if (!S.dias.length) return;
      arrasta = true;
      fita.setPointerCapture(e.pointerId);
      escolhe(e);
    });
    fita.addEventListener('pointermove', e => arrasta && escolhe(e));
    ['pointerup', 'pointercancel'].forEach(k =>
      fita.addEventListener(k, () => {
        arrasta = false;
      })
    );
    fita.addEventListener('keydown', e => {
      const n = S.dias.length,
        i = S.dia ? S.dias.indexOf(S.dia) : n,
        j = {ArrowLeft: i - 1, ArrowDown: i - 1, ArrowRight: i + 1, ArrowUp: i + 1, Home: 0, End: n - 1}[e.key];
      if (j === undefined || !n) return;
      e.preventDefault();
      vaiAoDia(S.dias[prende(j, 0, n - 1)], {});
    });
  }

  // ---------------------------------------------------------------- gestos
  const dedos = new Map();
  function gestos() {
    let toque = null,
      pinca = 0;
    const lugar = e => {
        const r = tela.getBoundingClientRect();
        return {x: e.clientX - r.left, y: e.clientY - r.top};
      },
      aproxima = f => {
        cam.dist = prende(cam.dist * f, 300, 3000);
      },
      sob = (p, folga) => {
        let m = null,
          md = 1e9;
        S.nos.forEach(n => {
          if (n.tapa > 0.7) return;
          const d = Math.hypot(n.sx - p.x, n.sy - p.y) - (n.d > 0 ? 2 : 0);
          if (d < Math.max(folga, (n.cume ? 26 : 12) * n.s) && d < md) {
            md = d;
            m = n;
          }
        });
        return m;
      };
    tela.addEventListener('pointerdown', e => {
      tela.setPointerCapture(e.pointerId);
      dedos.set(e.pointerId, lugar(e));
      toma();
      toque = dedos.size === 1 ? Object.assign({mexeu: false}, lugar(e)) : null;
      pinca = 0;
    });
    tela.addEventListener('pointermove', e => {
      const p = lugar(e),
        d = dedos.get(e.pointerId);
      if (!d) {
        if (e.pointerType !== 'mouse') return;
        const n = escolhido() ? null : sob(p, 13);
        tela.classList.toggle('toca', !!sob(p, 13));
        if (n !== S.sobre) {
          S.sobre = n;
          foca();
        }
        return;
      }
      const dx = p.x - d.x,
        dy = p.y - d.y;
      if (toque && !toque.mexeu && Math.hypot(p.x - toque.x, p.y - toque.y) < 6) return;
      d.x = p.x;
      d.y = p.y;
      toma();
      if (dedos.size > 1) {
        const v = [...dedos.values()],
          n = Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y);
        if (pinca && n) aproxima(pinca / n);
        pinca = n;
        return;
      }
      if (toque) toque.mexeu = true;
      tela.classList.add('pega');
      if (S.plano > 0.5) {
        const s = F / D;
        cam.x -= (dx * cY + dy * sY) / s;
        cam.z -= (-dx * sY + dy * cY) / s;
      } else {
        cam.yaw -= dx * 0.0052;
        cam.pitch = prende(cam.pitch + dy * 0.0042, 0.08, 1.5);
      }
    });
    const solta = e => {
      if (!dedos.delete(e.pointerId)) return;
      tela.classList.remove('pega');
      if (e.type === 'pointerup' && toque && !toque.mexeu) {
        const n = sob(lugar(e), e.pointerType === 'mouse' ? 13 : 24);
        S.sobre = null;
        if (n) abre(n);
        else if (escolhido()) limpa();
      }
      if (!dedos.size) toque = null;
      pinca = 0;
    };
    tela.addEventListener('pointerup', solta);
    tela.addEventListener('pointercancel', solta);
    tela.addEventListener('pointerleave', () => {
      if (!S.sobre || dedos.size) return;
      S.sobre = null;
      foca();
    });
    // A roda do rato continua a deslizar a página: o mapa ocupa o ecrã e não pode prender quem quer ler a lista por baixo.
    // Aproxima no ecrã inteiro e com Ctrl, que é também o que enviam dois dedos no painel tátil de um portátil
    tela.addEventListener(
      'wheel',
      e => {
        if (!e.ctrlKey && !e.metaKey && !raiz.classList.contains('atlas-cheio')) return;
        e.preventDefault();
        toma();
        aproxima(Math.exp(prende(e.deltaY, -120, 120) * 0.0012));
      },
      {passive: false}
    );
    tela.addEventListener('dblclick', centra);
    tela.addEventListener('keydown', e => {
      const f = {
        ArrowLeft: () => (cam.yaw += 0.14),
        ArrowRight: () => (cam.yaw -= 0.14),
        ArrowUp: () => (cam.pitch = prende(cam.pitch + 0.08, 0.08, 1.5)),
        ArrowDown: () => (cam.pitch = prende(cam.pitch - 0.08, 0.08, 1.5)),
        '+': () => aproxima(0.88),
        '-': () => aproxima(1.14),
        Home: centra
      }[e.key === '=' ? '+' : e.key];
      if (!f) return;
      e.preventDefault();
      toma();
      f();
    });
  }

  // ---------------------------------------------------------------- medidas
  let larguraAnt = 0;
  function mede(manter) {
    const noEcra = raiz.classList.contains('atlas-cheio'),
      topo = raiz.getBoundingClientRect().top + window.scrollY;
    raiz.style.height = noEcra ? '' : Math.max(500, window.innerHeight - topo) + 'px';
    S.W = raiz.clientWidth;
    S.H = raiz.clientHeight;
    larguraAnt = window.innerWidth;
    S.pe = raiz.querySelector('.atlas-pe').offsetHeight;
    S.pega = $('atlas-pega').offsetHeight;
    raiz.style.setProperty('--pe', S.pe + 'px');
    raiz.style.setProperty('--pega', S.pega + 'px');
    acertaTapado();
    zonasDe = -1e9;
    S.dpr = Math.min(window.devicePixelRatio || 1, S.nivel > 2 ? 2 : 3);
    tela.width = Math.round(S.W * S.dpr);
    tela.height = Math.round(S.H * S.dpr);
    if (S.gl) {
      const n = nivel(),
        alto = S.H - (tel() ? S.pe + S.pega : 0), // no telemóvel, o que fica debaixo dos botões não se desenha
        f = Math.min(1, S.dpr > 1.6 ? n.denso / S.dpr : 1, Math.sqrt(n.teto / (S.W * alto * S.dpr * S.dpr)));
      $('atlas-cena').style.height = alto + 'px';
      cena.mede(S.W, alto, Math.round(S.W * S.dpr * f), Math.round(alto * S.dpr * f));
    }
    const r = fita.getBoundingClientRect();
    fitaW = r.width;
    fitaH = r.height;
    fita.width = Math.round(fitaW * S.dpr);
    fita.height = Math.round(fitaH * S.dpr);
    fitaPor = true;
    esvazia(letras);
    esvazia(selos);
    pintaFundo();
    if (!manter && S.pronto) {
      if (escolhido()) olha(...olhar);
      else {
        cam.dist = distBase();
        cam.pitch = inclina();
      }
    }
    acorda();
  }

  // ---------------------------------------------------------------- ciclo
  // Só se desenha enquanto há alguma coisa a mudar: um toque, um voo, uma luz a correr ou o mapa animado. Depois fica a
  // última imagem e o ciclo pára. Com a página escondida ou o mapa fora do ecrã, também
  let pedido = 0,
    ult = 0,
    seguidas = 0, // imagens sem parar; a seguir a uma pausa recomeça, para a espera não passar por lentidão do aparelho
    lento = 0,
    espera = 0;
  function pede() {
    if (!S.visivel || document.hidden) seguidas = 0;
    else if (g && !pedido) pedido = requestAnimationFrame(quadro);
  }
  function acorda(ms) {
    S.acordado = Math.max(S.acordado, performance.now() + (ms || 900));
    pede();
  }
  // Fica em 2D e devolve a memória da placa gráfica
  function largaCena() {
    cena.larga();
    cena = null;
  }
  // A cena em WebGL2 assim que estiver compilada; até lá, e sem ela, 2D
  function modoDeDesenho() {
    if (cena && cena.perdida()) largaCena();
    const gl = !!cena && cena.pronta();
    if (gl === S.gl) return;
    S.gl = gl;
    raiz.dataset.cena = gl ? 'webgl' : '2d';
    lento = 0; // as primeiras imagens da cena não contam para medir o aparelho
    espera = performance.now() + 1200;
    mede(true);
  }
  // O aparelho não acompanha: menos efeitos, a mesma nitidez; em último caso, 2D
  function adapta(tm) {
    if (CFG.nivel != null || tm < espera || lento <= nivel().alvo) return;
    espera = tm + 1800;
    if (S.nivel < niveis().length - 1) S.nivel = Math.min(niveis().length - 1, S.nivel + (lento > nivel().alvo * 1.9 ? 2 : 1));
    else if (S.gl) {
      largaCena();
      S.nivel = 1;
    } else return;
    lento = 0;
    modoDeDesenho();
    mede(true);
  }
  function quadro(tm) {
    pedido = 0;
    // 30 imagens por segundo num aparelho lento e, para poupar bateria, no telemóvel ao fim de um minuto sem lhe tocarem.
    // Entre duas imagens passam pelo menos 30 ms: dá 30 por segundo em ecrãs de 60, 90 e 120 Hz (com 25 ms, um de 120 Hz fazia 40)
    const descanso = tel() && tm - S.ultToque > 60000,
      poupa = nivel().calma || descanso;
    if (tm - ult < (poupa ? 30 : 13)) return pede();
    modoDeDesenho();
    if (S.gl && cena.ocupada()) return pede(); // a placa ainda vai nas imagens anteriores
    const dt = seguidas ? Math.min(400, tm - ult) : 16;
    ult = tm;
    if (seguidas > 1) lento = lento ? lento + (Math.min(dt, 250) - lento) * (1 - Math.exp(-dt / 700)) : dt;
    if (seguidas > 12 && (nivel().calma || !descanso)) adapta(tm);
    // o relógio da cena anda com o mapa animado ou enquanto houver luz a chegar; arranca e pára devagar
    const corre = !S.parado || S.cometas.length || S.ondas.length || S.choques.length || S.bandas.length;
    S.ritmo += ((corre ? 1 : 0) - S.ritmo) * (S.calmo ? 1 : 1 - Math.exp(-dt / 220));
    if (!corre && S.ritmo < 0.02) S.ritmo = 0;
    S.t += (Math.min(dt, 100) / 1000) * S.ritmo;
    passou = dt;
    mexe = false;
    S.plano = chega(S.plano, S.planoAlvo, 240);
    S.nos.forEach(n => {
      n.calor = n.calor < 0.03 ? 0 : n.calor * Math.exp(-dt / 900);
      n.foc = chega(n.foc, S.foco && !S.foco.has(n) ? 0 : 1, 120);
      n.giro += (dt / 1000) * S.ritmo * (0.2 + Math.min(n.calor, 1.2) * 1.2);
    });
    poe_nos();
    const v = cam.voo;
    if (v) {
      const u = suave(prende((tm - v.t0) / v.dur, 0, 1));
      Object.keys(v.para).forEach(k => {
        cam[k] = mistura(v.de[k], v.para[k], u);
      });
      if (tm - v.t0 > v.dur) cam.voo = null;
    }
    const chegaram = S.cometas.filter(c => S.t - c.t0 >= c.dur);
    S.cometas = S.cometas.filter(c => S.t - c.t0 < c.dur);
    chegaram.forEach(c => c.fim && c.fim());
    S.choques = S.choques.filter(c => S.t - c.t0 < 3.4);
    S.bandas = S.bandas.filter(b => S.t - b.t0 < 2.4);
    S.ondas = S.ondas.filter(o => S.t - o.t0 < 0.95);
    if (S.gl) pintaGL();
    else pinta2D();
    pintaFita();
    S.quadros++;
    seguidas++;
    if (S.ritmo || mexe || cam.voo || tm < S.acordado || S.nos.some(n => n.calor)) return pede();
    seguidas = 0;
    if (cena && !S.gl) setTimeout(pede, 100); // os programas da cena ainda estão a compilar
  }

  // ---------------------------------------------------------------- arranque
  // Monta o mapa no dia de hoje, em Lisboa. Uma ligação com «ate» desaparece no dia seguinte; com «desde», diz a partir de quando
  // vale. Um apoio com «transicao» mostra o texto de antes ou o de depois e, se acaba, deixa de aparecer como aberto a pedidos
  let dados = '';
  function monta() {
    const d = JSON.parse(dados);
    S.quando = hoje();
    S.leis = d.leis;
    S.por.clear();
    d.nos.forEach(n => {
      n.liga = [];
      n.antigo = !!n.transicao && !!n.transicao.acaba && S.quando >= n.transicao.data;
      S.por.set(n.id, n);
    });
    S.nos = d.nos;
    S.lig = d.ligacoes
      .filter(l => !l.ate || l.ate >= S.quando)
      .map(l => {
        const o = {id: l.id, tipo: l.tipo, doc: l.base === 'documentada', fonte: l.fonte, artigo: l.artigo, nota: l.nota, desde: l.desde, ate: l.ate, a: S.por.get(l.de), b: S.por.get(l.para), fase: sorte(l.id, 2)};
        o.a.liga.push(o);
        o.b.liga.push(o);
        return o;
      });
    // uma lei publicada pode só começar a aplicar-se meses depois: nesse dia volta ao mapa, sem mexer nos dados
    const comecos = d.eventos.filter(e => e.comeca).map(e => Object.assign({}, e, {id: e.id + '-comeca', data: e.efeitos, titulo: e.comeca, publicada: e.data}));
    S.eventos = d.eventos
      .concat(comecos)
      .sort((a, b) => (a.data < b.data) - (a.data > b.data)) // da mais recente para a mais antiga
      .map(e => Object.assign({}, e, {nos: e.nos.map(i => S.por.get(i)), de: e.de ? S.por.get(e.de) : null}));
    dispoe();
    poe_nos();
    S.lig.forEach(l => {
      const c = Math.hypot(l.a.x - l.b.x, l.a.y - l.b.y, l.a.z - l.b.z);
      // a cor é a do apoio ou da situação; entre leis, a da lei
      const dono = [l.a, l.b].find(n => anel(n) === 'apoio') || (l.a.cume ? l.b : l.a);
      l.tom = l.a.cume ? entre(l.b.tom, MENTA, 0.6) : dono.tom;
      l.sobe = 14 + c * 0.09;
      l.tracos = Math.max(5, Math.round(c / 15));
    });
    // dados de ensaio nunca se confundem com os oficiais
    if (d.ensaio && !raiz.querySelector('.atlas-ensaio')) raiz.querySelector('.atlas-topo').append(el('p', {cls: 'atlas-ensaio'}, 'Ensaio: dados de teste, sem valor oficial.'));
    fazLista();
    chips();
    mudaJanela(S.janela);
  }
  // A página ficou aberta de um dia para o outro
  function mudouODia() {
    if (hoje() === S.quando) return;
    const n = S.sel && S.sel.id;
    limpa();
    monta();
    if (n) abre(S.por.get(n));
  }
  fetch('/data/atlas.json')
    .then(r => {
      if (!r.ok) throw new Error(r.status);
      return r.text();
    })
    .then(t => {
      dados = t;
      monta();
      legenda();
      comandos();
      gestosDaLista();
      anima(false);
      if (g) {
        criaCena();
        gestos();
        S.W = raiz.clientWidth;
        if (tel()) S.nivel = CFG.nivel == null ? 1 : CFG.nivel;
        mede();
        S.ultToque = performance.now();
        cam.dist = distBase();
        cam.pitch = inclina();
        S.pronto = true;
        if ('IntersectionObserver' in window)
          new IntersectionObserver(l => {
            S.visivel = l[0].isIntersecting;
            pede();
          }).observe(raiz);
        document.addEventListener('visibilitychange', () => {
          if (document.hidden) {
            paraRever();
            return pede();
          }
          mudouODia();
          acorda();
        });
        let aMedir = 0;
        window.addEventListener('resize', () => {
          clearTimeout(aMedir); // só no fim: a cada medida refazem-se as imagens da placa gráfica
          aMedir = setTimeout(() => {
            if (window.innerWidth !== larguraAnt || Math.abs(window.innerHeight - S.H - raiz.offsetTop) > 120) mede();
          }, 150);
        });
        menos.addEventListener('change', () => {
          S.calmo = menos.matches;
          if (S.calmo) {
            S.cometas = [];
            S.ondas = [];
            S.choques = [];
            S.bandas = [];
            anima(false);
          }
        });
        if (document.fonts && document.fonts.load)
          Promise.all([document.fonts.load('700 14px "TD Titulos"'), document.fonts.load('600 12px "TD Titulos"')])
            .then(() => {
              esvazia(letras);
              fitaPor = true;
              acorda();
            })
            .catch(() => {});
      } else raiz.classList.add('atlas-sem-mapa'); // sem desenho, fica o texto
      const pedida = location.hash.slice(1),
        inicial = S.por.get(pedida);
      if (inicial) abre(inicial);
      else if (/^lista-/.test(pedida) && $(pedida)) vaiA(pedida);
      raiz.setAttribute('data-pronto', '1');
      pede();
    })
    .catch(e => {
      $('atlas-estado').replaceChildren('Não foi possível carregar o mapa. Recarrega a página ou lê os ', el('a', {href: '/#guias-de-apoios'}, 'guias por tema'), '.');
      console.error('Atlas:', e);
    });
  window.AtlasDireitos = {estado: S, camara: cam, abre: id => abre(S.por.get(id)), cena: () => cena};
})();
