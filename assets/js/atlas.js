/* Atlas dos direitos: dados, câmara, interação e texto. A forma da rede vem de atlas-rede.js e a cena em WebGL2 está em
   atlas-cena.js; sem WebGL2, desenha-se tudo aqui, em 2D.
   Lê-se do centro para fora: a Constituição, as leis, quem trata e o IAS, os apoios e as condições e, nas pontas, a
   situação da pessoa. A luz corre nesse sentido. O verde-lima só marca o que mudou, e só o que já saiu em Diário da
   República larga luz verde-lima pelo mapa. Os fios finos sem nó nas pontas e a poeira são cenário.
   Escolher um nó junta à volta dele tudo a que está ligado. Quem pede menos movimento ao aparelho vê o mapa parado, e
   «Parar» pára-o para toda a gente. A lista por baixo do mapa diz tudo o que ele diz e não precisa de canvas.
   Só lê data/atlas.json: não envia nada e não guarda nada no navegador. */
(function () {
  'use strict';
  const CFG = Object.assign({gl: true, forca: false, nivel: null, parado: false}, window.ATLAS || {}); // para os testes
  const $ = id => document.getElementById(id),
    raiz = $('atlas'),
    tela = $('atlas-tela'),
    fita = $('atlas-fita'),
    g = tela.getContext ? tela.getContext('2d') : null,
    q = g ? fita.getContext('2d') : null,
    menos = window.matchMedia('(prefers-reduced-motion: reduce)'), // a pessoa pediu menos movimento
    REDE = window.AtlasRede,
    C = window.AtlasCena;
  const TAU = Math.PI * 2,
    DIA = 864e5,
    LIMA = [205, 239, 106],
    CLARO = [226, 250, 241],
    MENTA = [120, 240, 200];

  // As cores das áreas, na ordem em que a cena as recebe
  const AREAS = {
    parentalidade: {nome: 'Parentalidade', curto: 'Parentalidade', cor: [255, 163, 168]},
    protecao: {nome: 'Proteção social', curto: 'Proteção social', cor: [126, 242, 160]},
    desemprego: {nome: 'Desemprego', curto: 'Desemprego', cor: [70, 230, 212]},
    carreira: {nome: 'Carreira e reforma', curto: 'Reforma', cor: [255, 184, 96]},
    incapacidade: {nome: 'Incapacidade', curto: 'Incapacidade', cor: [196, 184, 255]},
    doenca: {nome: 'Doença', curto: 'Doença', cor: [128, 204, 255]}
  };
  // nos textos, as áreas seguem a ordem das situações de vida
  const ORDEM = ['desemprego', 'doenca', 'parentalidade', 'incapacidade', 'carreira', 'protecao'],
    GRUPO = {situacao: 'situacao', prestacao: 'apoio', direito: 'apoio', requisito: 'condicao', instituicao: 'quem', valor: 'valor', diploma: 'lei'},
    TIPOS = {situacao: 'Situação de vida', prestacao: 'Apoio', direito: 'Direito', requisito: 'Condição', instituicao: 'Quem trata', valor: 'Valor de referência', diploma: 'Lei'},
    GRUPOS = {situacao: 'Situações de vida', apoio: 'Apoios', condicao: 'Condições', valor: 'Valores de referência', quem: 'Quem trata', lei: 'Leis', cume: 'Constituição'},
    CELULAS = {situacao: 0, apoio: 1, condicao: 2, quem: 3, valor: 4, lei: 5, cume: 6}, // o desenho de cada tipo, em atlas-cena.js
    RELACOES = {
      GIVES_ACCESS_TO: ['Pode dar acesso a', 'Pode resultar de'],
      REQUIRES: ['Exige', 'É condição de'],
      CALCULATED_WITH: ['As contas usam', 'Entra nas contas de'],
      REGULATED_BY: ['Regulado por', 'Regula'],
      ADMINISTERED_BY: ['Quem trata', 'Trata de'],
      CAN_ACCUMULATE_WITH: ['Pode acumular com', 'Pode acumular com'],
      REPLACES: ['Substitui', 'Substituído por'],
      AMENDED_BY: ['Alterado por', 'Altera']
    },
    // o que quer dizer cada ligação, para quem lhe toca
    SENTIDO = {
      GIVES_ACCESS_TO: 'Quem tem o primeiro pode, em certas condições, vir a ter o segundo.',
      REQUIRES: 'Esta condição é uma das que a lei pede. Pode haver outras.',
      CALCULATED_WITH: 'As contas deste apoio usam este valor.',
      REGULATED_BY: 'As regras deste apoio estão nesta lei.',
      ADMINISTERED_BY: 'Este serviço trata do apoio.',
      CAN_ACCUMULATE_WITH: 'Podes receber os dois ao mesmo tempo, nas condições que a lei diz.',
      REPLACES: 'O primeiro apoio toma o lugar do segundo.',
      AMENDED_BY: 'A segunda lei altera a primeira.'
    };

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
    grupo = n => (n.cume ? 'cume' : GRUPO[n.tipo]);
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
    lig: [], // as que valem hoje
    todas: [], // e as que já valeram: a rede é tecida uma vez, com todas
    fixos: [], // o meio de cada área e o que se vê ao longe: é onde se prende o tecido
    eventos: [],
    por: new Map(),
    leis: {},
    quando: '', // o dia de Lisboa com que o mapa foi montado
    dias: [], // as alterações do período, juntas por dia, da mais antiga para a mais recente
    janela: 365,
    explora: 'situacao',
    sel: null,
    selLig: null, // uma ligação escolhida
    area: null,
    dia: null,
    visita: null, // número da paragem da visita guiada
    sobre: null, // debaixo do rato: um nó, uma ligação ou o nome de uma área
    sobreLig: null,
    sobreZona: null,
    foco: null, // o que fica aceso; o resto apaga-se
    plano: 0,
    planoAlvo: 0,
    alto: false, // ecrã mais alto do que largo: a rede vira-se ao alto
    calmo: menos.matches, // sem voos nem luz a correr
    parado: CFG.parado || menos.matches,
    ritmo: 0, // velocidade do relógio da cena: 0 parado, 1 a andar
    t: 40, // relógio da cena, em segundos: pára com o mapa
    tv: 0, // relógio das transições: anda sempre que se desenha
    entra: 0, // segundos desde que a rede começou a nascer
    deriva: 1, // quanto a câmara balança sozinha
    folego: 1, // quanto a rede respira
    vida: 0, // amplitude do movimento da rede, em unidades do mapa
    W: 0,
    H: 0,
    dpr: 1,
    topo: 80, // onde acaba o título e começam os botões de baixo
    pe: 84,
    pega: 0,
    nivel: CFG.nivel || 0, // 0 é o detalhe todo; sobe quando o aparelho não acompanha
    gl: false,
    cometas: [],
    marcos: [], // o que está marcado para daqui a pouco, no relógio das transições
    chamada: null,
    rever: 0,
    aberta: false, // painel aberto
    visivel: true,
    pronto: false,
    quadros: 0,
    acordado: 0, // desenha pelo menos até esta hora
    ultToque: 0,
    ultMexe: 0
  };
  const cam = {yaw: 0, pitch: 0, dist: 1000, x: 0, y: 0, z: 0, voo: null, vy: 0, vp: 0},
    CHEGOU = 9, // ao fim destes segundos a rede já nasceu toda
    LADO = 400, // largura do painel no computador
    tel = () => S.W < 820,
    escolhido = () => S.sel || S.selLig || S.area || S.dia || S.visita !== null,
    vizinhos = (n, soDoc) => n.liga.filter(l => !soDoc || l.doc).map(l => (l.a === n ? l.b : l.a)),
    // marca «f» para daqui a «s» segundos
    depois = (s, f) => (S.calmo ? f() : S.marcos.push([S.tv + s, f]));

  // ---------------------------------------------------------------- a rede e o seu movimento
  const raioDe = n => ({cume: 19, situacao: 15, apoio: 5.5 + n.peso * n.peso * 0.44, condicao: 5.6 + n.peso * 0.8, quem: 8.5, valor: 9, lei: 8}[grupo(n)]) * (tel() ? 1.25 : 1);
  let cg = 1,
    sg = 0;
  // de lugar na rede para lugar no mundo: a respiração, que é a mesma da cena, e a volta ao alto
  function mundo(p, o) {
    const T = S.t,
      A = S.vida,
      x = p[0] * 0.0062,
      y = p[1] * 0.0062,
      z = p[2] * 0.0062,
      a = p[0] + A * (Math.sin(y * 1.7 + T * 0.31) + Math.sin(z * 2.3 - T * 0.23 + 1.7)),
      b = p[1] + A * (Math.sin(z * 1.9 + T * 0.27 + 0.6) + Math.sin(x * 2.1 + T * 0.19 + 4.1));
    o.x = a * cg - b * sg;
    o.y = a * sg + b * cg;
    o.z = (p[2] + A * (Math.sin(x * 1.6 - T * 0.25 + 2.2) + Math.sin(y * 2.2 + T * 0.21 + 0.9))) * (1 - suave(S.plano));
    return o;
  }
  const deitado = (x, y, z) => [x * cg + y * sg, -x * sg + y * cg, z], // o contrário da volta
    aoAlto = p => [p[0] * cg - p[1] * sg, p[0] * sg + p[1] * cg, p[2]];
  // A mesma rede serve um ecrã deitado e um ao alto: vira-se e estica-se para encher o espaço que há
  function volta0() {
    S.alto = S.H > S.W * 1.05;
    cg = S.alto ? 0 : 1;
    sg = S.alto ? -1 : 0;
    const p = palco(true),
      eixo = S.alto ? p.h / p.w : p.w / p.h,
      k = Math.sqrt(prende(eixo / 1.45, 0.72, 1.6)),
      kx = prende(k, 0.88, 1.22),
      ky = prende(1 / k, 0.88, 1.12);
    S.nos.forEach(n => {
      const quieto = n.vai === n.base;
      n.base = [n.casa[0] * kx, n.casa[1] * ky, n.casa[2]];
      if (!quieto) return;
      n.vai = n.quieto = n.base;
      n.pos = n.base.slice();
    });
    S.fixos.forEach((f, i) => {
      if (i < ORDEM.length) f.splice(0, 3, S.casas[i][0] * kx, S.casas[i][1] * ky, S.casas[i][2]);
    });
    enquadra(p);
  }
  // Cada nó vai para o seu lugar como preso a uma mola que não balança
  function mexeNos(dt) {
    const passos = Math.min(8, Math.ceil(dt / 17)),
      h = Math.min(dt, 136) / 1000 / passos;
    S.nos.forEach(n => {
      if (n.prox && (S.calmo || S.tv >= n.hora)) {
        n.vai = n.prox;
        n.prox = null;
      }
      if (n.prox) mexe = true;
      if (n.quieto && n.vai === n.quieto) return;
      let longe = 0;
      for (let c = 0; c < 3; c++) {
        if (S.calmo) {
          n.pos[c] = n.vai[c];
          n.vel[c] = 0;
          continue;
        }
        for (let k = 0; k < passos; k++) {
          n.vel[c] += ((n.vai[c] - n.pos[c]) * 34 - n.vel[c] * 11.4) * h;
          n.pos[c] += n.vel[c] * h;
        }
        longe += Math.abs(n.vai[c] - n.pos[c]) + Math.abs(n.vel[c]) * 0.2;
      }
      if (longe < 0.06) {
        n.pos = n.vai.slice();
        n.vel = [0, 0, 0];
        n.quieto = n.vai;
      } else {
        n.quieto = null;
        mexe = vivo = true;
      }
    });
  }
  // «lugar» no mapa em que cada nó deve ficar, com um atraso em segundos
  function manda(n, lugar, atraso) {
    n.prox = lugar;
    n.hora = S.tv + (atraso || 0);
    n.quieto = null;
  }

  // ---------------------------------------------------------------- cena em WebGL2, se o aparelho a tiver
  let cena = null,
    porVir = !!C && CFG.gl; // ainda se vai criar: primeiro aparece a página, depois tece-se a rede
  const CORES = new Float32Array(Object.values(AREAS).flatMap(a => a.cor.map(x => Math.pow(x / 255, 1.6))));
  function criaCena() {
    try {
      if (porVir)
        cena = C.cria($('atlas-cena'), {
          malha: () => REDE.tece(S.nos, S.todas, Object.keys(AREAS), tel() ? 0.7 : 1), // num ecrã pequeno, menos fios enchem o mesmo
          ligs: S.todas,
          area: n => Object.keys(AREAS).indexOf(n.area),
          cores: CORES,
          nNos: S.nos.length + S.fixos.length,
          nLig: S.todas.length,
          forca: CFG.forca,
          perdeu: () => acorda()
        });
    } catch (e) {
      console.warn('Atlas: cena em 2D', e);
    }
    porVir = false;
    if (!cena) em2D();
    else medeCena();
    acorda();
  }

  // ---------------------------------------------------------------- câmara
  const T = {}, // resultado de uma projeção passageira
    M = {};
  let cY = 1,
    sY = 0,
    cP = 1,
    sP = 0,
    F = 900,
    D = 950,
    cx = 0,
    cy = 0;
  function lente() {
    const pl = suave(S.plano),
      tele = 1 + pl * 3,
      balanco = S.deriva * (1 - pl) * balanca(),
      yaw = cam.yaw + balanco * Math.sin(S.t * 0.085),
      p = cam.pitch + balanco * 0.3 * Math.sin(S.t * 0.067 + 1);
    cY = Math.cos(yaw);
    sY = Math.sin(yaw);
    cP = Math.cos(p);
    sP = Math.sin(p);
    F = 900 * tele;
    D = cam.dist * tele;
    const R = palco(),
      k = cx && !S.calmo ? 1 - Math.exp(-passou / 150) : 1;
    cx += (R.x - cx) * k;
    cy += (R.y - cy) * k;
    if (Math.abs(R.x - cx) + Math.abs(R.y - cy) > 0.3) mexe = vivo = true;
  }
  // O retângulo que os botões e o painel deixam livre
  function palco(fechado) {
    const t = tel(),
      aberta = S.aberta && !fechado,
      topo = t ? (aberta ? 14 : S.topo + 4) : 30,
      pe = t ? (aberta ? S.H * 0.48 + 10 : S.pe + S.pega) : S.pe,
      w = S.W - (aberta && !t ? LADO + 44 : 0),
      h = Math.max(120, S.H - pe - topo);
    return {x: w / 2, y: topo + h / 2, w: w, h: h, topo: topo};
  }
  function projeta(n, x, y, z) {
    x -= cam.x;
    y -= cam.y;
    z -= cam.z;
    const X = x * cY - z * sY,
      Z = x * sY + z * cY,
      w = D - (y * sP + Z * cP),
      s = F / Math.max(60, w);
    n.sx = cx + X * s;
    n.sy = cy - (y * cP - Z * sP) * s;
    n.s = s;
    n.w = w;
    return n;
  }
  const noEcra = p => {
    mundo(p, M);
    return projeta(T, M.x, M.y, M.z);
  };
  // De onde se vê a rede toda: os nós cabem no palco enquanto a câmara balança, e o tecido transborda
  const casaDaCamara = {x: 0, y: 0, z: 0, dist: 1000};
  function enquadra(p) {
    const t = tel(),
      o = casaDaCamara,
      B = S.nos.map(n => [aoAlto(n.base), n.cume ? 0 : raioDe(n) * (grupo(n) === 'situacao' ? 1.7 : 1), grupo(n) === 'situacao' ? 24 : 6]),
      vistas = [RUMO - balanca(), RUMO, RUMO + balanca()].map(w => [Math.cos(w), Math.sin(w)]);
    Object.assign(o, {x: 0, y: 0, dist: 1100});
    for (let volta = 0; volta < 9; volta++) {
      let x0 = 1e9,
        x1 = -1e9,
        y0 = 1e9,
        y1 = -1e9;
      vistas.forEach(v =>
        B.forEach(([q, r, nome]) => {
          const x = q[0] - o.x,
            y = q[1] - o.y,
            s = 900 / (o.dist - x * v[1] - q[2] * v[0]),
            sx = (x * v[0] - q[2] * v[1]) * s;
          x0 = Math.min(x0, sx - r * s);
          x1 = Math.max(x1, sx + r * s);
          y0 = Math.min(y0, y * s - r * s - nome); // o nome fica por baixo
          y1 = Math.max(y1, y * s + r * s);
        })
      );
      const s = 900 / o.dist;
      o.x += (x0 + x1) / 2 / s;
      o.y += (y0 + y1) / 2 / s;
      o.dist = prende(o.dist * Math.max((x1 - x0) / (p.w - (t ? 8 : 90)), (y1 - y0) / (p.h - 8)), 420, 3600);
    }
  }
  const RUMO = 0.03,
    INCLINA = 0.08,
    balanca = () => (tel() ? 0.1 : 0.15); // quanto a câmara balança para cada lado, em radianos
  // Quem mexe na câmara manda: pára o voo
  function toma() {
    cam.voo = null;
    cam.livre = true;
    S.ultToque = performance.now();
    if (S.entra < CHEGOU) S.entra = Math.max(S.entra, 5);
    raiz.classList.add('atlas-usado');
    acorda();
  }
  const perto = (a, b) => a + Math.round((b - a) / TAU) * TAU; // o mesmo ângulo, pelo caminho mais curto
  function voa(o, dur) {
    const de = {x: cam.x, y: cam.y, z: cam.z, dist: cam.dist, pitch: cam.pitch, yaw: cam.yaw};
    if (o.yaw != null) o.yaw = perto(o.yaw, cam.yaw);
    cam.vy = cam.vp = 0;
    cam.voo = {t0: S.tv, dur: S.calmo ? 0 : dur || 1.25, de: de, para: Object.assign({}, cam.voo ? cam.voo.para : de, o)};
    acorda();
  }
  const distancia = d => prende(d, 220, Math.max(3000, casaDaCamara.dist)),
    // f < 1 aproxima. Cliques seguidos somam-se
    zoom = f => voa({dist: distancia((cam.voo ? cam.voo.para.dist : cam.dist) * f)}, 0.45);
  function centra(dur) {
    cam.livre = false;
    enquadra(palco());
    voa(Object.assign({pitch: S.planoAlvo ? 0 : INCLINA, yaw: S.planoAlvo ? 0 : RUMO}, casaDaCamara), dur);
  }

  // ---------------------------------------------------------------- a rede arruma-se à volta do que se escolhe
  // Junta «l» à volta de «meio», virados para quem olha e com espaço para o nome de cada um, e leva lá a câmara. O resto da rede
  // abre caminho e recua. Sem «meio», juntam-se à volta do centro do grupo
  let olhar = null;
  function constela(l, meio) {
    olhar = [l, meio];
    const R = palco(),
      t = tel(),
      base = l.map(n => aoAlto(n.base)),
      c = meio ? aoAlto(meio.base) : [0, 1, 2].map(k => base.reduce((s, p) => s + p[k], 0) / l.length),
      dentro = new Set(l),
      indice = new Map(l.map((n, i) => [n, i])),
      ligs = S.lig.filter(x => dentro.has(x.a) && dentro.has(x.b)).map(x => [indice.get(x.a), indice.get(x.b), x.a.cume || x.b.cume ? 190 : 138]),
      // o título e os botões, em píxeis a partir do meio do palco e com o eixo dos y para cima
      Z = cantos().map(z => [z[0] - R.x, R.y - z[1] - z[3], z[0] + z[2] - R.x, R.y - z[1]]);
    // Com «e» píxeis por unidade: os nós encolhem com a distância, os nomes não. Primeiro em roda; se não couberem assim, em favo; se
    // nem assim, vê-se de mais longe. Fica a melhor
    const N = l.length,
      medidas = l.map(nomeMede);
    let A = null;
    for (let volta = 0, e = t ? 1.12 : 1.5; volta < 6 && !(A && A.tapa < 0.8); volta++, e *= 0.84)
      for (const sitio of meio ? [emRoda, emFavo] : [junto, emFavo]) {
        const B = arruma(e, sitio);
        if (!A || B.tapa < A.tapa) A = B;
        if (A.tapa < 0.8) break;
      }
    const {P, e, x0, x1, y0, y1} = A,
      alcance = Math.max(x1 - x0, y1 - y0) / 2;
    // ao meio e o maior que se puder, se assim nada ficar debaixo do título ou dos botões
    let s = Math.min(e * 1.12, R.w / (x1 - x0 + 14 / e), R.h / (y1 - y0 + 14 / e)),
      X = (x0 + x1) / 2,
      Y = (y0 + y1) / 2;
    if (Z.some(z => P.some(p => (p.x + p.w - X) * s > z[0] && (p.x - p.w - X) * s < z[2] && (p.y + p.cima - Y) * s > z[1] && (p.y - p.baixo - Y) * s < z[3]))) {
      s = e;
      X = Y = 0;
    }

    function arruma(e, sitio) {
      const hx = (R.w * 0.48) / e - 5, // uma folga para a perspetiva, que afasta do meio o que está mais perto
        hy = (R.h * 0.48) / e - 4,
        P = l.map((n, i) => {
          const corpo = (n.cume ? REDE.ESFERA + 6 : raioDe(n) * (grupo(n) === 'situacao' ? 1.7 : 1.1)) + 3,
            [larg, alt] = medidas[i];
          return {x: 0, y: 0, w: Math.max(corpo, (larg / 2 + 5) / e), cima: corpo, baixo: corpo + (alt + (n.mud || n.pend ? 10 : 4)) / e}; // o anel do que mudou afasta o nome
        }),
        vao = Math.sqrt((4 * hx * hy) / N), // o espaço que toca a cada um
        folga = 7 / e,
        k0 = indice.get(meio),
        // quanto o nó «i», em (x, y), tapa os outros ou o que está escrito nos cantos, em píxeis
        tapaEm = (i, x, y) => {
          const p = P[i];
          let m = 0;
          P.forEach((q, j) => {
            const ox = p.w + q.w + folga - Math.abs(q.x - x);
            if (j !== i && ox > 0) m = Math.max(m, Math.min(ox, (q.y >= y ? p.cima + q.baixo : p.baixo + q.cima) + folga - Math.abs(q.y - y)));
          });
          Z.forEach(z => (m = Math.max(m, Math.min(Math.min(x + p.w, z[2] / e) - Math.max(x - p.w, z[0] / e), Math.min(y + p.cima, z[3] / e) - Math.max(y - p.baixo, z[1] / e)))));
          return m * e;
        };
      sitio(hx, hy, P);
      for (let volta = 0; volta < 240; volta++) {
        const f = Math.max(0, 1 - volta / 180) * (sitio === emFavo ? 0.008 : 0.05); // no fim, só se afastam
        ligs.forEach(([i, j, longe]) => {
          const a = P[i],
            b = P[j],
            dx = b.x - a.x,
            dy = b.y - a.y,
            d = Math.hypot(dx, dy) + 1e-3,
            k = ((d - Math.min(longe, vao * 1.15)) / d) * f;
          a.x += dx * k;
          a.y += dy * k;
          b.x -= dx * k;
          b.y -= dy * k;
        });
        for (let i = 0; i < N; i++)
          for (let j = i + 1; j < N; j++) {
            const a = P[i],
              b = P[j],
              sobe = b.y >= a.y,
              ox = a.w + b.w + folga - Math.abs(b.x - a.x);
            if (ox <= 0) continue;
            const oy = (sobe ? a.cima + b.baixo : a.baixo + b.cima) + folga - Math.abs(b.y - a.y);
            if (oy <= 0) continue;
            // pelo lado em que falta menos, na proporção do tamanho dos nomes: em ecrãs estreitos, ficam em duas colunas
            if (oy / (a.cima + b.baixo) < ox / (a.w + b.w)) {
              const m = oy * 0.35 * (sobe ? 1 : -1);
              a.y -= m;
              b.y += m;
            } else {
              const m = ox * 0.35 * (b.x >= a.x ? 1 : -1);
              a.x -= m;
              b.x += m;
            }
          }
        P.forEach((p, i) => {
          if (i === k0 && sitio === emRoda) {
            p.x *= 0.6;
            p.y *= 0.6;
          }
          // para fora do que está escrito nos cantos, sempre para o lado do meio
          Z.forEach(z => {
            const ox = Math.min(p.x + p.w, z[2] / e) - Math.max(p.x - p.w, z[0] / e),
              oy = Math.min(p.y + p.cima, z[3] / e) - Math.max(p.y - p.baixo, z[1] / e);
            if (ox <= 0 || oy <= 0) return;
            if (oy < ox) p.y -= Math.sign(z[1] + z[3]) * oy * 0.7;
            else p.x -= Math.sign(z[0] + z[2]) * ox * 0.7;
          });
          p.x = prende(p.x, -hx + p.w, Math.max(-hx + p.w, hx - p.w));
          p.y = prende(p.y, -hy + p.baixo, Math.max(-hy + p.baixo, hy - p.cima));
        });
      }
      // quem mesmo assim ficou em cima de outro muda-se para o sítio livre mais perto; o do meio, só em último caso
      for (let volta = 0; volta < 4; volta++)
        P.forEach((p, i) => {
          if ((i === k0 && volta < 3) || tapaEm(i, p.x, p.y) < 0.8) return;
          let perto = 1e9,
            vai = null;
          for (let a = 0; a <= 26; a++)
            for (let b = 0; b <= 22; b++) {
              const x = -hx + p.w + (a / 26) * 2 * (hx - p.w),
                y = -hy + p.baixo + (b / 22) * (2 * hy - p.baixo - p.cima),
                d = Math.hypot(x - p.x, y - p.y);
              if (d < perto && tapaEm(i, x, y) < 0.8) {
                perto = d;
                vai = [x, y];
              }
            }
          if (vai) [p.x, p.y] = vai;
        });
      return {
        P: P,
        e: e,
        tapa: Math.max(...P.map((p, i) => tapaEm(i, p.x, p.y))),
        x0: Math.min(...P.map(p => p.x - p.w)),
        x1: Math.max(...P.map(p => p.x + p.w)),
        y0: Math.min(...P.map(p => p.y - p.baixo)),
        y1: Math.max(...P.map(p => p.y + p.cima))
      };
    }
    // sem meio, cada um na sua direção, mas os que estão longe chegam-se
    function junto(hx, hy, P) {
      P.forEach((p, i) => {
        const x = base[i][0] - c[0],
          y = base[i][1] - c[1],
          d = Math.hypot(x, y) + 1e-3,
          r = Math.min(d, 90 + d * 0.3);
        p.x = (x / d) * r;
        p.y = (y / d) * r;
      });
    }
    // À volta do meio, na direção em que cada um está no mapa, mas repartidos por toda a volta e com a forma do ecrã. Os que só
    // lá chegam por outro ficam para lá dele
    function emRoda(hx, hy, P) {
      const k = indice.get(meio),
        viz = ligs.filter(x => x[0] === k || x[1] === k).map(x => (x[0] === k ? x[1] : x[0])),
        perto = [...new Set(viz)].map(i => [i, Math.atan2((base[i][1] - c[1]) / hy, (base[i][0] - c[0]) / hx)]).sort((a, b) => a[1] - b[1]),
        V = perto.length,
        roda = perto.reduce((s, x, i) => s + x[1] - (i / V) * TAU, 0) / V,
        A = new Map(perto.map((x, i) => [x[0], mistura(x[1], roda + (i / V) * TAU, 0.72)])),
        filhos = new Map();
      P.forEach((p, i) => {
        if (i === k) return;
        let w = A.get(i),
          r = N > V + 1 ? 0.56 : 0.74;
        if (w === undefined) {
          const pai = ligs.filter(x => x[0] === i || x[1] === i).map(x => (x[0] === i ? x[1] : x[0])).find(j => A.has(j)),
            q = (filhos.get(pai) || 0) + 1;
          w = (pai === undefined ? 0 : A.get(pai)) + (q % 2 ? 1 : -1) * 0.24 * Math.ceil(q / 2);
          r = 0.92;
          filhos.set(pai, q);
        }
        p.x = Math.cos(w) * hx * r;
        p.y = Math.sin(w) * hy * r;
      });
    }
    // Em pouco espaço, por linhas desencontradas, como um favo. Quem está ligado fica perto: troca-se de sítio enquanto isso
    // encurtar os fios
    function emFavo(hx, hy, P) {
      (meio ? emRoda : junto)(hx, hy, P);
      const larg = P.reduce((s, p) => s + 2 * p.w, 0) / N,
        alt = P.reduce((s, p) => s + p.cima + p.baixo, 0) / N;
      let melhor = null;
      for (let col = 1; col < 7; col++) {
        let linhas = 0;
        for (let cabem = 0; cabem < N; linhas++) cabem += linhas % 2 && col > 1 ? col - 1 : col;
        const aperto = Math.max((larg * col) / 2 / hx, (alt * linhas) / 2 / hy);
        if (!melhor || aperto < melhor[0]) melhor = [aperto, col, linhas];
      }
      const [, col, linhas] = melhor,
        casas = [];
      for (let i = 0; i < linhas; i++) {
        const k = i % 2 && col > 1 ? col - 1 : col;
        for (let j = 0; j < k; j++) casas.push([((j - (k - 1) / 2) * 2 * hx) / col, hy - ((i + 0.5) * 2 * hy) / linhas]);
      }
      const quer = P.map(p => [p.x, p.y]),
        fica = [], // a casa de cada nó; as que sobram ficam no fim
        custo = i => {
          const q = casas[fica[i]];
          let s = i < N ? Math.hypot(q[0] - quer[i][0], q[1] - quer[i][1]) * 0.35 : 0;
          if (i < N) ligs.forEach(([a, b]) => {
            if (a === i || b === i) s += Math.hypot(q[0] - casas[fica[a === i ? b : a]][0], q[1] - casas[fica[a === i ? b : a]][1]);
          });
          return s;
        };
      casas.forEach((_, i) => fica.push(i));
      for (let muda = true, volta = 0; muda && volta < 30; volta++) {
        muda = false;
        for (let i = 0; i < N; i++)
          for (let j = i + 1; j < casas.length; j++) {
            const antes = custo(i) + custo(j);
            [fica[i], fica[j]] = [fica[j], fica[i]];
            if (custo(i) + custo(j) < antes - 0.01) muda = true;
            else [fica[i], fica[j]] = [fica[j], fica[i]];
          }
      }
      P.forEach((p, i) => ([p.x, p.y] = casas[fica[i]]));
    }

    l.forEach((n, i) => {
      const lugar = deitado(c[0] + P[i].x, c[1] + P[i].y, c[2] + (base[i][2] - c[2]) * 0.12);
      manda(n, lugar, meio && n !== meio ? 0.12 + 0.02 * i : 0);
    });
    S.nos.forEach(n => {
      if (dentro.has(n)) return;
      const p = aoAlto(n.base),
        dx = p[0] - c[0],
        dy = p[1] - c[1],
        d = Math.hypot(dx, dy) + 1e-3,
        r = Math.max(d, alcance * 0.95 + d * 0.32) + (n.cume ? REDE.ESFERA : 0);
      manda(n, deitado(c[0] + (dx / d) * r, c[1] + (dy / d) * r, Math.min(p[2], c[2]) - (n.cume ? 330 : 230)), 0);
    });
    voa({x: c[0] + X, y: c[1] + Y, z: c[2] * (S.planoAlvo ? 0 : 1), dist: prende(900 / s, 300, 2600), pitch: S.planoAlvo ? 0 : 0.05, yaw: S.planoAlvo ? 0 : 0.1});
  }
  function desfazConstela() {
    olhar = null;
    S.nos.forEach(n => manda(n, n.base, 0));
  }
  // Muita coisa acesa ao mesmo tempo vê-se melhor no seu lugar
  function olha(l, meio) {
    if (!g) return; // só há lista
    if (l.length > 16) {
      desfazConstela();
      olhar = [l, meio];
      return centra();
    }
    constela(l, meio);
  }

  // ---------------------------------------------------------------- luz que corre
  // Um cometa vai de um nó a outro por fora dos fios: só o que mudou os larga
  function cometa(a, b, cor, forca, fim) {
    if (S.calmo || S.cometas.length > 60) return;
    const c = [0, 1, 2].map(k => b.pos[k] - a.pos[k]),
      d = Math.hypot(...c),
      r = sorte(a.id + b.id, 4) - 0.5;
    S.cometas.push({a: a, b: b, meio: [(c[1] * r) / 1.6, (-c[0] * r) / 1.6, 40 + d * 0.22], cor: cor, forca: forca, t0: S.tv, dur: 0.75 + d / 520, fim: fim});
  }
  function onda(n, cor, forca) {
    if (S.calmo) return;
    n.calor = Math.min(1.3, n.calor + 0.4 + forca * 0.6);
    n.cor = cor;
  }
  // Uma alteração publicada parte da Constituição, passa pela lei que a traz, se estiver no mapa, e chega ao que mudou.
  // O que ainda não saiu em Diário da República nunca larga luz
  function larga(ev) {
    if (ev.estado !== 'confirmada') return;
    const cume = S.por.get('constituicao'),
      chega = de => ev.nos.filter(n => n !== de).forEach(n => cometa(de, n, LIMA, 0.8, () => onda(n, LIMA, 0.7)));
    if (!ev.de) return chega(cume);
    cometa(cume, ev.de, LIMA, 0.7, () => {
      onda(ev.de, LIMA, 0.8);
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
      if (n.tipo === 'situacao' && grupo(v) === 'apoio') vizinhos(v, true).forEach(w => w.tipo !== 'valor' && s.add(w));
    });
    return s;
  }
  function daArea(a) {
    const s = new Set();
    S.nos.forEach(x => {
      if (x.area !== a || x.cume) return;
      s.add(x);
      vizinhos(x, true).forEach(v => s.add(v));
    });
    return s;
  }
  // só a passar por cima: acende sem apagar o resto
  const leve = () => !escolhido() && !comRetrato() && (S.sobre || S.sobreLig || S.sobreZona);
  function foca() {
    const n = S.sel || (leve() && S.sobre),
      l = S.selLig || (leve() && S.sobreLig),
      a = S.area || (leve() && S.sobreZona);
    if (n) S.foco = luzDe(n);
    else if (l) S.foco = new Set([l.a, l.b]);
    else if (a) S.foco = daArea(a);
    else if (S.dia) S.foco = new Set(S.dia.ev.flatMap(e => e.nos.concat(e.de || [])));
    else if (S.visita !== null) S.foco = new Set(S.nos.filter(PARAGENS[S.visita].quais));
    else S.foco = null;
    // a luz sai do nó escolhido e chega aos outros pelos fios, por ordem
    const apaga = leve() ? 0.4 : S.visita !== null ? 0.17 : 0.09,
      primeiros = new Set(n ? vizinhos(n) : []);
    S.todas.forEach(x => {
      const alvo = !x.vale ? 0 : acende(x, n, l, apaga);
      if (alvo === x.agora) return;
      x.antes = luzAgora(x);
      x.agora = alvo;
      const direta = n && (x.a === n || x.b === n),
        segunda = n && !direta && alvo > 1;
      x.sentido = direta ? (x.de === n ? 1 : -1) : segunda ? (primeiros.has(x.de) ? 1 : -1) : 1;
      x.t0 = S.tv + (segunda ? 0.5 : 0);
      x.dur = S.calmo ? 0 : alvo > 1 ? prende(x.comp / 480, 0.4, 0.85) : 0.3;
    });
    S.nos.forEach(x => {
      const alvo = !S.foco || S.foco.has(x) ? 1 : leve() ? 0.5 : S.visita !== null ? 0.2 : 0.1;
      if (alvo === x.focAlvo) return;
      x.focAlvo = alvo;
      x.focHora = S.tv + (S.calmo || !n || x === n || alvo < 1 ? 0 : primeiros.has(x) ? 0.3 : 0.85);
    });
    acorda();
  }
  function acende(x, n, l, apaga) {
    if (l) return x === l ? 3.4 : apaga;
    if (!S.foco) return 1;
    if (n && (x.a === n || x.b === n)) return 3;
    if (S.foco.has(x.a) && S.foco.has(x.b)) return n && n.tipo !== 'situacao' ? 0.8 : 1.9;
    return apaga;
  }
  // quanto da onda de luz já passou por esta ligação
  const frente = x => (x.dur ? (S.tv - x.t0) / x.dur : 9),
    luzAgora = x => mistura(x.antes, x.agora, prende(frente(x), 0, 1));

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
  // Cada texto é uma imagem guardada, feita ao tamanho exato do ecrã. «modo»: sombra escura à volta (nomes), 'area' (a mesma,
  // mais larga e suave), 'liso', 'luz' ou 'traco': o marcador do site passado por baixo do nome, na cor «fundo»
  const letra = (tam, peso) => peso + ' ' + tam + 'px "TD Titulos", system-ui, -apple-system, "Segoe UI", sans-serif',
    TRACO = [1, 5, 40, 1.5, 99, 0, 97.5, 15, 100, 28, 55, 30, 1.5, 28.5, 0, 16]; // o mesmo traço de --td-traco, em 100 × 30
  function letreiro(txt, tam, peso, cor, modo, fundo) {
    const k = txt + '|' + tam + '|' + peso + '|' + cor + '|' + (modo || '') + '|' + (fundo || '');
    let c = letras.get(k);
    if (c) return c;
    const e = S.dpr,
      m = modo === 'area' ? 20 : modo === 'luz' ? 14 : modo === 'liso' ? 5 : 11,
      linhas = txt.split('\n'),
      passo = tam * 1.18;
    c = document.createElement('canvas');
    let x = c.getContext('2d');
    x.font = letra(tam, peso);
    const larg = linhas.map(l => x.measureText(l).width),
      maior = Math.max(...larg);
    c.width = Math.ceil((maior + 2 * m) * e);
    c.height = Math.ceil((tam * 1.5 + passo * (linhas.length - 1) + 2 * m - 4) * e);
    c.w = c.width / e;
    c.h = c.height / e;
    c.m = m;
    x = c.getContext('2d');
    x.scale(e, e);
    x.font = letra(tam, peso);
    x.lineJoin = 'round';
    const y = Math.round((c.h / 2 + tam * 0.34 - (passo * (linhas.length - 1)) / 2) * e) / e,
      poe = () => linhas.forEach((l, i) => x.fillText(l, m + (maior - larg[i]) / 2, y + i * passo));
    if (!modo || modo === 'area') {
      x.shadowColor = 'rgba(1,13,11,1)';
      x.fillStyle = 'rgba(1,13,11,.9)';
      (modo ? [18, 12, 6] : [7, 4, 2]).forEach(b => {
        x.shadowBlur = b * e;
        poe();
      });
      x.shadowBlur = 0;
    } else if (modo === 'luz') {
      x.shadowColor = cor;
      x.shadowBlur = 11 * e;
    } else if (modo === 'traco') {
      const w = c.w - 6,
        h = tam * 1.62,
        y0 = c.h / 2 - h / 2;
      x.beginPath();
      for (let i = 0; i < TRACO.length; i += 2) x[i ? 'lineTo' : 'moveTo'](3 + (TRACO[i] / 100) * w, y0 + (TRACO[i + 1] / 30) * h);
      x.closePath();
      x.fillStyle = fundo;
      x.fill();
    }
    x.fillStyle = cor;
    poe();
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
  // A imagem tem sempre a resolução do ecrã, até «denso» píxeis por ponto e «teto» píxeis ao todo. Para aliviar um aparelho
  // lento tiram-se fios, tecido e poeira. «alvo» é o tempo por imagem, em ms, a partir do qual se desce um degrau
  const NIVEIS = [
      {denso: 2, teto: 9e6, fios: 1, ramos: 1, tecido: 1, longe: 1, poeira: 2400, graos: 1, brilho: 5, alvo: 23},
      {denso: 1.75, teto: 5e6, fios: 0.7, ramos: 0.75, tecido: 0.6, longe: 0.6, poeira: 1400, graos: 1, brilho: 5, alvo: 27},
      {denso: 1.5, teto: 4e6, fios: 0.5, ramos: 0.5, tecido: 0.35, longe: 0.35, poeira: 800, graos: 0.7, brilho: 4, alvo: 36},
      {denso: 1.5, teto: 3e6, fios: 0.36, ramos: 0.35, tecido: 0.16, longe: 0, poeira: 300, graos: 0.5, brilho: 3, alvo: 44, calma: true},
      {denso: 1.25, teto: 2.2e6, fios: 0.26, ramos: 0.2, tecido: 0, longe: 0, poeira: 0, graos: 0.3, brilho: 3, alvo: 70, calma: true}
    ],
    // sem placa gráfica: a mexer, dois fios por ligação; quieta, a rede toda (ver «retrato»). Ou, se nem assim, só um fio
    NIVEIS_2D = [
      {fios: 2, poeira: 60, alvo: 75, retrato: true},
      {fios: 1, poeira: 0, alvo: 90, calma: true}
    ],
    niveis = () => (S.gl ? NIVEIS : NIVEIS_2D),
    nivel = () => niveis()[Math.min(S.nivel, niveis().length - 1)],
    comRetrato = () => !cena && !porVir && !!nivel().retrato;

  // Leva um valor até ao alvo, no mesmo tempo com 30 ou com 120 imagens por segundo. Perto do alvo fica nele: é o que
  // deixa o desenho parar com tudo no sítio
  let passou = 16, // desde a imagem anterior, em ms
    mexe = false, // há transições a meio
    vivo = false; // e há coisas a mudar de sítio: aí contam as imagens todas
  function chega(v, alvo, ms) {
    if (S.calmo || !S.quadros) return alvo;
    v += (alvo - v) * (1 - Math.exp(-passou / ms));
    if (Math.abs(alvo - v) < 0.02) return alvo;
    mexe = true;
    return v;
  }
  const nascido = n => suave(prende((S.entra - n.nasce) / 0.6, 0, 1)),
    // a cor e a força do que mudou: quanto mais recente, mais brilha
    pulsa = n => n.mud * 0.6 * (0.82 + 0.18 * Math.sin(S.t * 1.8 + n.fase * 9)),
    luzNo = n => mistura(0.1, 1, n.foc) * nascido(n);
  function projetaTudo() {
    lente();
    S.nos.forEach(n => {
      mundo(n.pos, n);
      projeta(n, n.x, n.y, n.z);
    });
  }

  // ---------------------------------------------------------------- com WebGL2
  let NOS = null,
    LIG = null,
    CEL = null;
  const COM = C ? new Float32Array(C.COMETA * 64) : null;
  function pintaGL() {
    projetaTudo();
    const N = nivel(),
      t = S.todas.length;
    if (!NOS) {
      NOS = new Float32Array((S.nos.length + S.fixos.length) * 4);
      LIG = new Float32Array(t * 12);
      CEL = new Float32Array(S.nos.length * C.CELULA);
    }
    S.nos.forEach((n, i) => {
      NOS[i * 4] = n.pos[0];
      NOS[i * 4 + 1] = n.pos[1];
      NOS[i * 4 + 2] = n.pos[2];
      NOS[i * 4 + 3] = mistura(0.12, S.foco && S.foco.has(n) ? 1.5 : 1, n.foc);
    });
    Object.keys(AREAS).forEach((a, i) => NOS.set([...S.fixos[i], S.tecido[a]], (S.nos.length + i) * 4));
    for (let i = ORDEM.length; i < S.fixos.length; i++) NOS.set([...S.fixos[i], 1], (S.nos.length + i) * 4);
    const forte = 1 / Math.pow(N.fios, 0.6); // com menos fios, cada um brilha mais
    S.todas.forEach((l, i) => {
      LIG[i * 4] = l.antes * forte;
      LIG[i * 4 + 1] = l.agora * forte;
      LIG[i * 4 + 2] = frente(l);
      LIG[i * 4 + 3] = l.sentido;
      ajeita(l);
      LIG[(t + i) * 4] = l.esc;
      LIG[(t + i) * 4 + 1] = l.comp;
      LIG.set(l.giro, (2 * t + i) * 4);
    });
    let k = 0;
    S.nos
      .slice()
      .sort((a, b) => b.w - a.w)
      .forEach(n => {
        const v = nascido(n);
        if (!v) return;
        const mud = pulsa(n),
          calor = Math.max(n.calor, mud),
          cor = n.calor > mud ? n.cor : LIMA,
          r = raioDe(n) * (0.3 + 0.7 * v) * (n === S.sel ? 1.18 : 1),
          i = Object.keys(AREAS).indexOf(n.area) * 3;
        CEL.set(
          [n.x, n.y, n.z, r, n.cume ? 0.6 : CORES[i], n.cume ? 1 : CORES[i + 1], n.cume ? 0.85 : CORES[i + 2], CELULAS[grupo(n)], cor[0] / 255, cor[1] / 255, cor[2] / 255, Math.min(1.1, calor), luzNo(n), n.fase, n === S.sel || n === S.sobre ? 1 : 0, 0],
          C.CELULA * k++
        );
      });
    let nc = 0;
    S.cometas.forEach(c => {
      const u = prende((S.tv - c.t0) / c.dur, 0, 1);
      if (u <= 0 || nc > 63) return;
      const A = c.a.pos,
        B = c.b.pos;
      COM.set([...A, ...B, ...[0, 1, 2].map(j => (A[j] + B[j]) / 2 + c.meio[j]), c.cor[0] / 255, c.cor[1] / 255, c.cor[2] / 255, c.forca, mistura(u, suave(u), 0.6), 0.36], C.COMETA * nc++);
    });
    const cume = S.por.get('constituicao'),
      pl = suave(S.plano);
    cena.quadro({
      rot: [cY, sY, cP, sP],
      len: [F, D, cx, cy],
      cam: [cam.x, cam.y, cam.z],
      t: S.t,
      modo: [cg, sg, pl, S.vida],
      foco: [D, (S.lenteAberta || 0) * (1 - pl), S.entra, 0],
      centro: [cume.sx, cume.sy, Math.max(S.W, S.H) * 0.42, mistura(1, 0.55, S.recolhe)],
      nos: NOS,
      lig: LIG,
      cometas: COM,
      nCometas: nc,
      celulas: CEL,
      nCelulas: k,
      poeira: N.poeira,
      graos: N.graos,
      fios: N.fios,
      ramos: N.ramos,
      tecido: N.tecido,
      longe: N.longe,
      brilho: N.brilho
    });
    g.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    g.globalAlpha = 1;
    g.clearRect(0, 0, S.W, S.H);
    porCima();
  }
  // Quando os nós mudam de sítio, os fios que os unem viram-se com eles e, se ficarem mais curtos, enrolam menos
  function ajeita(l) {
    const r = l.rumo,
      x = l.para.pos[0] - l.de.pos[0],
      y = l.para.pos[1] - l.de.pos[1],
      z = l.para.pos[2] - l.de.pos[2],
      d = Math.hypot(x, y, z) + 1e-6;
    l.esc = prende(d / l.reta, 0.3, 1.25);
    const g = l.giro || (l.giro = [0, 0, 0, 1]); // o eixo da volta, com o seno por comprimento, e o cosseno
    g[0] = (r[1] * z - r[2] * y) / d;
    g[1] = (r[2] * x - r[0] * z) / d;
    g[2] = (r[0] * y - r[1] * x) / d;
    g[3] = (r[0] * x + r[1] * y + r[2] * z) / d;
  }

  // ---------------------------------------------------------------- sem WebGL2: tudo em 2D
  // Três folhas por baixo da dos nomes: o fundo, o brilho e os fios. Com a cena pronta, saem da página
  let folhas = null;
  function poeFolhas(sim) {
    if (!sim === !folhas) return;
    if (sim) {
      folhas = ['fundo', 'halo', 'retrato'].map(() => el('canvas', {cls: 'atlas-folha', 'aria-hidden': 'true'}));
      $('atlas-cena').after(...folhas);
      pintaFundo();
    } else {
      folhas.forEach(c => c.remove());
      folhas = null;
    }
    retratoDe = 0;
  }
  function pintaFundo() {
    if (!folhas) return;
    // difuso: faz-se em ponto pequeno e o navegador estica-o
    const c = folhas[0],
      w = (c.width = Math.max(1, (S.W / 6) | 0)),
      h = (c.height = Math.max(1, (S.H / 6) | 0)),
      x = c.getContext('2d');
    x.fillStyle = '#020f0d';
    x.fillRect(0, 0, w, h);
    x.globalCompositeOperation = 'lighter';
    [
      [0.5, 0.48, 0.46, '8,52,44', 0.62],
      [0.24, 0.3, 0.32, '6,54,50', 0.26],
      [0.78, 0.68, 0.34, '10,44,42', 0.24],
      [0.84, 0.14, 0.26, '26,44,14', 0.16]
    ].forEach(m => {
      const R = m[2] * Math.max(w, h),
        r = x.createRadialGradient(m[0] * w, m[1] * h, 0, m[0] * w, m[1] * h, R);
      r.addColorStop(0, 'rgba(' + m[3] + ',' + m[4] + ')');
      r.addColorStop(0.55, 'rgba(' + m[3] + ',' + m[4] * 0.32 + ')');
      r.addColorStop(1, 'rgba(' + m[3] + ',0)');
      x.fillStyle = r;
      x.fillRect(0, 0, w, h);
    });
  }
  // As curvas de cada ligação em 2D: a do meio e, conforme o detalhe, outras ao lado
  function curvas(l, quantas) {
    const m = 15,
      L = l.curvas || (l.curvas = []);
    for (let k = L.length; k < (quantas || 1); k++) {
      const r = REDE.dado(l.id, 23 + k),
        abre = () => (k ? (r() - 0.5) * (14 + l.comp * 0.09) * (k < 6 ? 1 : 1.5) : 0),
        torce = () => (k < 6 ? 0 : (r() - 0.5) * (8 + l.comp * 0.07)), // as de fora andam mais soltas e cruzam-se
        a = [abre(), abre(), abre()],
        b = [torce(), torce(), torce()],
        P = new Float32Array(m * 3);
      for (let i = 0; i < m; i++) {
        const u = i / (m - 1),
          p = u * (l.m - 1),
          j = Math.min(l.m - 2, Math.floor(p)),
          e = Math.sin(Math.PI * u),
          o = Math.sin(TAU * u);
        for (let c = 0; c < 3; c++) P[i * 3 + c] = mistura(l.eixo[j * 3 + c], l.eixo[j * 3 + 3 + c], p - j) - mistura(l.de.casa[c], l.para.casa[c], u) + a[c] * e + b[c] * o;
      }
      L.push(P);
    }
    return L;
  }
  const PT = [0, 0, 0];
  // depois de ajeita(l): o ponto «i» de «m» da curva «P», no ecrã
  function ponto(l, P, m, i) {
    const u = i / (m - 1),
      g = l.giro,
      x = P[i * 3],
      y = P[i * 3 + 1],
      z = P[i * 3 + 2],
      k = (g[0] * x + g[1] * y + g[2] * z) / Math.max(1 + g[3], 0.15);
    PT[0] = mistura(l.de.pos[0], l.para.pos[0], u) + (x * g[3] + g[1] * z - g[2] * y + g[0] * k) * l.esc;
    PT[1] = mistura(l.de.pos[1], l.para.pos[1], u) + (y * g[3] + g[2] * x - g[0] * z + g[1] * k) * l.esc;
    PT[2] = mistura(l.de.pos[2], l.para.pos[2], u) + (z * g[3] + g[0] * y - g[1] * x + g[2] * k) * l.esc;
    return noEcra(PT);
  }
  let RAMOS = null,
    TECIDO = null,
    PO = null;
  function prepara2D() {
    RAMOS = S.nos.flatMap(n => {
      if (n.cume) return [];
      const r = REDE.dado(n.id, 29);
      return Array.from({length: Math.round(16 + n.peso * 6)}, () => {
        const d = [0, 1, 2].map(() => r() - 0.5),
          m = Math.hypot(...d) + 1e-3,
          L = (16 + n.peso * 9) * (0.5 + 1.3 * r() * r()),
          v = [0, 1, 2].map(() => (r() - 0.5) * L * 0.9);
        return {n: n, luz: 0.12 + 0.24 * r(), meio: d.map((x, i) => (x / m) * L * 0.55 + v[i] * 0.4), fim: d.map((x, i) => (x / m) * L + v[i])};
      });
    });
    TECIDO = REDE.tecido2D(S.nos, Object.keys(AREAS), 420);
    PO = Array.from({length: 420}, (_, i) => [(sorte('a', i) - 0.5) * 1500, (sorte('b', i) - 0.5) * 900, (sorte('c', i) - 0.5) * 1100, 0.4 + 1.1 * sorte('d', i) * sorte('e', i)]);
  }
  const conta = (p, o) => {
    PT[0] = p[0] + (o ? o[0] : 0);
    PT[1] = p[1] + (o ? o[1] : 0);
    PT[2] = p[2] + (o ? o[2] : 0);
    return noEcra(PT);
  };
  // Uma linha sem cantos pelos pontos «P», aos pares, no papel «x»
  function risca(x, P, alfa, cor, larg) {
    const n = P.length;
    x.globalAlpha = Math.min(1, alfa);
    x.strokeStyle = cor;
    x.lineWidth = larg;
    x.beginPath();
    x.moveTo(P[0], P[1]);
    for (let i = 2; i < n - 4; i += 2) x.quadraticCurveTo(P[i], P[i + 1], (P[i] + P[i + 2]) / 2, (P[i + 1] + P[i + 3]) / 2);
    x.quadraticCurveTo(P[n - 4], P[n - 3], P[n - 2], P[n - 1]);
    x.stroke();
  }
  function po2D(x, quanta) {
    x.fillStyle = '#9fe8d4';
    PO.slice(0, quanta).forEach(p => {
      conta(p);
      if (T.w < 90) return;
      x.globalAlpha = 0.1 + 0.4 * (p[3] - 0.4);
      x.fillRect(T.sx, T.sy, p[3] * T.s + 0.5, p[3] * T.s + 0.5);
    });
  }
  // O fio «k» de uma ligação: contínuo se tiver lei, senão às bolinhas
  function fio2D(x, l, k, forca) {
    const v = luzAgora(l) * Math.min(nascido(l.de), nascido(l.para));
    if (v < 0.03) return;
    ajeita(l);
    const c = curvas(l, k + 1)[k],
      P = [];
    for (let i = 0; i < 15; i++) {
      ponto(l, c, 15, i);
      P.push(T.sx, T.sy);
    }
    if (!l.doc) {
      x.setLineDash([0.1, 5.5]);
      x.lineDashOffset = k * 2.3;
    }
    risca(x, P, (l.doc ? (k ? (k < 6 ? 0.2 : 0.075) : 0.34) : k < 3 ? 0.36 : 0.2) * Math.sqrt(v) * Math.min(1, v) * forca, css(l.tom, 1), l.doc ? (k ? 0.8 : 1.2) : k < 3 ? 1.7 : 1.2);
    if (!l.doc) x.setLineDash([]);
  }

  // ---- o retrato
  // Desenhar todos os fios a cada imagem é de mais para um processador. Por isso, assim que a rede fica quieta, faz-se dela um
  // retrato com os fios todos, uns quantos de cada vez; por cima só andam a luz, a esfera e os nós. Se alguma coisa mudar de
  // sítio ou de luz, volta-se aos dois fios por ligação e, quando parar, recomeça-se
  let retratoDe = 0, // o que ele mostra, num número
    eraAssim = 0, // o mesmo número, na imagem anterior
    retratoLuz = 0, // quanto já se vê dele
    lote = 120, // quantos traços por imagem
    falta = null, // o que ainda falta fazer
    aVista = false; // já tem que chegue para se mostrar
  function comoEsta() {
    let h = 7;
    const junta = v => (h = (h * 31 + Math.round(v * 40)) % 2147483647);
    [S.W, S.H, S.dpr, S.entra].concat(Object.values(S.tecido)).forEach(junta);
    S.nos.forEach(n => [n.sx, n.sy, n.foc * 20].forEach(junta));
    S.todas.forEach(l => junta(luzAgora(l) * 20));
    return h;
  }
  const mostra2D = (c, luz) => (c.style.opacity = luz);
  // Cada «yield» é um traço; com «true», a imagem do ecrã acaba ali
  function* faz(x) {
    const aperto = prende(Math.sqrt(S.W * S.H) / 950, 0.5, 1), // num ecrã pequeno, menos fios enchem o mesmo
      forca = Math.sqrt(aperto),
      quantos = Math.round(44 * aperto), // por ligação com lei; as outras levam dez
      cada = function* (de, ate) {
        for (let k = de; k < ate; k++)
          for (const l of S.todas)
            if (l.doc || k < 10) {
              fio2D(x, l, k, forca);
              yield;
            }
      };
    yield* cada(0, 6);
    aVista = true;
    for (const r of RAMOS) {
      const a = r.luz * luzNo(r.n) * forca;
      if (a < 0.03) continue;
      conta(r.n.pos);
      const P = [T.sx, T.sy];
      conta(r.n.pos, r.meio);
      P.push(T.sx, T.sy);
      conta(r.n.pos, r.fim);
      P.push(T.sx, T.sy);
      risca(x, P, a, css(entre(r.n.tom, [16, 150, 132], 0.35), 1), 0.8);
      yield;
    }
    po2D(x, PO.length);
    for (const f of TECIDO) {
      const a = 0.15 * S.tecido[f.area];
      if (a < 0.02) continue;
      const P = [];
      f.p.forEach(p => {
        conta(p);
        P.push(T.sx, T.sy);
      });
      risca(x, P, a, css(entre(AREAS[f.area].cor, [10, 140, 124], 0.6), 1), 0.8);
      yield;
    }
    yield* cada(6, quantos);
    // o brilho à volta de onde há mais luz, como na cena: a mesma imagem em ponto pequeno, por trás dela
    const [fundo, halo, retrato] = folhas,
      a = halo.getContext('2d'),
      b = Object.assign(document.createElement('canvas'), {width: Math.ceil(S.W / 24), height: Math.ceil(S.H / 24)});
    halo.width = Math.ceil(S.W / 5);
    halo.height = Math.ceil(S.H / 5);
    a.drawImage(retrato, 0, 0, halo.width, halo.height);
    b.getContext('2d').drawImage(halo, 0, 0, b.width, b.height);
    a.globalCompositeOperation = 'lighter';
    a.drawImage(b, 0, 0, halo.width, halo.height);
    for (let i = 1; i < 13; i++) {
      mostra2D(halo, (i / 12) * 0.6);
      yield true;
    }
    // no fim, tudo na mesma folha: é menos uma coisa para o navegador juntar a cada imagem
    x.setTransform(1, 0, 0, 1, 0, 0);
    x.globalCompositeOperation = 'destination-over';
    x.globalAlpha = 0.6;
    x.drawImage(halo, 0, 0, retrato.width, retrato.height);
    x.globalAlpha = 1;
    x.drawImage(fundo, 0, 0, retrato.width, retrato.height);
    mostra2D(halo, 0);
  }
  // Devolve quanto se vê do retrato, de 0 a 1
  function revela(sim) {
    const h = sim ? comoEsta() : 0,
      quieta = h === eraAssim,
      [, halo, retrato] = folhas;
    eraAssim = h;
    if (!h || h !== retratoDe) {
      if (retratoLuz) [halo, retrato].forEach(c => mostra2D(c, 0));
      retratoLuz = 0;
      if (falta) falta = retratoDe = 0; // ficou a meio: não serve
      if (!h) return 0;
      mexe = true; // volta-se cá, para o começar assim que parar
      if (!quieta) return 0;
      aVista = false;
      const dr = Math.min(S.dpr, Math.max(1, Math.sqrt(2.6e6 / (S.W * S.H)))),
        x = retrato.getContext('2d');
      retrato.width = Math.round(S.W * dr);
      retrato.height = Math.round(S.H * dr);
      x.setTransform(dr, 0, 0, dr, 0, 0);
      x.lineCap = x.lineJoin = 'round';
      x.globalCompositeOperation = 'lighter';
      retratoDe = h;
      falta = faz(x);
    }
    if (falta) {
      mexe = true;
      lote = prende((lote * 24) / passou, 40, 420); // os que couberem em 24 ms
      for (let i = 0; i < lote; i++) {
        const p = falta.next();
        if (p.done) falta = null;
        if (p.done || p.value) break;
      }
    }
    if (aVista && retratoLuz < 1) mostra2D(retrato, (retratoLuz = chega(retratoLuz, 1, 220)));
    return retratoLuz;
  }
  function pinta2D() {
    g.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    g.globalAlpha = 1;
    g.globalCompositeOperation = 'source-over';
    g.clearRect(0, 0, S.W, S.H);
    if (cena || porVir) return; // a cena vem aí: nada de mostrar uma rede e trocá-la por outra
    const N = nivel();
    if (!RAMOS) prepara2D();
    projetaTudo();
    const u = revela(N.retrato);
    g.lineCap = g.lineJoin = 'round';
    g.globalCompositeOperation = 'lighter';
    if (u < 1) {
      po2D(g, N.poeira);
      S.todas.forEach(l => {
        for (let k = 0; k < N.fios; k++) fio2D(g, l, k, 1 - u);
      });
    }
    S.todas.forEach(l => {
      const v = luzAgora(l) * Math.min(nascido(l.de), nascido(l.para));
      if (!l.doc || !S.ritmo || v <= 0.5) return;
      ajeita(l);
      ponto(l, curvas(l)[0], 15, Math.min(14, Math.round(((S.t * (22 / l.comp) + l.fase) % 1) * 14)));
      g.globalAlpha = Math.min(1, v * 0.7);
      carimba(brilho(l.tom, 6), T.sx, T.sy);
    });
    esfera2D();
    S.cometas.forEach(c => {
      const u = prende((S.tv - c.t0) / c.dur, 0, 1),
        P = k => {
          const w = 1 - k;
          for (let j = 0; j < 3; j++) PT[j] = w * w * c.a.pos[j] + 2 * k * w * ((c.a.pos[j] + c.b.pos[j]) / 2 + c.meio[j]) + k * k * c.b.pos[j];
          return noEcra(PT);
        };
      for (let i = 8; i >= 0; i--) {
        const k = u - i * 0.03;
        if (k < 0) continue;
        P(k);
        g.globalAlpha = Math.pow(1 - i / 9, 1.6);
        carimba(brilho(c.cor, i ? 6 : 13), T.sx, T.sy);
      }
    });
    S.nos.forEach(n => {
      const v = luzNo(n),
        s = prende(n.s, 0.4, 2.4),
        r = raioDe(n) * s;
      if (v < 0.03 || n.w < 80) return;
      const calor = Math.max(n.calor, pulsa(n));
      g.globalAlpha = v * (n.cume ? 0.9 : grupo(n) === 'condicao' ? 0.4 : 0.7);
      carimba(brilho(n.cume ? MENTA : n.tom, r * (n.cume ? 2.2 : 3)), n.sx, n.sy);
      if (calor > 0.05) {
        g.globalAlpha = Math.min(1, v * calor);
        carimba(brilho(n.calor > pulsa(n) ? n.cor : LIMA, Math.min(70, r * 3)), n.sx, n.sy);
      }
      if (n.cume) return;
      g.globalAlpha = v;
      g.globalAlpha = v * 0.75;
      g.strokeStyle = css(n.tom, 1);
      g.fillStyle = css(entre(n.tom, [255, 255, 255], 0.4), 1);
      g.lineWidth = 1.1;
      arcos(n.sx, n.sy, r, 0, 1, TAU);
      sinal2D(grupo(n), n.sx, n.sy, r, n.fase);
    });
    g.globalCompositeOperation = 'source-over';
    porCima();
  }
  // O sinal de cada tipo, igual ao da cena
  function sinal2D(k, x, y, r, fase) {
    if (k === 'situacao') {
      g.lineWidth = 1;
      arcos(x, y, r * 1.34, 0, 1, TAU);
      arcos(x, y, r * 1.62, S.t * 0.17 + fase * 6, 3, 1.3);
    } else if (k === 'condicao') arcos(x, y, r * 0.42, 0, 1, TAU);
    else if (k === 'valor') [-0.24, 0.1].forEach(d => g.fillRect(x - r * 0.42, y + d * r, r * 0.84, r * 0.15));
    else if (k === 'quem' || k === 'lei') {
      const n = k === 'lei' ? 6 : 4,
        q = r * (k === 'lei' ? 0.5 : 0.42);
      g.beginPath();
      for (let i = 0; i <= n; i++) g[i ? 'lineTo' : 'moveTo'](x + Math.cos((i / n) * TAU) * q, y + Math.sin((i / n) * TAU) * q);
      if (k === 'lei') g.stroke();
      else g.fill();
    }
  }
  // a esfera armilar: meridianos, equador e eclíptica
  function esfera2D() {
    const n = S.por.get('constituicao'),
      v = luzNo(n),
      R = REDE.ESFERA * n.s,
      a = S.t * 0.13;
    if (v < 0.03 || n.w < 160) return;
    g.strokeStyle = '#b9f7e0';
    const anel = (f, alfa, larg) => {
      g.lineWidth = larg;
      for (let meia = 0; meia < 2; meia++) {
        g.globalAlpha = alfa * v * (meia ? 1 : 0.35);
        g.beginPath();
        let ligado = false;
        for (let i = 0; i <= 48; i++) {
          let [x, y, z] = f((i / 48) * TAU);
          [x, z] = [x * Math.cos(a) - z * Math.sin(a), x * Math.sin(a) + z * Math.cos(a)];
          [y, z] = [y * 0.94 - z * 0.342, y * 0.342 + z * 0.94];
          [x, y] = [x * 0.927 - y * 0.375, x * 0.375 + y * 0.927];
          const visto = z >= 0 === !!meia;
          if (visto) g[ligado ? 'lineTo' : 'moveTo'](n.sx + x * R, n.sy - y * R);
          ligado = visto;
        }
        g.stroke();
      }
    };
    for (let i = 0; i < 4; i++) {
      const w = (i / 4) * Math.PI;
      anel(u => [Math.cos(u) * Math.cos(w), Math.sin(u), Math.cos(u) * Math.sin(w)], 0.5, 1);
    }
    [-0.4, 0, 0.4].forEach(y => anel(u => [Math.cos(u) * Math.sqrt(1 - y * y), y, Math.sin(u) * Math.sqrt(1 - y * y)], y ? 0.45 : 0.9, y ? 0.9 : 1.6));
    [-0.09, 0.09].forEach(y => anel(u => [Math.cos(u) * 1.04, y * 0.918 - Math.sin(u) * 0.413, y * 0.397 + Math.sin(u) * 0.955], 0.9, 1.4));
  }

  // ---------------------------------------------------------------- por cima: o que mudou, nomes e legenda
  function porCima() {
    g.lineCap = g.lineJoin = 'round';
    S.nos.forEach(n => {
      if (!n.mud && !n.pend) return;
      const a = luzNo(n),
        r = Math.max(6, raioDe(n) * n.s) * (grupo(n) === 'situacao' ? 1.75 : 1) + 5;
      if (a < 0.05 || n.w < 90) return;
      if (n.mud) {
        g.strokeStyle = css(LIMA, 1);
        g.globalAlpha = a * (0.16 + 0.44 * n.mud);
        g.lineWidth = 1;
        arcos(n.sx, n.sy, r, 0, 1, TAU);
        g.globalAlpha = a * (0.3 + 0.7 * n.mud);
        g.lineWidth = 1.2 + 1.3 * n.mud;
        arcos(n.sx, n.sy, r, S.t * 0.35 + n.fase * 6, 1, 0.5 + 1.3 * n.mud);
      }
      if (n.pend) {
        g.globalAlpha = a;
        g.strokeStyle = css(CLARO, 1);
        g.lineWidth = 1.7;
        arcos(n.sx, n.sy, r + (n.mud ? 5 : 1), S.t * 0.2, 9, 0.4);
      }
    });
    nomes();
    legendaDeCinema();
    g.globalAlpha = 1;
  }

  let zonasR = [],
    zonasDe = -1e9;
  const caixas = l => {
      const o = raiz.getBoundingClientRect();
      return l
        .map(s => raiz.querySelector(s))
        .filter(e => getComputedStyle(e).visibility === 'visible')
        .map(e => e.getBoundingClientRect())
        .filter(r => r.width)
        .map(r => [r.left - o.left - 6, r.top - o.top - 4, r.width + 12, r.height + 8]);
    },
    // o que está escrito por cima do palco. No telemóvel, com o painel aberto, nada
    FIXAS = ['.atlas-topo h1', '.atlas-entrada', '.atlas-cmd', '.atlas-procura'],
    cantos = () => (S.aberta && tel() ? [] : caixas(FIXAS));
  // Os sítios do ecrã onde já há texto ou botões
  function zonas(tm) {
    if (tm - zonasDe > 500) {
      zonasDe = tm;
      zonasR = S.aberta && tel() ? [] : caixas([...FIXAS, '#atlas-dica', '.atlas-por', '.atlas-chips', '#atlas-pega']);
    }
    return zonasR;
  }
  // Um apoio que já não aceita pedidos novos. A marca concorda com o nome: «Subsídios sociais… (antigos)»
  const varios = n => /^\S+s\s/.test(n.nome),
    antigo = n => (n.antigo ? (varios(n) ? ' (antigos)' : ' (antigo)') : ''),
    fechado = n => (varios(n) ? 'Já não aceitam' : 'Já não aceita') + ' pedidos novos',
    rotulo = n => (n.curto || n.nome) + antigo(n),
    // num telemóvel, um nome comprido parte-se em duas linhas; o do que está escolhido fica inteiro
    escrito = n => (tel() && n !== S.sel ? quebra(rotulo(n), 17).join('\n') : rotulo(n));
  // O tamanho e o peso da letra de cada tipo, no telemóvel e no computador
  const TAMANHO = {situacao: [14, 15.5, 700], cume: [14, 15.5, 700], apoio: [13, 14.5, 650], quem: [12, 13, 550], valor: [12, 13, 600], condicao: [12, 13, 500], lei: [12, 13, 550]},
    corDoNome = n => css(entre(n.cume ? MENTA : n.tom, [255, 255, 255], grupo(n) === 'situacao' ? 0.55 : 0.82), 1);
  function nomeDe(n, seguido) {
    const k = TAMANHO[grupo(n)],
      tam = k[tel() ? 0 : 1] + (n === S.sel ? 1.5 : 0);
    return n === S.sel ? letreiro(rotulo(n), tam, 750, '#05231f', 'traco', css(n.cume ? MENTA : entre(n.tom, [255, 255, 255], 0.12), 1)) : letreiro(seguido ? rotulo(n) : escrito(n), tam, k[2], corDoNome(n));
  }
  const regua = document.createElement('canvas').getContext && document.createElement('canvas').getContext('2d');
  // largura e altura do nome de um nó, em pontos do ecrã
  function nomeMede(n) {
    const so = n === S.sel, // com o traço por baixo, ocupa mais
      tam = TAMANHO[grupo(n)][tel() ? 0 : 1] + (so ? 1.5 : 0),
      l = escrito(n).split('\n');
    regua.font = letra(tam, so ? 750 : 700);
    return [Math.max(...l.map(x => regua.measureText(x).width)) + (so ? 14 : 0), tam * (0.3 + 1.18 * l.length) + (so ? 6 : 0)];
  }
  // Os nomes das áreas, como os das regiões num mapa: só com a rede vista de longe, e no sítio mais livre junto de cada uma.
  // De vez em quando procura-se melhor; se houver, o nome apaga-se aqui e acende-se lá. Enquanto a câmara voa não se escrevem.
  // Tocar num deles acende a área
  const NOMES = [];
  let SITIO = {};
  function nomesDasAreas(p, R) {
    NOMES.length = 0;
    const voa = cam.voo && cam.voo.dur > 1 && S.entra >= CHEGOU;
    S.areas = chega(S.areas || 0, escolhido() || S.entra < 4.6 || voa ? 0 : 1 - prende((casaDaCamara.dist / cam.dist - 1.25) / 0.5, 0, 1), voa ? 120 : 260);
    if (S.areas < 0.03) {
      SITIO = {}; // quando voltarem, escolhem lugar outra vez
      return;
    }
    const t = tel(),
      // o que não se quer tapar: os nós e, por baixo de cada situação de vida, o lugar do nome dela
      discos = S.nos
        .filter(n => n.w > 90)
        .flatMap(n => {
          const r = (n.cume ? REDE.ESFERA : raioDe(n) * 1.7) * n.s;
          return [[n.sx, n.sy, r + 5]].concat(grupo(n) === 'situacao' ? [-45, 0, 45].map(d => [n.sx + d, n.sy + r + 14, 16]) : []);
        }),
      postos = [];
    // e os feixes de fios, por cima dos quais um nome se lê mal
    let fios = null;
    const claros = () =>
      fios ||
      (fios = S.lig.flatMap(l => {
        const P = curvas(l)[0];
        ajeita(l);
        return [3, 5, 7, 9, 11].map(i => {
          ponto(l, P, 15, i);
          return [T.sx, T.sy, l.doc ? 110 : 45];
        });
      }));
    ORDEM.forEach(a => {
      const l = S.nos.filter(n => n.area === a && !n.cume),
        outros = S.nos.filter(n => n.area !== a && !n.cume),
        x = l.reduce((s, n) => s + n.sx, 0) / l.length,
        y = l.reduce((s, n) => s + n.sy, 0) / l.length,
        r = Math.sqrt(l.reduce((s, n) => s + (n.sx - x) * (n.sx - x) + (n.sy - y) * (n.sy - y), 0) / l.length),
        c = letreiro(t ? quebra(AREAS[a].curto, 13).join('\n') : AREAS[a].curto, t ? 19 : 27, 500, css(entre(AREAS[a].cor, [255, 255, 255], 0.12), 1), 'area'),
        w = c.w - 2 * c.m,
        h = c.h - 2 * c.m,
        s = SITIO[a] || (SITIO[a] = {dx: 0, dy: 0, novo: null, rot: 0, hora: -9}),
        custo = (dx, dy) => {
          const x0 = x + dx * r - w / 2,
            y0 = y + dy * r - h / 2,
            toca = z => Math.max(0, Math.min(x0 + w, z[0] + z[2]) - Math.max(x0, z[0])) * Math.max(0, Math.min(y0 + h, z[1] + z[3]) - Math.max(y0, z[1]));
          let k = Math.hypot(dx, dy) * 260;
          discos.forEach(d => {
            const fx = Math.max(x0 - d[0], 0, d[0] - x0 - w),
              fy = Math.max(y0 - d[1], 0, d[1] - y0 - h),
              f = d[2] - Math.hypot(fx, fy);
            if (f > 0) k += f > d[2] - 7 ? 2400 : 700 + f * 40; // roçar a auréola de um nó, vá; tapá-lo, nunca
          });
          // perto dos seus: um nome mais chegado aos nós de outra área parecia ser o dela
          const longe = m => Math.hypot(Math.max(x0 - m.sx, 0, m.sx - x0 - w), Math.max(y0 - m.sy, 0, m.sy - y0 - h)),
            alheio = Math.min(...l.map(longe)) - Math.min(...outros.map(longe));
          if (alheio > 0) k += 900 + alheio * 14;
          postos.forEach(z => (k += toca(z) * 6));
          R.forEach(z => (k += toca(z) * 4));
          if (x0 < 6 || x0 + w > p.w - 6 || y0 < 8 || y0 + h > p.topo + p.h || k > 2300) return 1e6 + k; // sem um sítio limpo, mais vale não o escrever
          claros().forEach(d => d[0] > x0 - 5 && d[0] < x0 + w + 5 && d[1] > y0 - 5 && d[1] < y0 + h + 5 && (k += d[2]));
          return k;
        };
      const tapado = () => R.some(z => Math.min(x + s.dx * r + w / 2, z[0] + z[2]) - Math.max(x + s.dx * r - w / 2, z[0]) > 4 && Math.min(y + s.dy * r + h / 2, z[1] + z[3]) - Math.max(y + s.dy * r - h / 2, z[1]) > 4);
      if (!s.novo && (S.tv - s.hora > 1.6 || (S.tv - s.hora > 0.4 && s.cabe && tapado()))) {
        const primeira = s.hora < 0;
        s.hora = S.tv;
        const agora = tapado() ? 1e9 : custo(s.dx, s.dy);
        let melhor = primeira ? 1e9 : agora - 420,
          novo = null;
        for (let k = 0; k < 24; k++)
          [0.35, 0.65, 0.95, 1.25, 1.6, 2, 2.5, 3].forEach(f => {
            const w = (k / 24) * TAU,
              v = custo(Math.cos(w) * f, Math.sin(w) * f);
            if (v < melhor) {
              melhor = v;
              novo = [Math.cos(w) * f, Math.sin(w) * f];
            }
          });
        if (novo && primeira) [s.dx, s.dy] = novo;
        else s.novo = novo;
        s.cabe = (novo ? melhor : agora) < 1e6;
      }
      s.rot = chega(s.rot, s.novo || !s.cabe ? 0 : 1, s.novo ? 160 : 420);
      if (s.novo && !s.rot) {
        [s.dx, s.dy] = s.novo;
        s.novo = null;
      }
      if (!s.cabe && !s.rot) return;
      const z = [x + s.dx * r - w / 2, y + s.dy * r - h / 2, w, h];
      postos.push(z);
      NOMES.push([a, z]);
      s.luz = chega(s.luz || 0, S.sobreZona === a ? 1 : S.foco ? 0.22 : 0.62, 200);
      g.globalAlpha = S.areas * s.rot * s.luz;
      escreve(c, z[0] - c.m, z[1] - c.m);
    });
    R.push(...postos);
  }
  // Nomes por ordem de importância; um nome que tape outro não aparece até haver espaço
  function nomes() {
    const L = [],
      discos = [],
      p = palco(),
      t = tel(),
      f = S.foco,
      so = escolhido(),
      direita = S.W - (S.aberta && !t ? LADO : 0),
      chao = p.topo + p.h + (t ? 6 : 34),
      amplia = mistura(1, 1.5, S.plano) * (t ? 1.35 : 1);
    S.nos.forEach(n => {
      n.quero = false;
      if (nascido(n) < 0.5 || n.w < 90 || n.sx < 0 || n.sx > direita || n.sy < 0 || n.sy > S.H) return;
      const em = f && f.has(n) && n.foc > 0.35,
        k = grupo(n),
        s = n.s * amplia;
      let pr = 0;
      if (n === S.sel || n === S.sobre) pr = 1000;
      else if (em) pr = 420 + n.peso * 14;
      else if (so) return;
      else if (k === 'situacao') pr = 330;
      else if (k === 'cume') pr = 340;
      else if (k === 'apoio') pr = n.peso > 4 || s > 1.5 - n.peso * 0.12 ? 200 + n.peso * 14 + n.mud * 30 : 0;
      else if (s > 1.42) pr = 90 + n.peso * 8;
      if (pr) L.push([pr + (D - n.w) * 0.06, n]);
    });
    L.sort((a, b) => b[0] - a[0]);
    const R = zonas(performance.now()).slice();
    if (S.caixa) R.push(...S.caixa);
    S.nos.forEach(n => {
      if (n.foc < 0.4 || n.w < 90) return;
      discos.push([n.sx, n.sy, Math.max(5, n.cume ? REDE.ESFERA * n.s * 0.75 : raioDe(n) * n.s)]);
    });
    const limpo = (x, y, w, h) => R.every(r => !(x < r[0] + r[2] && x + w > r[0] && y < r[1] + r[3] && y + h > r[1])),
      livre = (x, y, w, h) => limpo(x, y, w, h) && discos.every(d => Math.hypot(Math.max(x - d[0], 0, d[0] - x - w), Math.max(y - d[1], 0, d[1] - y - h)) >= d[2]);
    // primeiro as situações de vida e a Constituição, depois as áreas, que se arrumam à volta delas, e por fim o resto
    const vez = o => (so ? -1 : ['situacao', 'cume'].indexOf(grupo(o[1])));
    [0, 1].forEach(k => L.filter(o => vez(o) === k).forEach(poe));
    nomesDasAreas(p, R);
    L.filter(o => vez(o) < 0).forEach(poe);
    function poe(o) {
      const n = o[1],
        grande = n === S.sel || n === S.sobre;
      if (S.chamada && S.chamada.n === n) return; // a legenda já o diz
      if (so && !grande && Math.abs(n.vel[0]) + Math.abs(n.vel[1]) > 45) return; // o nome só aparece quando o nó chega
      if (cabe(n, nomeDe(n), livre)) return;
      // é pelas situações de vida que se começa: o nome delas aparece mesmo que passe por cima de um nó pequeno, ou numa só linha
      if (grupo(n) === 'situacao' && (cabe(n, nomeDe(n), limpo) || (tel() && cabe(n, nomeDe(n, true), limpo)))) return;
      if (!grande) return;
      const c = nomeDe(n); // o que está escolhido tem sempre o nome inteiro
      fica(n, c, [prende(n.sx - c.w / 2, 2, Math.max(2, direita - c.w - 2)), prende(n.sy + aoLado(n) - tapavel(n, c), 2, chao - c.h)]);
    }
    // a sombra à volta da letra pode tapar; a letra e o traço não
    function tapavel(n, c) {
      return n === S.sel ? 4 : c.m - 3;
    }
    function aoLado(n) {
      return (n.cume ? REDE.ESFERA * 1.08 : raioDe(n) * (grupo(n) === 'situacao' ? 1.7 : 1.05)) * n.s + 3 + (n.mud || n.pend ? 6 : 0);
    }
    function fica(n, c, z) {
      const m = tapavel(n, c);
      R.push([z[0] + m, z[1] + m, c.w - 2 * m, c.h - 2 * m]);
      n.quero = true;
      n.ox = z[0] - n.sx;
      n.oy = z[1] - n.sy;
      n.lc = c;
    }
    // Procura à volta do nó um lugar para o letreiro «c» que sirva a «ha»
    function cabe(n, c, ha) {
      const m = tapavel(n, c),
        dy = aoLado(n),
        x0 = n.sx - c.w / 2,
        noMeio = prende(x0, 4 - m, Math.max(4 - m, direita - c.w + m - 4)), // junto à margem, o nome não sai do ecrã
        baixo = n.sy + dy - m,
        cima = n.sy - dy - c.h + m,
        lados = [
          [x0, baixo],
          [x0, cima],
          [n.sx + dy - m + 2, n.sy - c.h / 2],
          [n.sx - dy + m - 2 - c.w, n.sy - c.h / 2],
          [n.sx - m - 16, baixo],
          [n.sx + m + 16 - c.w, baixo],
          [n.sx - m - 16, cima],
          [n.sx + m + 16 - c.w, cima],
          [noMeio, baixo],
          [noMeio, cima]
        ],
        serve = i => {
          const z = lados[i];
          return z[0] > -m && z[0] + c.w < direita + m && z[1] + m > 2 && z[1] + c.h - m < chao && ha(z[0] + m, z[1] + m, c.w - 2 * m, c.h - 2 * m);
        },
        // arrumados à volta do que se escolheu, há lugar por baixo de cada um; no resto do tempo, o nome fica do lado em que está
        j = [so ? 0 : n.lado || 0, n.lado || 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9].find(serve);
      if (j === undefined) return false;
      if (j !== (n.lado || 0)) n.rot = 0;
      n.lado = j;
      fica(n, c, lados[j]);
      return true;
    }
    S.nos.forEach(n => {
      n.rot = chega(n.rot, n.quero ? 1 : 0, 110);
      if (!n.rot || !n.lc) return;
      g.globalAlpha = n.rot * (n === S.sel || n === S.sobre ? 1 : mistura(0.35, 1, n.foc) * mistura(1, 0.5, prende((n.w - D) / 420, 0, 1)));
      escreve(n.lc, n.sx + n.ox, n.sy + n.oy);
    });
    // por baixo do rato: o que é o nó, ou o que diz a ligação
    if (so || !S.rato) return;
    const n = S.sobre;
    if (n && n.lc) {
      const c = letreiro(TIPOS[n.tipo], 12, 500, '#bfe3d9');
      g.globalAlpha = n.rot;
      escreve(c, n.sx + n.ox + n.lc.w / 2 - c.w / 2, n.sy + n.oy + n.lc.h - 22);
    } else if (S.sobreLig) {
      const c = letreiro(S.sobreLig.doc || S.sobreLig.tipo === 'ADMINISTERED_BY' ? RELACOES[S.sobreLig.tipo][0] : 'Temas próximos', 13.5, 650, '#ffffff');
      g.globalAlpha = 1;
      escreve(c, prende(S.rato.x - c.w / 2, 4, S.W - c.w - 4), S.rato.y - c.h - 6);
    }
  }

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
    n.append(...f.filter(x => x != null && x !== false).map(x => (typeof x === 'string' ? x.replace(/ €/g, '\u00a0€') : x))); // o valor não se separa do €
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
  function blocoMudanca(e, lista, titulo) {
    return el(
      'div',
      {cls: 'atlas-mudanca' + (e.estado === 'confirmada' ? '' : ' por-publicar')},
      el(titulo || 'h3', {}, e.titulo),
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
      apoio = grupo(n) === 'apoio',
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
    n.cume ? 'No centro do mapa' : TIPOS[n.tipo] + ' · ' + AREAS[n.area].nome + (n.antigo ? ' · ' + fechado(n) : '') + (n.estado === 'historico' ? ' · Já não está em vigor' : '');
  function fichaNo(n) {
    poeFicha(
      el('h2', {tabindex: '-1'}, n.nome),
      el('p', {cls: 'atlas-mudo'}, subtitulo(n)),
      ...corpoDoNo(n, t => el('h3', {cls: 'atlas-rotulo'}, t), listaDe, evs => el('ol', {cls: 'atlas-lista'}, ...evs.map(linhaDaFicha)))
    );
  }
  // Uma ligação: o que quer dizer e em que se baseia. Entre os dois nós fica a relação, para se ler de cima para baixo
  function fichaLigacao(l) {
    const quem = l.tipo === 'ADMINISTERED_BY',
      lei = l.fonte && Object.values(S.leis).find(x => x.nome === l.fonte),
      linha = n => el('li', {'data-lig': l.id}, botaoNo(n, TIPOS[n.tipo]));
    poeFicha(
      el('h2', {tabindex: '-1'}, l.doc ? 'Ligação com base na lei' : quem ? 'Quem trata do apoio' : 'Ligação por tema'),
      el('ul', {cls: 'atlas-nos atlas-elo', 'aria-label': 'O que esta ligação junta'}, linha(l.a), el('li', {cls: 'atlas-relacao'}, l.doc || quem ? RELACOES[l.tipo][0] : 'Tema próximo'), linha(l.b)),
      (l.doc || quem) && el('p', {}, SENTIDO[l.tipo]),
      l.nota && el('p', {}, l.nota),
      l.doc
        ? el('p', {}, el('b', {}, 'Lei: '), lei ? el('a', {href: lei.url, target: '_blank', rel: 'noopener'}, l.fonte) : l.fonte, l.artigo ? ', ' + artigos(l.artigo) : '', '.')
        : !quem && aviso('Esta ligação só junta temas, para te orientares. Não quer dizer que tens direito, nem que podes acumular apoios.'),
      l.desde > S.quando && aviso('Só a partir de ' + curta(l.desde) + '.'),
      l.ate && aviso(soAte(l.ate) + '.'),
      l.pagina && el('p', {}, el('a', {cls: 'atlas-guia', href: '/' + l.pagina}, 'Ler o guia'))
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
  // As alterações de um dia tomam o lugar da lista, por baixo da linha do tempo, que continua à mão
  function fichaDia(d) {
    $('atlas-dia').replaceChildren(
      el('h3', {tabindex: '-1'}, maiuscula(longa(d.data))),
      ...d.ev.map(e => blocoMudanca(e, listaDe, 'h4')),
      el('p', {}, el('button', {type: 'button', cls: 'atlas-passo', on: todas}, 'Ver todas as alterações'))
    );
    mostra('mudancas', true);
  }
  function mostra(qual, comDia) {
    ['mudancas', 'ficha', 'legenda'].forEach(k => {
      $('atlas-' + k).hidden = k !== qual;
    });
    $('atlas-dia').hidden = !comDia;
    $('atlas-lista').hidden = !!comDia;
    $('atlas-ler').setAttribute('aria-expanded', String(qual === 'legenda' && S.aberta));
    $('atlas-corpo').scrollTop = 0;
  }
  const mostraAtual = () => mostra(escolhido() && !S.dia ? 'ficha' : 'mudancas', !!S.dia);
  function gaveta(sim) {
    S.aberta = sim;
    if (!sim) mostraAtual();
    raiz.classList.toggle('atlas-aberta', sim);
    $('atlas-pega').setAttribute('aria-expanded', String(sim));
    $('atlas-ler').setAttribute('aria-expanded', String(sim && !$('atlas-legenda').hidden));
    acertaTapado();
    acertaPega();
    const mede = ms => {
      zonasDe = -1e9; // o que está escrito por cima do mapa mudou de sítio
      acorda(ms);
    };
    mede();
    setTimeout(mede, 480, 50); // e no fim de o painel deslizar
    if (g && S.pronto && !escolhido() && !cam.livre) centra(); // a rede toda, no espaço que sobra
    if (sim) {
      $('atlas-corpo').scrollTop = 0;
      medeFita(); // a linha do tempo só tem largura com o painel aberto
    }
  }
  // No telemóvel, o painel aberto tapa a barra de baixo: enquanto a tapa, o teclado e a leitura em voz alta saltam-na
  const acertaTapado = () => {
    raiz.querySelector('.atlas-escolha').inert = !!g && S.aberta && tel();
  };
  // O botão do painel diz o que faz: fechado, a última alteração; aberto, voltar ao mapa
  function acertaPega() {
    const ult = S.dias[S.dias.length - 1];
    $('atlas-pega-texto').replaceChildren(
      ...(S.aberta ? [el('b', {}, 'Voltar ao mapa')] : S.rever ? [el('b', {}, 'Parar de rever')] : [el('b', {}, 'O que mudou'), ult ? ' ' + diaMes(ult.data) + ' · ' + ult.ev[0].titulo : ' Nada neste período'])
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
    const l = S.selLig,
      que = S.sel
        ? S.sel.nome
        : l
          ? 'ligação entre ' + l.a.nome + ' e ' + l.b.nome
          : S.area
            ? AREAS[S.area].nome
            : S.dia
              ? longa(S.dia.data)
              : S.visita !== null
                ? 'visita guiada, passo ' + (S.visita + 1) + ' de ' + PARAGENS.length
                : '';
    $('atlas-estado').textContent = que ? (S.rever ? 'A rever: ' : 'A mostrar: ') + que + '.' : frase();
  }

  // ---------------------------------------------------------------- escolhas
  // Ao abrir uma ficha a partir de um botão, o foco vai para o título dela; ao fechar, volta a esse botão
  let volta = null;
  const veioDe = de => {
      if (de && !$('atlas-ficha').contains(de) && !$('atlas-dia').contains(de)) volta = de;
    },
    focaTitulo = de => de && (S.dia ? $('atlas-dia').querySelector('h3') : $('atlas-ficha').querySelector('h2')).focus({preventScroll: true});
  // Uma escolha substitui a anterior
  function escolhe(o) {
    S.sel = S.selLig = S.area = S.dia = S.visita = S.chamada = S.sobre = S.sobreLig = S.sobreZona = null;
    Object.assign(S, o);
    raiz.classList.add('atlas-usado');
    if (S.entra < CHEGOU) S.entra = Math.max(S.entra, 5);
  }
  function abre(n, de) {
    paraRever();
    veioDe(de);
    escolhe({sel: n});
    foca();
    fichaNo(n);
    acertaChips();
    acertaFita();
    diz();
    gaveta(true);
    olha([...luzDe(n)], n);
    onda(n, n.tom, 0.5);
    vizinhos(n).forEach(v => depois(0.5, () => onda(v, v.tom, 0.2)));
    history.replaceState(null, '', '#' + n.id);
    focaTitulo(de);
  }
  function abreLigacao(l, de) {
    paraRever();
    veioDe(de);
    escolhe({selLig: l});
    foca();
    fichaLigacao(l);
    acertaChips();
    acertaFita();
    diz();
    gaveta(true);
    olha([l.a, l.b]);
    history.replaceState(null, '', location.pathname + location.search);
    focaTitulo(de);
  }
  function abreArea(a, de) {
    paraRever();
    veioDe(de);
    escolhe({area: a});
    foca();
    fichaArea(a);
    acertaChips();
    acertaFita();
    diz();
    gaveta(true);
    olha(S.nos.filter(n => n.area === a && !n.cume));
    focaTitulo(de);
  }
  function vaiAoDia(d, o) {
    if (!d) return;
    if (!o.rever) paraRever();
    veioDe(o.volta);
    escolhe({dia: d});
    foca();
    acertaChips();
    acertaFita();
    diz();
    if (!o.rever) {
      fichaDia(d);
      gaveta(true);
    }
    olha([...new Set(d.ev.flatMap(e => e.nos.concat(e.de || [])))], d.ev[0].de || undefined);
    d.ev.forEach(larga);
    if (o.rever) {
      const ev = d.ev[0];
      chamaMudanca(ev, ev.nos[0], d.ev.length - 1);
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
    escolhe({});
    foca();
    acertaChips();
    acertaFita();
    diz();
    gaveta(false);
    if (tinha) {
      desfazConstela();
      centra();
    }
    history.replaceState(null, '', location.pathname + location.search);
    if (comFoco) (volta && volta.isConnected && volta.offsetParent ? volta : $('atlas-pega')).focus({preventScroll: true});
    volta = null;
  }
  // De um dia para a lista de todas as alterações do período
  function todas() {
    paraRever();
    escolhe({});
    foca();
    acertaFita();
    diz();
    desfazConstela();
    centra();
    mostra('mudancas');
    acertaPega();
    (volta && volta.isConnected && volta.offsetParent ? volta : $('atlas-mudancas-titulo')).focus({preventScroll: true});
  }
  // Mostra as alterações do período, uma de cada vez. No telemóvel fecha o painel, para se ver o mapa
  function rever() {
    if (S.rever) return limpa();
    if (!S.dias.length) return;
    const aberta = S.aberta && !tel();
    limpa();
    if (aberta) gaveta(true);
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
    acertaPega();
  }

  // ---------------------------------------------------------------- visita guiada
  // Seis paragens, ao ritmo de quem vê: nada avança sozinho. O texto está no painel e o mapa só o acompanha
  const PARAGENS = [
    {
      nome: 'A tua situação',
      quais: n => n.tipo === 'situacao',
      texto: () => 'Nas pontas da rede estão as situações de vida: ' + S.nos.filter(n => n.tipo === 'situacao').map(n => '«' + rotulo(n) + '»').join(', ') + '. É por aí que se começa: no fim da visita, escolhe a tua.'
    },
    {
      nome: 'Os apoios',
      quais: n => grupo(n) === 'apoio',
      texto: () => 'As células cheias de luz são os apoios ligados a cada situação. Estares numa situação não chega para teres direito: cada apoio tem as suas condições.'
    },
    {
      nome: 'As condições',
      quais: n => grupo(n) === 'condicao',
      texto: () => 'As células mais pequenas, com um anel dentro, são as condições principais, como os dias de descontos, a idade ou um atestado. A lei pode pedir mais. Por isso, lê o guia de cada apoio antes de o pedires.'
    },
    {
      nome: 'Quem trata, o IAS e as leis',
      quais: n => ['quem', 'valor', 'lei'].includes(grupo(n)),
      texto: () => 'Mais perto do centro estão os serviços que tratam dos apoios, o Indexante dos Apoios Sociais (IAS), que entra nas contas de muitos deles, e as leis.'
    },
    {nome: 'A Constituição', quais: n => n.cume || S.lig.some(l => (l.a.cume && l.b === n) || (l.b.cume && l.a === n)), texto: () => 'A esfera no centro é a Constituição. ' + S.por.get('constituicao').desc},
    {
      nome: 'O que mudou',
      quais: n => n.mud || n.pend,
      texto: () => 'O anel verde-lima marca o que mudou no período escolhido. O anel branco a tracejado é uma lei aprovada que ainda não está em vigor. As datas estão em «O que mudou».'
    }
  ];
  function paragem(i, de) {
    const P = PARAGENS[i],
      ultima = i === PARAGENS.length - 1,
      vai = (k, t, cls) => el('button', {type: 'button', cls: cls, on: ev => (k === null ? limpa(true) : paragem(k, ev.currentTarget))}, t);
    paraRever();
    veioDe(de);
    escolhe({visita: i});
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
    gaveta(true);
    const l = [...S.foco];
    // a Constituição junta as leis à sua volta; o resto vê-se melhor no seu lugar
    if (i === 4) olha(l, S.por.get('constituicao'));
    else {
      desfazConstela();
      centra();
    }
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
      roda = (r, traco, cheio, mais) => ['circle', Object.assign({cx: 12, cy: 12, r: r, fill: cheio || 'none', stroke: traco || 'none', 'stroke-width': 1.6}, mais)],
      fio = mais => ['path', Object.assign({d: 'M2 15C8 5 15 19 22 9', stroke: '#9fe8d4', 'stroke-width': 1.7, fill: 'none', 'stroke-linecap': 'round'}, mais)],
      it = (d, forte, t) => el('li', {}, svg(d), el('span', {}, el('b', {}, forte), t)),
      lista = (...x) => el('ul', {cls: 'atlas-leg'}, ...x),
      M = '#46e6d4',
      B = '#d9fff2';
    $('atlas-legenda').replaceChildren(
      el('button', {type: 'button', cls: 'atlas-fechar', 'aria-label': 'Fechar', on: () => fechaLegenda()}, '×'),
      el('h2', {tabindex: '-1'}, 'Como ler o mapa'),
      el('p', {}, 'No centro está a Constituição. À volta estão as leis, quem trata dos apoios e o Indexante dos Apoios Sociais (IAS). Depois vêm os apoios e as suas condições. Nas pontas está a tua situação. A luz corre das leis para ti.'),
      lista(
        it([roda(4.4, M, 'rgba(70,230,212,.35)'), roda(7), roda(10, M, '', {'stroke-dasharray': '13 8'}), roda(7, M, '', {'stroke-width': 1})], 'A tua situação. ', 'Começa por aqui.'),
        it([roda(8, M, 'rgba(70,230,212,.3)'), roda(3.6, '', B)], 'Um apoio. ', 'Os maiores são os principais.'),
        it([roda(7.5, M), roda(3, B)], 'Uma condição ', 'para teres o apoio.'),
        it([roda(8, M), ['path', {d: 'M12 8 16 12 12 16 8 12z', fill: B}]], 'Quem trata ', 'do apoio.'),
        it([roda(8, M), ['path', {d: 'M8.4 10.2h7.2M8.4 13.8h7.2', stroke: B, 'stroke-width': 1.8}]], 'Um valor de referência. ', 'O IAS entra nas contas de muitos apoios.'),
        it([roda(9, M), ['path', {d: 'M12 7.4l4 2.3v4.6l-4 2.3-4-2.3V9.7z', fill: 'none', stroke: B, 'stroke-width': 1.5}]], 'Uma lei. ', '«DL» quer dizer decreto-lei.')
      ),
      el('h3', {}, 'Os fios'),
      lista(
        it([fio(), fio({transform: 'translate(0 3)', opacity: 0.5}), fio({transform: 'translate(0 -3)', opacity: 0.5})], 'Fios contínuos: ', 'ligação com uma lei citada no nosso guia.'),
        it([fio({'stroke-dasharray': '.1 3.6', 'stroke-width': 2.4})], 'Grãos soltos: ', 'juntam temas. Não quer dizer que tens direito, nem que podes acumular apoios.'),
        it([fio({'stroke-width': 0.8, opacity: 0.7}), fio({'stroke-width': 0.8, opacity: 0.45, transform: 'rotate(38 12 12)'})], 'Fios finos sem nó nas pontas: ', 'são só cenário.')
      ),
      el('p', {}, 'Toca num fio para veres o que essa ligação quer dizer e a lei em que se baseia.'),
      el('h3', {}, 'O que mudou'),
      lista(
        it([roda(8, '#cdef6a'), roda(3, '', '#cdef6a')], 'Anel verde-lima: ', 'mudou no período escolhido. Quanto mais recente, mais brilha.'),
        it([roda(8, '#e2faf1', '', {'stroke-dasharray': '3 3'}), roda(3, '', '#e2faf1')], 'Anel branco a tracejado: ', 'lei aprovada, por publicar. Ainda não está em vigor.'),
        it([roda(3.4, '', css(MENTA, 1))], 'Ponto na linha do tempo: ', 'dia em que uma lei já publicada começa a aplicar-se. Nesse dia, o mapa volta a mostrá-la.')
      ),
      el('h3', {}, 'As cores'),
      lista(...ORDEM.map(a => it([roda(6, '', css(AREAS[a].cor, 1))], AREAS[a].nome, ''))),
      el('h3', {}, 'Para te moveres'),
      el('p', {}, 'Arrasta para rodar. Os botões mais e menos aproximam e afastam; no computador, também Ctrl com a roda do rato. «Parar» pára o movimento. «Mapa plano» mostra tudo de frente, sem relevo.'),
      el('p', {cls: 'atlas-mudo'}, 'Esta é uma versão piloto: faltam apoios, condições e leis.'),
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
  // «Como ler» devolve o painel como estava antes de se abrir
  let abertaAntes = false;
  function fechaLegenda() {
    if (abertaAntes) mostraAtual();
    else gaveta(false);
    $('atlas-ler').focus({preventScroll: true});
  }

  // ---------------------------------------------------------------- comandos
  function vista(plano) {
    S.planoAlvo = plano;
    raiz.classList.toggle('atlas-raso', !!plano);
    $('atlas-plano').setAttribute('aria-pressed', String(!!plano));
    if (escolhido() && olhar) olha(...olhar);
    else centra();
    acorda(2200);
  }
  // O mapa abre vivo. Parado, fica tudo onde está
  function anima(sim) {
    S.parado = !sim;
    const b = $('atlas-pausa');
    b.querySelector('span').textContent = sim ? 'Parar' : 'Animar';
    b.setAttribute('aria-label', sim ? 'Parar o movimento' : 'Animar o mapa');
    b.querySelector('path').setAttribute('d', sim ? 'M4.5 3h2.4v10H4.5zM9.1 3h2.4v10H9.1z' : 'M4.5 2.5v11l8.5-5.5z');
    acorda();
  }
  function cheio(sim) {
    if (sim === raiz.classList.contains('atlas-cheio')) return;
    raiz.classList.toggle('atlas-cheio', sim);
    document.documentElement.classList.toggle('atlas-sem-deslizar', sim);
    $('atlas-cheio').setAttribute('aria-pressed', String(sim));
    $('atlas-cheio').querySelector('span').textContent = sim ? 'Sair do ecrã inteiro' : 'Ecrã inteiro';
    // sem as barras do navegador, onde ele deixar; senão, ocupa a janela toda
    if (sim && raiz.requestFullscreen) raiz.requestFullscreen({navigationUI: 'hide'}).catch(() => {});
    else if (!sim && document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (g) mede();
  }
  function opcoes(sim) {
    if (!sim && $('atlas-opcoes').contains(document.activeElement)) $('atlas-mais').focus({preventScroll: true});
    $('atlas-opcoes').hidden = !sim;
    raiz.querySelector('.atlas-cmd').classList.toggle('atlas-mais', sim);
    $('atlas-mais').setAttribute('aria-expanded', String(sim));
    zonasDe = -1e9;
    acorda();
  }
  function comandos() {
    $('atlas-visita').onclick = e => paragem(0, e.currentTarget);
    $('atlas-opcoes').addEventListener('click', () => opcoes(false)); // escolhida uma, a lista fecha-se
    $('atlas-plano').onclick = () => vista(S.planoAlvo ? 0 : 1);
    $('atlas-pausa').onclick = () => anima(S.parado);
    $('atlas-perto').onclick = () => zoom(0.72);
    $('atlas-longe').onclick = () => zoom(1.39);
    $('atlas-centrar').onclick = () => (escolhido() ? limpa() : centra());
    $('atlas-cheio').onclick = () => cheio(!raiz.classList.contains('atlas-cheio'));
    $('atlas-mais').onclick = () => opcoes($('atlas-opcoes').hidden);
    $('atlas-ler').onclick = () => {
      if (S.aberta && !$('atlas-legenda').hidden) return fechaLegenda();
      abertaAntes = S.aberta;
      mostra('legenda');
      gaveta(true);
      $('atlas-legenda').querySelector('h2').focus({preventScroll: true});
    };
    $('atlas-pega').onclick = () => {
      if (S.rever || (S.aberta && escolhido())) return limpa(true);
      if (!S.aberta && !escolhido()) mostra('mudancas');
      gaveta(!S.aberta);
      // no computador, este botão sai de cena com o painel aberto
      if (S.aberta && !tel()) $('atlas-mudancas-titulo').focus({preventScroll: true});
    };
    $('atlas-fecha-mudancas').onclick = () => limpa(true);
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
      if (!e.target.closest('.atlas-cmd') && !$('atlas-opcoes').hidden) opcoes(false);
    });
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      if (!achados.hidden) esconde();
      else if (S.aberta && !$('atlas-legenda').hidden) fechaLegenda();
      else if (escolhido() || S.aberta) limpa(true);
      else if (!$('atlas-opcoes').hidden) opcoes(false);
      else if (raiz.classList.contains('atlas-cheio')) cheio(false);
    });
    // o navegador só dá o ecrã inteiro uns instantes depois de pedido: quem entretanto desistiu volta à página
    document.addEventListener('fullscreenchange', () => {
      if (!document.fullscreenElement) cheio(false);
      else if (!raiz.classList.contains('atlas-cheio')) document.exitFullscreen().catch(() => {});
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
  // O nó mais perto de um ponto do ecrã
  function noSob(p, folga) {
    let m = null,
      md = 1e9;
    S.nos.forEach(n => {
      if (n.w < 90 || n.foc < 0.3) return;
      const d = Math.hypot(n.sx - p.x, n.sy - p.y),
        r = n.cume ? REDE.ESFERA * n.s * 0.9 : Math.max(folga, raioDe(n) * n.s * 1.2),
        q = d / (n.cume ? 1.6 : 1); // dentro da esfera, os nós que lá passam à frente ganham
      if (d < r && q < md) {
        md = q;
        m = n;
      }
    });
    return m;
  }
  // A ligação mais perto, medida pelo meio do feixe
  function ligSob(p, folga) {
    let m = null,
      md = folga;
    S.lig.forEach(l => {
      if (luzAgora(l) < 0.3) return;
      const P = curvas(l)[0];
      ajeita(l);
      let x = 0,
        y = 0;
      for (let i = 1; i < 14; i++) {
        ponto(l, P, 15, i);
        if (T.w < 90) return;
        if (i > 1) {
          const dx = T.sx - x,
            dy = T.sy - y,
            u = prende(((p.x - x) * dx + (p.y - y) * dy) / (dx * dx + dy * dy + 1e-3), 0, 1),
            d = Math.hypot(x + dx * u - p.x, y + dy * u - p.y);
          if (d < md) {
            md = d;
            m = l;
          }
        }
        x = T.sx;
        y = T.sy;
      }
    });
    return m;
  }
  const zonaSob = p => {
    if (S.areas < 0.5) return null;
    const z = NOMES.find(o => p.x > o[1][0] - 6 && p.x < o[1][0] + o[1][2] + 6 && p.y > o[1][1] - 6 && p.y < o[1][1] + o[1][3] + 6);
    return z ? z[0] : null;
  };
  function gestos() {
    let toque = null,
      pinca = 0,
      ultMove = 0;
    const lugar = e => {
        const r = tela.getBoundingClientRect();
        return {x: e.clientX - r.left, y: e.clientY - r.top};
      },
      aproxima = f => {
        cam.dist = distancia(cam.dist * f);
      },
      sobre = (n, l, z) => {
        if (n === S.sobre && l === S.sobreLig && z === S.sobreZona) return;
        S.sobre = n;
        S.sobreLig = l;
        S.sobreZona = z;
        foca();
      };
    tela.addEventListener('pointerdown', e => {
      tela.setPointerCapture(e.pointerId);
      dedos.set(e.pointerId, lugar(e));
      toma();
      cam.vy = cam.vp = 0;
      toque = dedos.size === 1 ? Object.assign({mexeu: false}, lugar(e)) : null;
      pinca = 0;
    });
    tela.addEventListener('pointermove', e => {
      const p = lugar(e),
        d = dedos.get(e.pointerId);
      if (!d) {
        if (e.pointerType !== 'mouse') return;
        S.rato = p;
        const n = noSob(p, 13),
          l = n ? null : ligSob(p, 7),
          z = n || l || escolhido() ? null : zonaSob(p);
        tela.classList.toggle('toca', !!(n || l || z));
        if (escolhido()) return;
        sobre(n, l, z);
        if (l) acorda();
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
        cam.x -= dx / s;
        cam.y += dy / s;
      } else {
        const agora = performance.now(),
          dt = Math.max(8, agora - ultMove);
        cam.yaw -= dx * 0.0046;
        cam.pitch = prende(cam.pitch + dy * 0.0038, -1.25, 1.25);
        // ao largar, o mapa ainda desliza um pouco
        cam.vy = mistura(cam.vy, (-dx * 0.0046) / dt, 0.4);
        cam.vp = mistura(cam.vp, (dy * 0.0038) / dt, 0.4);
        ultMove = agora;
      }
    });
    const solta = e => {
      if (!dedos.delete(e.pointerId)) return;
      tela.classList.remove('pega');
      if (S.calmo || performance.now() - ultMove > 90) cam.vy = cam.vp = 0;
      if (e.type === 'pointerup' && toque && !toque.mexeu) {
        const p = lugar(e),
          rato = e.pointerType === 'mouse',
          n = noSob(p, rato ? 13 : 24),
          l = n ? null : ligSob(p, rato ? 7 : 13),
          z = n || l || escolhido() ? null : zonaSob(p);
        S.sobre = S.sobreLig = S.sobreZona = null;
        if (n && n !== S.sel) abre(n);
        else if (l && l !== S.selLig) abreLigacao(l);
        else if (z) abreArea(z);
        else if (!n && !l && (escolhido() || S.aberta)) limpa();
      }
      if (!dedos.size) toque = null;
      pinca = 0;
      acorda();
    };
    tela.addEventListener('pointerup', solta);
    tela.addEventListener('pointercancel', solta);
    tela.addEventListener('pointerleave', () => {
      S.rato = null;
      if (!dedos.size) sobre(null, null, null);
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
    tela.addEventListener('dblclick', () => centra());
    tela.addEventListener('keydown', e => {
      const f = {
        ArrowLeft: () => (cam.yaw += 0.14),
        ArrowRight: () => (cam.yaw -= 0.14),
        ArrowUp: () => (cam.pitch = prende(cam.pitch + 0.08, -1.25, 1.25)),
        ArrowDown: () => (cam.pitch = prende(cam.pitch - 0.08, -1.25, 1.25)),
        '+': () => aproxima(0.88),
        '-': () => aproxima(1.14),
        Home: () => centra()
      }[e.key === '=' ? '+' : e.key];
      if (!f) return;
      e.preventDefault();
      toma();
      f();
    });
  }

  // ---------------------------------------------------------------- medidas
  let larguraAnt = 0;
  function medeFita() {
    if (!q) return;
    const r = fita.getBoundingClientRect();
    if (!r.width || (r.width === fitaW && r.height === fitaH && fita.width === Math.round(fitaW * S.dpr))) return;
    fitaW = r.width;
    fitaH = r.height;
    fita.width = Math.round(fitaW * S.dpr);
    fita.height = Math.round(fitaH * S.dpr);
    fitaPor = true;
  }
  // A cena tem os seus próprios píxeis, menos do que os do ecrã se o aparelho não puder com todos
  function medeCena() {
    const n = nivel(),
      f = Math.min(1, S.dpr > 1.6 ? n.denso / S.dpr : 1, Math.sqrt(n.teto / (S.W * S.H * S.dpr * S.dpr)));
    cena.mede(S.W, S.H, Math.round(S.W * S.dpr * f), Math.round(S.H * S.dpr * f));
  }
  function mede(manter) {
    const noEcraTodo = raiz.classList.contains('atlas-cheio'),
      topo = raiz.getBoundingClientRect().top + window.scrollY;
    raiz.style.height = noEcraTodo ? '' : Math.max(500, window.innerHeight - topo) + 'px';
    S.W = raiz.clientWidth;
    S.H = raiz.clientHeight;
    larguraAnt = window.innerWidth;
    S.pe = tel() ? raiz.querySelector('.atlas-escolha').offsetHeight + 4 : 62;
    S.pega = tel() ? $('atlas-pega').offsetHeight : 0;
    // onde acaba o título, sem contar com a frase que só está à vista enquanto a página se carrega
    S.topo = raiz.querySelector('.atlas-topo').offsetTop + raiz.querySelector('h1').offsetHeight + raiz.querySelector('.atlas-entrada').offsetHeight;
    volta0();
    acertaTapado();
    zonasDe = -1e9;
    S.dpr = Math.min(window.devicePixelRatio || 1, S.nivel > 2 ? 2 : 3);
    tela.width = Math.round(S.W * S.dpr);
    tela.height = Math.round(S.H * S.dpr);
    if (S.gl) medeCena();
    medeFita();
    esvazia(letras);
    esvazia(selos);
    pintaFundo();
    if (!manter && S.pronto) {
      if (escolhido() && olhar) olha(...olhar);
      else Object.assign(cam, casaDaCamara, {voo: null});
    }
    acorda();
  }

  // ---------------------------------------------------------------- ciclo
  // Desenha-se enquanto o mapa estiver vivo ou houver alguma coisa a mudar. Parado, fica a última imagem e o ciclo pára; com a
  // página escondida ou o mapa fora do ecrã, também
  let pedido = 0,
    ult = 0,
    seguidas = 0, // imagens sem parar; a seguir a uma pausa recomeça, para a espera não passar por lentidão do aparelho
    tempos = [], // entre as últimas imagens, em ms
    avisos = 0,
    descanso = false, // só anda a luz: metade das imagens
    espera = 0,
    pedida = 0; // quando se pediu a cena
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
    em2D();
  }
  function em2D() {
    S.nivel = CFG.nivel || 0;
    poeFolhas(true);
  }
  // A cena em WebGL2 assim que estiver compilada; sem ela, 2D
  function modoDeDesenho() {
    if (cena && cena.perdida()) largaCena();
    const gl = !!cena && cena.pronta();
    if (gl === S.gl) return;
    S.gl = gl;
    raiz.dataset.cena = gl ? 'webgl' : '2d';
    poeFolhas(!gl);
    espera = performance.now() + 1500; // as primeiras imagens da cena não contam para medir o aparelho
    mede(true);
  }
  // O aparelho não acompanha: menos fios e menos efeitos, a mesma nitidez; depois 2D; em último caso, parado. Vale o tempo do
  // meio de cada segundo, porque um soluço sozinho não quer dizer nada; e, se for por pouco, só à segunda vez seguida
  function adapta(tm, dt) {
    if (CFG.nivel != null || tm < espera || falta) return (tempos = []);
    tempos.push(dt);
    if (tempos.length < 8 || tempos.reduce((a, b) => a + b) < 1000) return;
    const alvo = descanso ? Math.max(44, nivel().alvo) : nivel().alvo,
      lento = tempos.sort((a, b) => a - b)[tempos.length >> 1];
    tempos = [];
    avisos = lento > alvo ? avisos + (lento > alvo * 1.9 ? 2 : 1) : 0;
    if (avisos < 2) return;
    avisos = 0;
    espera = tm + 1800;
    if (S.nivel < niveis().length - 1) S.nivel = Math.min(niveis().length - 1, S.nivel + (lento > alvo * 1.9 ? 2 : 1));
    else if (S.gl) largaCena();
    else if (!S.parado) return anima(false);
    else return;
    modoDeDesenho();
    mede(true);
  }
  // A rede nasce do centro para fora, e a câmara recua com ela. Quem pediu menos movimento, ou veio direito a um nó, vê-a já feita
  function comecaEntrada(feita) {
    if (feita || S.calmo || S.parado) S.entra = CHEGOU;
    else {
      Object.assign(cam, {dist: casaDaCamara.dist * 0.4, yaw: RUMO - 0.7, pitch: 0.34});
      const c = aoAlto(S.por.get('constituicao').base);
      Object.assign(cam, {x: c[0], y: c[1], z: c[2]});
      S.lenteAberta = 13;
    }
  }
  function quadro(tm) {
    pedido = 0;
    // 30 imagens por segundo num aparelho lento e, para poupar bateria, sempre que só anda a luz: no telemóvel, logo que se deixa
    // de mexer; no computador, ao fim de um minuto. Entre duas imagens passam pelo menos 30 ms: dá 30 por segundo em ecrãs de
    // 60, 90 e 120 Hz (com 25 ms, um de 120 Hz fazia 40)
    const ocioso = tm - S.ultToque,
      calmo = tm - S.ultMexe > (tel() ? 1200 : 60000) && ocioso > (tel() ? 1200 : 60000);
    if (calmo !== descanso) {
      descanso = calmo;
      seguidas = 0; // mede-se outra vez o aparelho, a este ritmo
      tempos = [];
    }
    if (tm - ult < (nivel().calma || descanso || (retratoLuz === 1 && !falta && comRetrato()) ? 30 : 13)) return pede();
    modoDeDesenho();
    if (S.gl && cena.ocupada()) return pede(); // a placa ainda vai nas imagens anteriores
    const dt = seguidas ? Math.min(400, tm - ult) : 16,
      seg = Math.min(dt, 100) / 1000;
    ult = tm;
    if (seguidas > 12) adapta(tm, dt);
    passou = dt;
    mexe = vivo = false;
    S.tv += seg;
    // o relógio da cena arranca e pára devagar. No telemóvel esquecido três minutos, descansa até lhe tocarem
    const corre = !S.parado && !(tel() && ocioso > 180000);
    S.ritmo += ((corre ? 1 : 0) - S.ritmo) * (S.calmo ? 1 : 1 - Math.exp(-dt / 320));
    if (!corre && S.ritmo < 0.02) S.ritmo = 0;
    S.t += seg * S.ritmo;
    if (S.entra < CHEGOU && (S.gl || (!cena && !porVir) || tm - pedida > 9000)) {
      if (!S.entra && !cam.voo && !escolhido()) centra(4.6);
      S.entra = Math.min(CHEGOU, S.entra + seg);
      mexe = vivo = true;
    }
    S.plano = chega(S.plano, S.planoAlvo, 300);
    S.folego = chega(S.folego, comRetrato() ? 0 : 1, 700);
    S.vida = 4.2 * S.folego * (1 - 0.75 * suave(S.plano));
    S.deriva = chega(S.deriva, S.planoAlvo || comRetrato() ? 0 : escolhido() ? 0.28 : 1, 1100);
    S.recolhe = chega(S.recolhe || 0, escolhido() ? 1 : 0, 420);
    S.lenteAberta = chega(S.lenteAberta || 0, (escolhido() ? 6.5 : 3.6) * (tel() ? 0.75 : 1), 900);
    Object.keys(AREAS).forEach(a => {
      S.tecido[a] = chega(S.tecido[a], S.area === a || S.sobreZona === a ? 1.8 : !S.foco ? 1 : escolhido() ? 0.2 : 0.65, 380);
    });
    const ja = S.marcos.filter(m => m[0] <= S.tv);
    S.marcos = S.marcos.filter(m => m[0] > S.tv);
    ja.forEach(m => m[1]());
    S.nos.forEach(n => {
      n.calor = n.calor < 0.03 ? 0 : n.calor * Math.exp(-dt / 900);
      if (S.tv >= n.focHora) n.foc = chega(n.foc, n.focAlvo, 170);
      else mexe = true;
    });
    if (S.todas.some(l => frente(l) < 1.7 && l.antes !== l.agora)) mexe = vivo = true;
    mexeNos(dt);
    const v = cam.voo;
    if (v) {
      const u = v.dur ? suave(prende((S.tv - v.t0) / v.dur, 0, 1)) : 1;
      Object.keys(v.para).forEach(k => {
        cam[k] = mistura(v.de[k], v.para[k], u);
      });
      if (u >= 1) cam.voo = null;
      mexe = vivo = true;
    } else if (!dedos.size && Math.abs(cam.vy) + Math.abs(cam.vp) > 2e-5) {
      cam.yaw += cam.vy * dt;
      cam.pitch = prende(cam.pitch + cam.vp * dt, -1.25, 1.25);
      cam.vy *= Math.exp(-dt / 420);
      cam.vp *= Math.exp(-dt / 420);
      mexe = vivo = true;
    }
    const chegaram = S.cometas.filter(c => S.tv - c.t0 >= c.dur);
    S.cometas = S.cometas.filter(c => S.tv - c.t0 < c.dur);
    chegaram.forEach(c => c.fim && c.fim());
    if (S.gl) pintaGL();
    else pinta2D();
    pintaFita();
    S.quadros++;
    seguidas++;
    if (vivo || S.cometas.length) S.ultMexe = tm;
    if (S.ritmo || corre || mexe || cam.voo || S.cometas.length || S.marcos.length || tm < S.acordado || S.nos.some(n => n.calor)) return pede();
    seguidas = 0;
    if ((cena || porVir) && !S.gl) setTimeout(pede, 100); // a cena ainda não está pronta
  }

  // ---------------------------------------------------------------- arranque
  // Monta o mapa no dia de hoje, em Lisboa. Uma ligação com «ate» desaparece no dia seguinte; com «desde», diz a partir de quando
  // vale. Um apoio com «transicao» mostra o texto de antes ou o de depois e, se acaba, deixa de aparecer como aberto a pedidos
  let dados = '';
  function monta() {
    const d = JSON.parse(dados),
      areas = Object.keys(AREAS);
    S.quando = hoje();
    S.leis = d.leis;
    S.por.clear();
    d.nos.forEach(n => {
      n.liga = [];
      n.antigo = !!n.transicao && !!n.transicao.acaba && S.quando >= n.transicao.data;
      S.por.set(n.id, n);
    });
    S.nos = d.nos;
    S.todas = d.ligacoes.map(l => {
      const o = {
        id: l.id,
        tipo: l.tipo,
        doc: l.base === 'documentada',
        fonte: l.fonte,
        artigo: l.artigo,
        nota: l.nota,
        pagina: l.pagina,
        desde: l.desde,
        ate: l.ate,
        a: S.por.get(l.de),
        b: S.por.get(l.para),
        fase: sorte(l.id, 2),
        vale: !l.ate || l.ate >= S.quando
      };
      Object.assign(o, {antes: o.vale ? 1 : 0, agora: o.vale ? 1 : 0, t0: 0, dur: 0, sentido: 1});
      if (!o.vale) return o;
      o.a.liga.push(o);
      o.b.liga.push(o);
      return o;
    });
    S.lig = S.todas.filter(l => l.vale);
    // uma lei publicada pode só começar a aplicar-se meses depois: nesse dia volta ao mapa, sem mexer nos dados
    const comecos = d.eventos.filter(e => e.comeca).map(e => Object.assign({}, e, {id: e.id + '-comeca', data: e.efeitos, titulo: e.comeca, publicada: e.data}));
    S.eventos = d.eventos
      .concat(comecos)
      .sort((a, b) => (a.data < b.data) - (a.data > b.data)) // da mais recente para a mais antiga
      .map(e => Object.assign({}, e, {nos: e.nos.map(i => S.por.get(i)), de: e.de ? S.por.get(e.de) : null}));
    // o lugar de cada nó conta com todas as ligações, para o mapa não mudar de forma quando uma acaba
    REDE.dispoe(S.nos, S.todas, grupo);
    S.fixos = REDE.prepara(S.nos, S.todas, areas);
    S.casas = S.fixos.map(f => f.slice());
    S.nos.forEach(n =>
      Object.assign(n, {
        fase: sorte(n.id, 1),
        tom: n.cume ? CLARO : AREAS[n.area].cor,
        base: n.casa,
        pos: n.casa.slice(),
        vel: [0, 0, 0],
        vai: n.casa,
        quieto: n.casa,
        prox: null,
        foc: 1,
        focAlvo: 1,
        focHora: 0,
        calor: 0,
        cor: LIMA,
        rot: 0,
        mud: 0,
        pend: false
      })
    );
    S.todas.forEach(l => {
      // a cor é a do apoio ou da situação; entre leis, a da lei
      const dono = [l.a, l.b].find(n => grupo(n) === 'apoio') || (l.a.cume ? l.b : l.a);
      l.tom = l.a.cume ? entre(l.b.tom, MENTA, 0.6) : dono.tom;
    });
    S.tecido = {};
    areas.forEach(a => (S.tecido[a] = 1));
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
    if (g) mede();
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
      anima(!S.parado);
      const pedido1 = location.hash.slice(1),
        inicial = S.por.get(pedido1);
      if (g) {
        gestos();
        S.W = raiz.clientWidth;
        if (tel()) S.nivel = CFG.nivel == null ? 1 : CFG.nivel;
        poeFolhas(true);
        mede();
        S.ultToque = S.ultMexe = pedida = performance.now();
        Object.assign(cam, casaDaCamara, {yaw: RUMO, pitch: INCLINA});
        comecaEntrada(!!inicial);
        S.pronto = true;
        setTimeout(criaCena, 40);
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
            // no telemóvel, a barra do navegador aparece e desaparece ao deslizar a página: não conta como outro tamanho
            const topo = raiz.classList.contains('atlas-cheio') ? 0 : raiz.getBoundingClientRect().top + window.scrollY;
            if (window.innerWidth !== larguraAnt || Math.abs(window.innerHeight - S.H - topo) > (topo ? 120 : 1)) mede();
          }, 150);
        });
        menos.addEventListener('change', () => {
          S.calmo = menos.matches;
          if (S.calmo) {
            S.cometas = [];
            S.marcos.splice(0).forEach(m => m[1]());
            S.entra = CHEGOU;
            anima(false);
          }
        });
        if (document.fonts && document.fonts.load)
          Promise.all([document.fonts.load('700 14px "TD Titulos"'), document.fonts.load('500 12px "TD Titulos"')])
            .then(() => {
              esvazia(letras);
              fitaPor = true;
              acorda();
            })
            .catch(() => {});
      } else {
        raiz.classList.add('atlas-sem-mapa'); // sem desenho, fica o texto
        gaveta(true);
      }
      if (inicial) abre(inicial);
      else if (/^lista-/.test(pedido1) && $(pedido1)) vaiA(pedido1);
      raiz.setAttribute('data-pronto', '1');
      pede();
    })
    .catch(e => {
      $('atlas-estado').replaceChildren('Não foi possível carregar o mapa. Recarrega a página ou lê os ', el('a', {href: '/#guias-de-apoios'}, 'guias por tema'), '.');
      raiz.classList.add('atlas-falhou');
      console.error('Atlas:', e);
    });
  window.AtlasDireitos = {estado: S, camara: cam, abre: id => abre(S.por.get(id)), abreLigacao: id => abreLigacao(S.lig.find(l => l.id === id)), nomes: () => NOMES, cena: () => cena};
})();
