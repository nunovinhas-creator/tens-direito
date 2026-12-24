/* Atlas dos direitos: a forma da rede. Dá um lugar a cada nó e tece os fios: os de cada ligação, os ramos de cada nó, o
   tecido de cada área, a esfera armilar e o que se vê ao longe. Para os mesmos dados sai sempre igual, porque o acaso vem do
   nome de cada coisa. Não desenha nada nem sabe de leis: quem desenha é atlas-cena.js (WebGL2) ou atlas.js (2D). */
(function () {
  'use strict';
  const TAU = Math.PI * 2,
    prende = (x, a, b) => (x < a ? a : x > b ? b : x),
    passa = (a, b, x) => {
      const t = prende((x - a) / (b - a), 0, 1);
      return t * t * (3 - 2 * t);
    };

  // ---------------------------------------------------------------- acaso com semente
  function semente(s, n) {
    let h = 2166136261 ^ (n || 0);
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    h ^= h >>> 13;
    h = Math.imul(h, 1540483477);
    return (h ^ (h >>> 15)) >>> 0;
  }
  function dado(s, n) {
    let a = semente(s, n);
    return () => {
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const sino = r => Math.sqrt(-2 * Math.log(1 - r() * 0.9999)) * Math.cos(TAU * r()); // distribuição normal

  // ---------------------------------------------------------------- lugar de cada nó
  // O meio de cada zona, vista de frente. A proteção social fica ao centro, porque é a que tem mais ligações às outras
  const ZONAS = {
      protecao: [34, -8, 10],
      desemprego: [-352, 104, 70],
      doenca: [-318, -162, -90],
      parentalidade: [50, -206, 110],
      incapacidade: [395, -92, -50],
      carreira: [228, 184, 70]
    },
    // quanto cada tipo se afasta do centro do mapa, em relação ao meio da sua zona: as leis por dentro, as pessoas por fora
    FORA = {situacao: 1.5, apoio: 0.98, condicao: 1.13, quem: 0.56, valor: 0.5, lei: 0.54},
    // quando cada tipo nasce, em segundos, na entrada: da Constituição para as leis e destas para a vida das pessoas
    NASCE = {cume: 0.15, lei: 0.95, quem: 1.35, valor: 1.35, apoio: 1.75, condicao: 2.35, situacao: 2.7},
    CUME = [-52, 22, 10],
    ESFERA = 86,
    VOLTAS = 480;

  // «grupo» diz o tipo de cada nó. Molas nas ligações, folga entre nomes e um puxão para a zona de cada um
  function dispoe(nos, lig, grupo) {
    const N = nos.length,
      folga = nos.map(n => {
        const k = grupo(n);
        return k === 'cume' ? 122 : k === 'situacao' ? 68 : k === 'apoio' ? 34 + n.peso * 3 : 27;
      }),
      alvo = nos.map(n => (n.cume ? CUME : ZONAS[n.area].map(x => x * FORA[grupo(n)]))),
      F = new Float32Array(N * 3),
      pos = new Float32Array(N * 3),
      indice = new Map(nos.map((n, i) => [n, i]));
    nos.forEach((n, i) => {
      const r = dado(n.id, 3);
      [150, 150, 230].forEach((l, c) => (pos[i * 3 + c] = alvo[i][c] + (n.cume ? 0 : (r() - 0.5) * l)));
    });
    for (let volta = 0; volta < VOLTAS; volta++) {
      F.fill(0);
      for (let i = 0; i < N; i++)
        for (let j = i + 1; j < N; j++) {
          const a = i * 3,
            b = j * 3,
            dx = pos[a] - pos[b],
            dy = pos[a + 1] - pos[b + 1],
            dz = pos[a + 2] - pos[b + 2],
            frente = Math.hypot(dx, dy * 1.55) + 0.01, // os nomes ficam por baixo dos nós: precisam de mais espaço em altura
            min = folga[i] + folga[j] + 28,
            d = Math.sqrt(dx * dx + dy * dy + dz * dz + 400),
            f = 5200 / (d * d * d);
          let kx = f,
            ky = f;
          if (frente < min) {
            kx += ((min - frente) / frente) * 0.32;
            ky += ((min - frente) / frente) * 0.5;
          }
          F[a] += dx * kx;
          F[a + 1] += dy * ky;
          F[a + 2] += dz * f * 1.5;
          F[b] -= dx * kx;
          F[b + 1] -= dy * ky;
          F[b + 2] -= dz * f * 1.5;
        }
      lig.forEach(l => {
        const a = indice.get(l.a) * 3,
          b = indice.get(l.b) * 3,
          mesma = l.a.area === l.b.area,
          longe = l.a.cume || l.b.cume ? 190 : mesma ? 118 : 240,
          dx = pos[b] - pos[a],
          dy = pos[b + 1] - pos[a + 1],
          dz = pos[b + 2] - pos[a + 2],
          d = Math.hypot(dx, dy, dz) + 0.01,
          f = ((d - longe) / d) * (l.doc ? 0.02 : 0.012) * (mesma ? 1 : 0.35);
        F[a] += dx * f;
        F[a + 1] += dy * f;
        F[a + 2] += dz * f;
        F[b] -= dx * f;
        F[b + 1] -= dy * f;
        F[b + 2] -= dz * f;
      });
      const passo = 1 - (0.65 * volta) / VOLTAS;
      nos.forEach((n, i) => {
        if (n.cume) return;
        for (let c = 0; c < 3; c++) pos[i * 3 + c] += prende(F[i * 3 + c] + (alvo[i][c] - pos[i * 3 + c]) * 0.022, -14, 14) * passo;
        pos[i * 3 + 2] = prende(pos[i * 3 + 2], -230, 230);
      });
    }
    nos.forEach((n, i) => {
      n.casa = [pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]];
      n.nasce = NASCE[grupo(n)] + 0.35 * dado(n.id, 5)();
    });
  }

  // ---------------------------------------------------------------- corrente
  // Um campo de direções suave e sem fontes (o rotacional de uma soma de ondas): é ele que dá ao tecido o ar de coisa viva
  const ONDAS = (() => {
    const r = dado('corrente', 1),
      l = [];
    for (let i = 0; i < 10; i++) {
      const f = 0.0034 + 0.0098 * Math.pow(i / 9, 1.4),
        k = [sino(r), sino(r), sino(r)],
        m = f / Math.hypot(...k),
        v = [sino(r), sino(r), sino(r)],
        q = k.map(x => x * m);
      l.push([...q, r() * TAU, (q[1] * v[2] - q[2] * v[1]) / f, (q[2] * v[0] - q[0] * v[2]) / f, (q[0] * v[1] - q[1] * v[0]) / f]);
    }
    return l;
  })();
  function corrente(x, y, z, o) {
    let a = 0,
      b = 0,
      c = 0;
    for (let i = 0; i < ONDAS.length; i++) {
      const w = ONDAS[i],
        q = Math.cos(w[0] * x + w[1] * y + w[2] * z + w[3]);
      a += w[4] * q;
      b += w[5] * q;
      c += w[6] * q;
    }
    const m = Math.hypot(a, b, c) + 1e-6;
    o[0] = a / m;
    o[1] = b / m;
    o[2] = c / m;
  }

  // Um fio que segue a corrente a partir de um ponto. Devolve os pontos em «P»
  function segue(p, m, passo, puxa, P) {
    const c = p.slice(),
      O = [0, 0, 0];
    let vx = 0,
      vy = 0,
      vz = 0;
    for (let i = 0; i < m; i++) {
      for (let k = 0; k < 3; k++) P[i * 3 + k] = c[k];
      corrente(c[0], c[1], c[2], O);
      // à volta do centro, a corrente roda com ele
      const x = c[0] - CUME[0],
        y = c[1] - CUME[1],
        q = Math.hypot(x, y) + 40;
      vx = vx * 0.6 + (O[0] - (y / q) * puxa) * 0.4;
      vy = vy * 0.6 + (O[1] + (x / q) * puxa) * 0.4;
      vz = vz * 0.6 + O[2] * 0.4;
      const v = passo / (Math.hypot(vx, vy, vz) + 1e-6);
      c[0] += vx * v;
      c[1] += vy * v;
      c[2] += vz * v;
    }
    return P;
  }
  // Os fios do tecido, um a um: em que área nasce e por onde passa
  function tecidoDe(nos, areas, quantos, f) {
    const r = dado('tecido', 17),
      {centro, raio} = zonas(nos, areas),
      peso = areas.map(a => nos.filter(n => n.area === a).length),
      soma = peso.reduce((a, b) => a + b, 0),
      P = new Float32Array(64 * 3);
    for (let k = 0; k < quantos; k++) {
      let x = r() * soma,
        a = 0;
      while (a < areas.length - 1 && x > peso[a]) x -= peso[a++];
      const p = [0, 1, 2].map(i => centro[areas[a]][i] + sino(r) * raio[areas[a]][i] * [0.95, 0.95, 1.1][i]),
        m = 20 + Math.round(r() * 14);
      f(a, p, m, segue(p, m, 9, 0.35, P), centro[areas[a]], r());
    }
  }

  // ---------------------------------------------------------------- fios
  // Cada ponto de um fio são dois vértices, um de cada lado, com 20 bytes: desvio em relação à reta entre os dois nós
  // (int16 ×3), avanço no fio (uint16), direção e lado (int8 ×4), nó de partida, nó de chegada, ligação e tipo (uint8 ×4) e
  // área de partida, área de chegada, acaso do fio e hora em que nasce (uint8 ×4). Como o desvio é relativo, mexer um nó mexe
  // os fios que lhe chegam
  const VERTICE = 20,
    ESCALA = 1024, // um desvio de 32767 vale 1024 unidades do mapa
    HORA = 6, // a hora de nascer vai de 0 a 6 segundos
    TIPO = {ligacao: 0, tema: 1, ramo: 2, tecido: 3, longe: 4, esfera: 5};
  function tear(capacidade) {
    let n = 0,
      i16,
      u16,
      i8,
      u8;
    const estende = () => {
      const antes = u8,
        dados = new ArrayBuffer(capacidade * VERTICE);
      i16 = new Int16Array(dados);
      u16 = new Uint16Array(dados);
      i8 = new Int8Array(dados);
      u8 = new Uint8Array(dados);
      if (antes) u8.set(antes);
    };
    estende();
    const T = {
      get n() {
        return n;
      },
      feito: () => u8.buffer.slice(0, n * VERTICE),
      // P: pontos em x, y, z; U: avanço de cada um; H: hora em que nasce cada ponto
      fio(P, U, H, m, a, b, lig, tipo, areaA, areaB, acaso) {
        if (n + 2 * m + 2 > capacidade) {
          capacidade = Math.ceil(capacidade * 1.3);
          estende();
        }
        for (let i = 0; i < m; i++) {
          const j = i * 3,
            e = (i ? i - 1 : 0) * 3,
            d = (i < m - 1 ? i + 1 : i) * 3;
          let tx = P[d] - P[e],
            ty = P[d + 1] - P[e + 1],
            tz = P[d + 2] - P[e + 2];
          const l = 127 / (Math.hypot(tx, ty, tz) + 1e-6);
          tx *= l;
          ty *= l;
          tz *= l;
          // o primeiro e o último vértice repetem-se: separam este fio do anterior e do seguinte na mesma tira
          for (let k = 0; k < 2; k++) {
            for (let vez = (i === 0 && k === 0) || (i === m - 1 && k === 1) ? 2 : 1; vez; vez--) {
              const o = n++ * VERTICE,
                h = o >> 1;
              const q = T.desvio;
              i16[h] = prende(Math.round((q[j] / ESCALA) * 32767), -32767, 32767);
              i16[h + 1] = prende(Math.round((q[j + 1] / ESCALA) * 32767), -32767, 32767);
              i16[h + 2] = prende(Math.round((q[j + 2] / ESCALA) * 32767), -32767, 32767);
              u16[h + 3] = Math.round(prende(U[i], 0, 1) * 65535);
              i8[o + 8] = tx;
              i8[o + 9] = ty;
              i8[o + 10] = tz;
              i8[o + 11] = k ? 127 : -127;
              u8[o + 12] = a;
              u8[o + 13] = b;
              u8[o + 14] = lig;
              u8[o + 15] = tipo;
              u8[o + 16] = areaA;
              u8[o + 17] = areaB;
              u8[o + 18] = acaso * 255;
              u8[o + 19] = prende((H[i] / HORA) * 255, 0, 255);
            }
          }
        }
      },
      desvio: null
    };
    return T;
  }

  // A linha do meio de uma ligação: uma curva que passa perto do meio das zonas, para as ligações entre duas zonas correrem
  // juntas, e que contorna a esfera do centro em vez de a atravessar
  function eixo(l, centro, m) {
    const A = l.de.casa,
      B = l.para.casa,
      r = dado(l.id, 7),
      c = [0, 1, 2].map(i => B[i] - A[i]),
      comp = Math.hypot(...c),
      mesma = l.a.area === l.b.area,
      HA = centro[l.de.area],
      HB = centro[l.para.area],
      v = [sino(r), sino(r), sino(r)],
      p = [c[1] * v[2] - c[2] * v[1], c[2] * v[0] - c[0] * v[2], c[0] * v[1] - c[1] * v[0]],
      pl = Math.hypot(...p) + 1e-6,
      arco = comp * (mesma ? 0.2 + 0.2 * r() : 0.1 + 0.1 * r()),
      junta = l.a.cume || l.b.cume ? 0.12 : mesma ? 0.26 : 0.5,
      C1 = [0, 1, 2].map(i => A[i] + c[i] * 0.32 + (HA[i] - (A[i] + c[i] * 0.32)) * junta + (p[i] / pl) * arco),
      C2 = [0, 1, 2].map(i => A[i] + c[i] * 0.68 + (HB[i] - (A[i] + c[i] * 0.68)) * junta + (p[i] / pl) * arco * (mesma ? 0.25 : 0.6)),
      P = new Float32Array(m * 3);
    for (let i = 0; i < m; i++) {
      const u = i / (m - 1),
        w = 1 - u,
        a = w * w * w,
        b = 3 * w * w * u,
        d = 3 * w * u * u,
        e = u * u * u;
      for (let k = 0; k < 3; k++) P[i * 3 + k] = a * A[k] + b * C1[k] + d * C2[k] + e * B[k];
      if (!l.a.cume && !l.b.cume) {
        const x = P[i * 3] - CUME[0],
          y = P[i * 3 + 1] - CUME[1],
          z = P[i * 3 + 2] - CUME[2],
          q = Math.hypot(x, y, z) + 1e-6,
          f = 1 + (Math.max(0, ESFERA * 1.5 - q) / q) * passa(0, 0.2, u) * passa(0, 0.2, w);
        P[i * 3] = CUME[0] + x * f;
        P[i * 3 + 1] = CUME[1] + y * f;
        P[i * 3 + 2] = CUME[2] + z * f;
      }
    }
    return P;
  }

  // O meio e o tamanho de cada área
  function zonas(nos, areas) {
    const centro = {},
      raio = {};
    areas.forEach(a => {
      const l = nos.filter(n => n.area === a && !n.cume);
      centro[a] = [0, 1, 2].map(i => l.reduce((s, n) => s + n.casa[i], 0) / l.length);
      raio[a] = [0, 1, 2].map(i => 40 + Math.sqrt(l.reduce((s, n) => s + Math.pow(n.casa[i] - centro[a][i], 2), 0) / l.length));
    });
    return {centro: centro, raio: raio};
  }
  // Outras zonas da rede, ao longe e por enquanto sem nada: são só cenário
  const ILHAS = (() => {
    const r = dado('longe', 19);
    return Array.from({length: 9}, (_, i) => {
      const a = (i / 9) * TAU + (r() - 0.5) * 0.5,
        d = 1150 + r() * 900;
      return [Math.cos(a) * d, (r() - 0.5) * 1150, Math.sin(a) * d];
    });
  })();
  // O que a cena e o 2D precisam de saber de cada nó e de cada ligação: o sentido em que a luz corre, a linha do meio e o
  // comprimento. Devolve os lugares fixos a que o tecido se prende: o meio de cada área e as ilhas ao longe
  function prepara(nos, lig, areas) {
    const centro = zonas(nos, areas).centro;
    nos.forEach((n, i) => (n.i = i));
    lig.forEach((l, i) => {
      l.i = i;
      const vem = l.a.nasce <= l.b.nasce; // a luz corre das leis para as pessoas
      l.de = vem ? l.a : l.b;
      l.para = vem ? l.b : l.a;
      l.reta = Math.hypot(...[0, 1, 2].map(k => l.a.casa[k] - l.b.casa[k]));
      l.rumo = [0, 1, 2].map(k => (l.para.casa[k] - l.de.casa[k]) / l.reta);
      l.m = prende(Math.round(l.reta / 8), 24, 40);
      l.eixo = eixo(l, centro, l.m);
      l.comp = 0;
      for (let k = 1; k < l.m; k++) l.comp += Math.hypot(...[0, 1, 2].map(c => l.eixo[k * 3 + c] - l.eixo[k * 3 - 3 + c]));
    });
    return areas.map(a => centro[a]).concat(ILHAS);
  }

  // Tece tudo, depois de prepara(). «areas» é a lista das áreas, pela ordem das cores. Devolve os vértices, em troços que se
  // podem encurtar num aparelho lento: dentro de cada troço os fios vêm baralhados. «parte», de 0 a 1, é a quantidade de fios
  function tece(nos, lig, areas, parte) {
    const T = tear(Math.round(330000 * parte)),
      cor = new Map(areas.map((a, i) => [a, i])),
      {centro, raio} = zonas(nos, areas),
      troco = {},
      buf = new Float32Array(64 * 3),
      dv = new Float32Array(64 * 3),
      U = new Float32Array(64),
      H = new Float32Array(64),
      O = [0, 0, 0];
    T.desvio = dv;
    const fixo = i => nos.length + i,
      abre = (nome, f) => {
        const ini = T.n;
        f();
        troco[nome] = [ini, T.n - ini];
      };

    // ligações: de cada volta sai um fio de cada uma, para se poderem tirar fios sem apagar nenhuma
    abre('ligacoes', () => {
      const quantos = lig.map(l => Math.round((l.doc ? 30 + Math.min(16, l.comp / 18) : l.a.cume || l.b.cume ? 22 : 13) * parte)),
        acaso = lig.map(l => dado(l.id, 11));
      for (let f = 0; f < Math.max(...quantos); f++)
        lig.forEach((l, i) => {
          if (f >= quantos[i]) return;
          const r = acaso[i],
            solto = f && r() < 0.14 ? 1.9 : 1, // alguns fios afastam-se do feixe
            S = (l.doc ? 7.5 + l.comp * 0.034 : 6 + l.comp * 0.03) * solto,
            perto = () => prende(sino(r), -1.9, 1.9) * S,
            a = [perto(), perto(), perto()],
            b = [perto() * 0.45, perto() * 0.45, perto() * 0.45],
            q = 1 + r() * 1.5,
            fase = r() * TAU;
          for (let i = 0; i < l.m; i++) {
            // mais pontos junto aos nós, que é onde o fio mais curva
            const u = 0.5 - 0.5 * Math.cos((Math.PI * i) / (l.m - 1)),
              e = Math.pow(Math.sin(Math.PI * u), 1.35),
              s = Math.sin(u * q * Math.PI + fase) * e,
              o = u * (l.m - 1),
              j = Math.min(l.m - 2, Math.floor(o));
            U[i] = u;
            H[i] = l.de.nasce + (l.para.nasce - l.de.nasce) * u + 0.25;
            for (let k = 0; k < 3; k++) {
              buf[i * 3 + k] = l.eixo[j * 3 + k] * (1 - o + j) + l.eixo[j * 3 + 3 + k] * (o - j) + a[k] * e + b[k] * s;
              dv[i * 3 + k] = buf[i * 3 + k] - (l.de.casa[k] + (l.para.casa[k] - l.de.casa[k]) * u);
            }
          }
          T.fio(buf, U, H, l.m, l.de.i, l.para.i, l.i, l.doc ? TIPO.ligacao : TIPO.tema, cor.get(l.de.area), cor.get(l.para.area), r());
        });
    });

    // ramos: o que faz de cada nó uma célula, e não um círculo. Acabam no ar, sem tocar noutro nó
    const ramo = (n, r, p, d, falta, u0, nivel) => {
      const m = Math.round(7 + r() * 5),
        passo = falta / (m + 2);
      const P = [p.slice()],
        D = d.slice();
      for (let i = 1; i < m; i++) {
        corrente(p[0] * 2.3 + n.casa[0], p[1] * 2.3 + n.casa[1], p[2] * 2.3 + n.casa[2], O);
        for (let k = 0; k < 3; k++) D[k] += O[k] * 0.34 + (r() - 0.5) * 0.2;
        const q = Math.hypot(...D);
        for (let k = 0; k < 3; k++) {
          D[k] /= q;
          p[k] += D[k] * passo;
        }
        P.push(p.slice());
      }
      P.forEach((x, i) => {
        const u = u0 + (1 - u0) * (i / (m - 1)) * (nivel ? 1 : 0.72);
        U[i] = u;
        H[i] = n.nasce + 0.2 + u * 0.9;
        for (let k = 0; k < 3; k++) buf[i * 3 + k] = dv[i * 3 + k] = x[k];
      });
      T.fio(buf, U, H, m, n.i, n.i, 0, TIPO.ramo, cor.get(n.area), cor.get(n.area), r());
      if (nivel > 1) return;
      [0.45, 0.8].forEach(onde => {
        if (r() < 0.24 + nivel * 0.25) return;
        const i = Math.max(1, Math.round((m - 1) * onde)),
          e = [0, 1, 2].map(k => P[i][k] - P[i - 1][k] + sino(r) * passo * 0.75),
          q = Math.hypot(...e) + 1e-6;
        ramo(n, r, P[i].slice(), e.map(x => x / q), falta * (0.42 + 0.26 * r()), U0(u0, onde, nivel), nivel + 1);
      });
    };
    const U0 = (u0, onde, nivel) => u0 + (1 - u0) * onde * (nivel ? 1 : 0.72);
    abre('ramos', () => {
      const raizes = [];
      nos.forEach(n => {
        if (n.cume) return;
        const r = dado(n.id, 13),
          peso = n.tipo === 'situacao' ? 5.4 : n.peso,
          k = Math.round((4 + peso * 2.3) * parte),
          fora = [0, 1, 2].map(i => n.casa[i] - centro[n.area][i]),
          fl = Math.hypot(...fora) + 1e-6;
        for (let i = 0; i < k; i++) {
          const d = [sino(r) + (fora[0] / fl) * 0.5, sino(r) + (fora[1] / fl) * 0.5, sino(r) + (fora[2] / fl) * 0.5],
            q = Math.hypot(...d) + 1e-6;
          raizes.push([i, n, r, d.map(x => x / q), (20 + peso * 11) * (0.55 + 0.9 * r())]);
        }
      });
      raizes.sort((a, b) => a[0] - b[0]).forEach(x => ramo(x[1], x[2], x[3].map(y => y * 3), x[3], x[4], 0, 0));
    });

    // tecido: o corpo de cada área
    abre('tecido', () =>
      tecidoDe(nos, areas, Math.round(1500 * parte), (a, p, m, P, c, acaso) => {
        const h = 0.9 + Math.hypot(p[0] - CUME[0], p[1] - CUME[1]) / 240;
        for (let i = 0; i < m; i++) {
          for (let k = 0; k < 3; k++) dv[i * 3 + k] = P[i * 3 + k] - c[k];
          U[i] = i / (m - 1);
          H[i] = h + U[i] * 1.2;
        }
        T.fio(P, U, H, m, fixo(a), fixo(a), 0, TIPO.tecido, a, a, acaso);
      })
    );
    // ao longe
    abre('longe', () => {
      const r = dado('longe', 20);
      for (let f = 0; f < 760 * parte; f++) {
        const i = Math.floor(r() * ILHAS.length),
          c = ILHAS[i],
          m = 26,
          p = c.map((x, k) => x + sino(r) * [210, 130, 210][k]);
        segue(p, m, 17, 0, buf);
        for (let k = 0; k < m; k++) {
          for (let e = 0; e < 3; e++) dv[k * 3 + e] = buf[k * 3 + e] - c[e];
          U[k] = k / (m - 1);
          H[k] = 1.6 + U[k] * 2 + (f % 7) * 0.12;
        }
        T.fio(buf, U, H, m, fixo(areas.length + i), fixo(areas.length + i), 0, TIPO.longe, i % areas.length, (i + 1) % areas.length, r());
      }
    });
    // a esfera armilar da bandeira, no lugar da Constituição: meridianos, equador, trópicos, círculos polares e a eclíptica,
    // que é a faixa larga e inclinada
    abre('esfera', () => {
      const cume = nos.findIndex(n => n.cume);
      if (cume < 0) return;
      const m = 61,
        anel = (f, acaso) => {
          for (let i = 0; i < m; i++) {
            const p = f((i / (m - 1)) * TAU);
            for (let k = 0; k < 3; k++) buf[i * 3 + k] = dv[i * 3 + k] = p[k] * ESFERA;
            U[i] = i / (m - 1);
            H[i] = 0.1 + U[i] * 0.9;
          }
          T.fio(buf, U, H, m, cume, cume, 0, TIPO.esfera, 0, 0, acaso);
        },
        paralelo = (y, raioExtra) => w => {
          const q = Math.sqrt(1 - y * y) * (raioExtra || 1);
          return [Math.cos(w) * q, y, Math.sin(w) * q];
        },
        inclina = (p, a) => [p[0], p[1] * Math.cos(a) - p[2] * Math.sin(a), p[1] * Math.sin(a) + p[2] * Math.cos(a)],
        OBL = (23.4 * Math.PI) / 180;
      [0, 1, 2, 3].forEach(i => {
        const a = (i / 4) * Math.PI;
        anel(w => [Math.cos(w) * Math.cos(a), Math.sin(w), Math.cos(w) * Math.sin(a)], i % 2 ? 0.45 : 0.8);
      });
      [-0.028, 0.028].forEach(y => anel(paralelo(y), 1));
      [-0.4, 0.4].forEach(y => anel(paralelo(y), 0.6));
      [-0.917, 0.917].forEach(y => anel(paralelo(y), 0.6));
      [-0.1, -0.05, 0.05, 0.1].forEach((y, i) => anel(w => inclina(paralelo(y, 1.045)(w), OBL), i % 3 ? 0.55 : 1));
      // os traços da eclíptica, um por dia e meio
      for (let i = 0; i < 72; i++) {
        const w = (i / 72) * TAU,
          alto = i % 6 ? 0.05 : 0.1;
        [-alto, alto].forEach((y, k) => {
          const p = inclina(paralelo(y, 1.045)(w), OBL);
          for (let c = 0; c < 3; c++) buf[k * 3 + c] = dv[k * 3 + c] = p[c] * ESFERA;
          U[k] = 0.5;
          H[k] = 0.3 + (i / 72) * 0.9;
        });
        T.fio(buf, U, H, 2, cume, cume, 0, TIPO.esfera, 0, 0, i % 6 ? 0.4 : 0.9);
      }
    });
    return {dados: T.feito(), total: T.n, trocos: troco};
  }

  // Para o 2D: alguns fios do tecido, com um ponto em cada três
  function tecido2D(nos, areas, quantos) {
    const l = [];
    tecidoDe(nos, areas, quantos, (a, p, m, P) => {
      const f = [];
      for (let i = 0; i < m; i += 3) f.push([P[i * 3], P[i * 3 + 1], P[i * 3 + 2]]);
      l.push({area: areas[a], p: f});
    });
    return l;
  }

  window.AtlasRede = {dispoe: dispoe, prepara: prepara, tece: tece, tecido2D: tecido2D, dado: dado, VERTICE: VERTICE, ESCALA: ESCALA, HORA: HORA, ESFERA: ESFERA, TIPO: TIPO};
})();
