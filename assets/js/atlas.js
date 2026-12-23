/* Atlas dos direitos: grafo em canvas, sem bibliotecas. Dados em data/atlas.json. */
(function () {
  'use strict';
  var raiz = document.getElementById('atlas');
  var tela = document.getElementById('atlas-tela');
  var painel = document.getElementById('atlas-painel');
  var estado = document.getElementById('atlas-estado');
  var sub = document.getElementById('atlas-sub');
  var ctx = tela.getContext && tela.getContext('2d');
  var calmo = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var AREAS = { desemprego: ['Desemprego', '#5EEAD4'], doenca: ['Doença', '#7DD3FC'], parentalidade: ['Parentalidade', '#F9A8D4'],
    incapacidade: ['Incapacidade', '#C4B5FD'], carreira: ['Carreira e reforma', '#FCD34D'], protecao: ['Proteção social', '#A7F3D0'] };
  var TIPOS = { prestacao: 'Prestação', direito: 'Direito', requisito: 'Condição', situacao: 'Situação de vida', instituicao: 'Instituição', diploma: 'Diploma' };
  var RELACOES = { GIVES_ACCESS_TO: ['Pode dar acesso a', 'Pode resultar de'], REQUIRES: ['Exige', 'É condição de'], REGULATED_BY: ['Regulado por', 'Regula'],
    ADMINISTERED_BY: ['Gerido por', 'Gere'], RELATED_TO: ['Ligado a', 'Ligado a'], CAN_ACCUMULATE_WITH: ['Pode acumular com', 'Pode acumular com'],
    REPLACES: ['Substitui', 'Substituído por'], AMENDED_BY: ['Alterado por', 'Altera'] };
  var MARCADOR = '#CDEF6A';

  var dados, nos, ligacoes, porId = {};
  var modo = 'livre', filtro = null, janela = 30, sel = null, visiveis = null, pausado = calmo;
  var W = 0, H = 0, cam = { x: 0, y: 0, z: 1 }, alvo = { x: 0, y: 0, z: 1 }, yaw = 0, pitch = 0.12, t = 0, anterior = 0, pedido = 0;
  var poeira = [], brilhos = {};

  function el(tag, attrs, filhos) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { if (k === 'texto') e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); });
    (filhos || []).forEach(function (f) { if (f) e.appendChild(f); });
    return e;
  }
  function data(iso) { return iso.split('-').reverse().join('/'); }
  function acaso(seed) { return function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; }

  /* Disposição: molas entre nós ligados e repulsão entre todos. As zonas nascem das relações. */
  function dispor() {
    var r = acaso(7);
    nos.forEach(function (n) { n.x = r() * 600 - 300; n.y = r() * 600 - 300; n.z = r() * 300 - 150; n.vx = n.vy = n.vz = 0; n.fase = r() * 6.28; });
    for (var i = 0; i < 500; i++) {
      var k = 1 - i / 500;
      nos.forEach(function (a, ia) {
        for (var ib = ia + 1; ib < nos.length; ib++) {
          var b = nos[ib], dx = a.x - b.x, dy = a.y - b.y, dz = a.z - b.z, d2 = dx * dx + dy * dy + dz * dz + 40, f = 1500 / d2;
          a.vx += dx * f / 10; a.vy += dy * f / 10; a.vz += dz * f / 10; b.vx -= dx * f / 10; b.vy -= dy * f / 10; b.vz -= dz * f / 10;
        }
        a.vx -= a.x * 0.022; a.vy -= a.y * 0.022; a.vz -= a.z * 0.07;
      });
      ligacoes.forEach(function (l) {
        var a = porId[l.de], b = porId[l.para], dx = b.x - a.x, dy = b.y - a.y, dz = b.z - a.z, d = Math.sqrt(dx * dx + dy * dy + dz * dz) || 1;
        var f = (d - 85) / d * (l.tipo === 'ADMINISTERED_BY' ? 0.003 : 0.022);
        a.vx += dx * f; a.vy += dy * f; a.vz += dz * f; b.vx -= dx * f; b.vy -= dy * f; b.vz -= dz * f;
      });
      nos.forEach(function (n) {
        var v = Math.sqrt(n.vx * n.vx + n.vy * n.vy + n.vz * n.vz), lim = 14 * k + 0.5, s = v > lim ? lim / v : 1;
        n.x += n.vx * s; n.y += n.vy * s; n.z += n.vz * s; n.vx *= 0.5; n.vy *= 0.5; n.vz *= 0.5;
      });
    }
    for (var j = 0; j < 110; j++) poeira.push({ x: r(), y: r(), p: r() * 0.6 + 0.1, f: r() * 6.28 });
  }

  /* Ecrã estreito e alto: roda a disposição para usar a altura. */
  function orientar() {
    var mx = 0, my = 0;
    nos.forEach(function (n) { mx = Math.max(mx, Math.abs(n.x)); my = Math.max(my, Math.abs(n.y)); });
    if ((H > W) !== (my > mx)) nos.forEach(function (n) { var x = n.x; n.x = n.y; n.y = -x; });
  }
  function enquadrar(lista) {
    /* Enquadra o que se vê: a posição já com a perspetiva aplicada. */
    var cp = Math.cos(0.12), sp = Math.sin(0.12);
    var xs = lista.map(function (n) { return n.x * 900 / (900 + n.y * sp + n.z * cp); });
    var ys = lista.map(function (n) { return (n.y * cp - n.z * sp) * 900 / (900 + n.y * sp + n.z * cp); });
    var x0 = Math.min.apply(null, xs), x1 = Math.max.apply(null, xs), y0 = Math.min.apply(null, ys), y1 = Math.max.apply(null, ys);
    var largo = W >= 900, aberto = !painel.hidden, util = largo && aberto ? W - 384 : W, alto = !largo && aberto ? H * 0.42 - 110 : H - 250;
    var z = Math.max(0.22, Math.min(1.9, Math.min((util - 90) / (x1 - x0 + 20), Math.max(120, alto) / (y1 - y0 + 20))));
    alvo.z = z;
    alvo.x = (x0 + x1) / 2 + (largo && aberto ? 192 / z : 0);
    alvo.y = (y0 + y1) / 2 + (!largo && aberto ? (H / 2 - (H * 0.42 + 110) / 2) / z : (largo ? 0 : 10 / z));
  }

  function medir() {
    raiz.style.height = Math.max(480, window.innerHeight - (raiz.getBoundingClientRect().top + window.scrollY)) + 'px';
    var r = Math.min(window.devicePixelRatio || 1, 2);
    W = raiz.clientWidth; H = raiz.clientHeight; tela.width = W * r; tela.height = H * r; ctx.setTransform(r, 0, 0, r, 0, 0);
  }

  function projetar() {
    var cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch), cz = cam.z;
    nos.forEach(function (n) {
      var deriva = pausado ? 0 : 1;
      var x = n.x + Math.sin(t * 0.35 + n.fase) * 3 * deriva, y = n.y + Math.cos(t * 0.3 + n.fase) * 3 * deriva;
      var x1 = x * cy - n.z * sy, z1 = x * sy + n.z * cy, y1 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
      var p = 900 / (900 + z2);
      n.sx = W / 2 + (x1 * p - cam.x) * cz; n.sy = H / 2 + (y1 * p - cam.y) * cz; n.p = p; n.r = (3 + n.peso * 1.9) * p * Math.sqrt(cz);
    });
  }

  function brilho(cor) {
    if (brilhos[cor]) return brilhos[cor];
    var c = document.createElement('canvas'), g = c.getContext('2d'); c.width = c.height = 64;
    var grad = g.createRadialGradient(32, 32, 0, 32, 32, 32);
    grad.addColorStop(0, cor + 'aa'); grad.addColorStop(0.35, cor + '33'); grad.addColorStop(1, cor + '00');
    g.fillStyle = grad; g.fillRect(0, 0, 64, 64);
    return (brilhos[cor] = c);
  }

  function hoje() { return new Date().toLocaleDateString('sv-SE', { timeZone: 'Europe/Lisbon' }); }
  function noPeriodo(ev) { return !janela || (Date.parse(hoje()) - Date.parse(ev.data)) / 864e5 <= janela; }
  function eventos(estadoEv) { return dados.eventos.filter(function (ev) { return ev.estado === estadoEv && noPeriodo(ev); }); }

  function calcularVisiveis() {
    var s = {}, algum = false;
    function por(id) { s[id] = true; algum = true; }
    function vizinhos(id, documentadas) {
      return ligacoes.filter(function (l) { return (l.de === id || l.para === id) && (!documentadas || l.base === 'documentada'); })
        .map(function (l) { return l.de === id ? l.para : l.de; });
    }
    if (sel) { por(sel.id); vizinhos(sel.id).forEach(por); }
    else if (modo === 'area' && filtro) nos.forEach(function (n) { if (n.area === filtro) { por(n.id); vizinhos(n.id, true).forEach(por); } });
    else if (modo === 'situacao' && filtro) { por(filtro); vizinhos(filtro).forEach(function (id) { por(id); if (porId[id].tipo === 'prestacao') vizinhos(id, true).forEach(por); }); }
    else if (modo === 'alteracoes') eventos('confirmada').concat(eventos('por-publicar')).forEach(function (ev) { ev.nos.forEach(por); });
    visiveis = algum || modo === 'alteracoes' ? s : null;
  }

  function forma(n, x, y, r) {
    ctx.beginPath();
    var lados = { requisito: 4, instituicao: 4, diploma: 6 }[n.tipo];
    if (!lados) { ctx.arc(x, y, r, 0, 6.2832); return; }
    var inicio = n.tipo === 'instituicao' ? Math.PI / 4 : -Math.PI / 2;
    for (var i = 0; i < lados; i++) ctx[i ? 'lineTo' : 'moveTo'](x + Math.cos(inicio + i * 6.2832 / lados) * r * 1.2, y + Math.sin(inicio + i * 6.2832 / lados) * r * 1.2);
    ctx.closePath();
  }

  function desenhar() {
    ctx.clearRect(0, 0, W, H);
    projetar();
    ctx.fillStyle = '#9FD8CF';
    poeira.forEach(function (d) {
      ctx.globalAlpha = 0.12 + 0.12 * Math.sin(t * 0.5 + d.f);
      var x = ((d.x * W - cam.x * d.p * 0.3 - yaw * d.p * 160) % W + W) % W, y = ((d.y * H - cam.y * d.p * 0.3) % H + H) % H;
      ctx.fillRect(x, y, d.p * 3, d.p * 3);
    });

    var mudados = {}, ondas = {}, pendentes = {};
    eventos('confirmada').forEach(function (ev) { ev.nos.forEach(function (id) { mudados[id] = true; }); ev.arestas.forEach(function (id) { ondas[id] = true; }); });
    eventos('por-publicar').forEach(function (ev) { ev.nos.forEach(function (id) { pendentes[id] = true; }); });

    ligacoes.forEach(function (l, i) {
      var a = porId[l.de], b = porId[l.para], aceso = !visiveis || (visiveis[a.id] && visiveis[b.id]), doSel = sel && (a === sel || b === sel);
      var mx = (a.sx + b.sx) / 2 - (b.sy - a.sy) * 0.08, my = (a.sy + b.sy) / 2 + (b.sx - a.sx) * 0.08;
      var doc = l.base === 'documentada', onda = ondas[l.id];
      ctx.globalAlpha = (aceso ? (doSel ? 0.9 : doc ? 0.38 : 0.2) : 0.04) * Math.min(1, (a.p + b.p) / 2);
      ctx.strokeStyle = onda ? MARCADOR : AREAS[a.area][1];
      ctx.lineWidth = doSel || onda ? 1.8 : doc ? 1.1 : 0.8;
      ctx.setLineDash(doc ? [] : [3, 5]);
      ctx.beginPath(); ctx.moveTo(a.sx, a.sy); ctx.quadraticCurveTo(mx, my, b.sx, b.sy); ctx.stroke();
      if (!aceso || pausado || (!onda && !doc && !doSel)) return;
      /* Numa alteração, a luz parte do diploma ou da prestação que a origina. */
      var u = (t * (onda ? 0.45 : 0.09) + i * 0.137) % 1;
      if (onda && l.tipo === 'AMENDED_BY') u = 1 - u;
      var px = (1 - u) * (1 - u) * a.sx + 2 * (1 - u) * u * mx + u * u * b.sx, py = (1 - u) * (1 - u) * a.sy + 2 * (1 - u) * u * my + u * u * b.sy;
      var tam = onda ? 16 : 9;
      ctx.globalAlpha = onda ? 1 : 0.7;
      ctx.drawImage(brilho(onda ? MARCADOR : AREAS[a.area][1]), px - tam / 2, py - tam / 2, tam, tam);
    });
    ctx.setLineDash([]);

    var ordem = nos.slice().sort(function (a, b) { return a.p - b.p; });
    ordem.forEach(function (n) {
      var aceso = !visiveis || visiveis[n.id], cor = n.estado === 'historico' ? '#8A9C99' : AREAS[n.area][1];
      var pulso = pausado ? 1 : 1 + Math.sin(t * 1.1 + n.fase) * 0.07, r = n.r * pulso, halo = r * (n.tipo === 'situacao' ? 6 : 4.2);
      ctx.globalAlpha = aceso ? Math.min(1, n.p) : 0.12;
      ctx.drawImage(brilho(cor), n.sx - halo, n.sy - halo, halo * 2, halo * 2);
      forma(n, n.sx, n.sy, r);
      ctx.lineWidth = 2; ctx.strokeStyle = cor; ctx.fillStyle = cor;
      if (n.tipo === 'situacao' || n.tipo === 'diploma') { ctx.fillStyle = '#062522'; ctx.fill(); ctx.stroke(); } else ctx.fill();
      if (n.tipo === 'situacao') { ctx.beginPath(); ctx.arc(n.sx, n.sy, r * 0.45, 0, 6.2832); ctx.fillStyle = cor; ctx.fill(); }
      if (mudados[n.id]) {
        var f = pausado ? 0.35 : (t * 0.35 + n.fase) % 1;
        ctx.strokeStyle = MARCADOR; ctx.lineWidth = 2; ctx.globalAlpha = aceso ? 1 : 0.3;
        ctx.beginPath(); ctx.arc(n.sx, n.sy, r + 4, 0, 6.2832); ctx.stroke();
        ctx.globalAlpha *= 1 - f; ctx.beginPath(); ctx.arc(n.sx, n.sy, r + 4 + f * 26, 0, 6.2832); ctx.stroke();
      }
      if (pendentes[n.id]) {
        ctx.setLineDash([3, 4]); ctx.strokeStyle = '#EAF3F1'; ctx.lineWidth = 1.4; ctx.globalAlpha = aceso ? 0.9 : 0.25;
        ctx.beginPath(); ctx.arc(n.sx, n.sy, r + 8, 0, 6.2832); ctx.stroke(); ctx.setLineDash([]);
      }
      if (n === sel) { ctx.globalAlpha = 1; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(n.sx, n.sy, r + 6, 0, 6.2832); ctx.stroke(); }
    });
    rotulos(ordem);
  }

  /* Nomes por ordem de importância; um nome que tape outro não aparece até haver espaço. */
  function rotulos(ordem) {
    var ocupado = [];
    function livre(x, y, w, h) {
      if (ocupado.some(function (o) { return x < o[0] + o[2] && x + w > o[0] && y < o[1] + o[3] && y + h > o[1]; })) return false;
      ocupado.push([x, y, w, h]); return true;
    }
    ctx.textAlign = 'center'; ctx.textBaseline = 'top'; ctx.lineJoin = 'round';
    function escrever(texto, x, y, fonte, cor, alfa, forcar) {
      ctx.font = fonte;
      var w = ctx.measureText(texto).width, tam = parseInt(fonte.match(/(\d+)px/)[1], 10);
      x = Math.max(w / 2 + 4, Math.min(W - w / 2 - 4, x));
      if (!livre(x - w / 2 - 3, y - 1, w + 6, tam + 4) && !forcar) return;
      ctx.globalAlpha = alfa; ctx.lineWidth = 3; ctx.strokeStyle = 'rgba(4,26,24,.85)'; ctx.strokeText(texto, x, y); ctx.fillStyle = cor; ctx.fillText(texto, x, y);
    }
    ordem.slice().sort(function (a, b) { return (b === sel) - (a === sel) || b.peso - a.peso || b.p - a.p; }).forEach(function (n) {
      if (visiveis && !visiveis[n.id]) return;
      if (n.sx < 0 || n.sx > W || n.sy < 0 || n.sy > H) return;
      if (!visiveis && n.peso * cam.z < 2) return;
      escrever(n.nome, n.sx, n.sy + n.r + 5, (n.peso >= 4 ? '700 13px' : '500 12px') + ' system-ui, sans-serif', '#fff', Math.min(1, n.p), n === sel);
    });
    if (visiveis) return;
    Object.keys(AREAS).forEach(function (a) {
      var m = nos.filter(function (n) { return n.area === a; });
      var x = m.reduce(function (s, n) { return s + n.sx; }, 0) / m.length, y = m.reduce(function (s, n) { return s + n.sy; }, 0) / m.length;
      escrever(AREAS[a][0].toUpperCase(), x, y - 26, '800 11px system-ui, sans-serif', AREAS[a][1], 0.8);
    });
  }

  function quadro(agora) {
    pedido = 0;
    var dt = Math.min(0.05, (agora - anterior) / 1000 || 0); anterior = agora;
    if (!pausado) { t += dt; yaw = Math.sin(t * 0.09) * 0.16; }
    var v = calmo ? 1 : 0.09;
    cam.x += (alvo.x - cam.x) * v; cam.y += (alvo.y - cam.y) * v; cam.z += (alvo.z - cam.z) * v;
    desenhar();
    var aMover = Math.abs(alvo.x - cam.x) + Math.abs(alvo.y - cam.y) > 0.3 || Math.abs(alvo.z - cam.z) > 0.002;
    if (!document.hidden && (!pausado || aMover)) pintar();
  }
  function pintar() { if (ctx && !pedido) pedido = requestAnimationFrame(quadro); }

  /* ---------- painel ---------- */
  function botaoNo(n, meta) {
    var b = el('button', { type: 'button', 'class': 'atlas-no', 'data-no': n.id }, [el('span', { texto: n.nome }), el('span', { 'class': 'atlas-meta', texto: meta || TIPOS[n.tipo] })]);
    b.addEventListener('click', function () { escolher(n, true); });
    return b;
  }
  function blocoEvento(ev) {
    var quando = ev.estado === 'confirmada' ? 'Publicado a ' + data(ev.data) + (ev.efeitos ? '. Produz efeitos a ' + data(ev.efeitos) + '.' : '.')
      : 'Promulgado a ' + data(ev.data) + '. Por publicar em Diário da República: ainda não está em vigor.';
    var nomes = ev.nos.map(function (id) { return porId[id].nome; }).join(', ');
    return el('div', { 'class': 'atlas-mudanca ' + ev.estado }, [
      el('p', {}, [el('strong', { texto: ev.titulo })]), el('p', { 'class': 'atlas-meta', texto: quando }), el('p', { texto: ev.resumo }),
      ev.antes ? el('p', { texto: 'Antes: ' + ev.antes }) : null,
      el('p', { 'class': 'atlas-meta', texto: 'Fonte: ' + ev.fonte + '. Abrange neste mapa: ' + nomes + '.' }),
      el('p', {}, [el('a', { href: '/' + ev.pagina, texto: 'Ver no guia' })])]);
  }
  function abrir(filhos) {
    var fechar = el('button', { type: 'button', 'class': 'atlas-fechar', 'aria-label': 'Fechar e voltar ao mapa', texto: '✕' });
    fechar.addEventListener('click', limpar);
    painel.replaceChildren.apply(painel, [fechar].concat(filhos.filter(Boolean)));
    painel.hidden = false; painel.scrollTop = 0;
  }
  function mostrarNo(n) {
    var rel = ligacoes.filter(function (l) { return l.de === n.id || l.para === n.id; });
    var itens = rel.map(function (l) {
      var sai = l.de === n.id, outro = porId[sai ? l.para : l.de];
      var meta = RELACOES[l.tipo][sai ? 0 : 1] + ' · ' + (l.base === 'documentada'
        ? l.fonte + (l.artigo ? ', art. ' + l.artigo : '')
        : l.tipo === 'RELATED_TO' ? 'ligação de tema, sem efeito legal' : 'sem diploma citado neste mapa') + (l.nota ? '. ' + l.nota : '');
      return el('li', {}, [botaoNo(outro, meta)]);
    });
    var evs = dados.eventos.filter(function (ev) { return ev.nos.indexOf(n.id) >= 0; });
    abrir([
      el('h2', { tabindex: '-1', texto: n.nome }),
      el('p', { 'class': 'atlas-meta', texto: TIPOS[n.tipo] + ' · ' + AREAS[n.area][0] + (n.estado === 'historico' ? ' · Histórico, já não está em vigor' : '') }),
      el('p', { texto: n.desc }),
      n.verificado ? el('p', { 'class': 'atlas-meta', texto: 'Ligações conferidas com o guia verificado a ' + n.verificado + '.' }) : null,
      n.pagina ? el('p', {}, [el('a', { href: '/' + n.pagina, texto: 'Ler o guia e ver as fontes' })]) : null,
      el('p', {}, [el('a', { href: n.tipo === 'instituicao' ? 'https://www.seg-social.pt' : 'https://diariodarepublica.pt', target: '_blank', rel: 'noopener',
        texto: n.tipo === 'instituicao' ? 'Portal da Segurança Social' : 'Diário da República' })]),
      evs.length ? el('h3', { texto: 'Alterações' }) : null
    ].concat(evs.map(blocoEvento), [el('h3', { texto: 'Relações (' + rel.length + ')' }), el('ul', {}, itens)]));
  }
  function mostrarAlteracoes() {
    var c = eventos('confirmada'), p = eventos('por-publicar');
    abrir([el('h2', { tabindex: '-1', texto: 'Alterações' }),
      c.length + p.length ? null : el('p', { texto: 'Este mapa não regista alterações neste período.' }),
      c.length ? el('h3', { texto: 'Publicadas' }) : null].concat(c.map(blocoEvento), [p.length ? el('h3', { texto: 'Ainda por publicar' }) : null], p.map(blocoEvento)));
  }
  function mostrarLista() {
    var filhos = [el('h2', { tabindex: '-1', texto: 'Tudo o que está no mapa' })];
    Object.keys(AREAS).forEach(function (a) {
      filhos.push(el('h3', { texto: AREAS[a][0] }), el('ul', {}, nos.filter(function (n) { return n.area === a; }).map(function (n) { return el('li', {}, [botaoNo(n)]); })));
    });
    abrir(filhos);
  }

  function escolher(n, foco) {
    sel = n; atualizar(); mostrarNo(n);
    if (ctx) enquadrar([n].concat(nos.filter(function (m) { return visiveis[m.id]; })));
    if (foco) painel.querySelector('h2').focus({ preventScroll: true });
    history.replaceState(null, '', '#' + n.id);
    pintar();
  }
  function limpar() {
    sel = null; painel.hidden = true; history.replaceState(null, '', location.pathname);
    atualizar(); if (ctx) enquadrar(visiveis && Object.keys(visiveis).length ? nos.filter(function (n) { return visiveis[n.id]; }) : nos); pintar();
  }

  function atualizar() {
    calcularVisiveis();
    var c = eventos('confirmada').length, p = eventos('por-publicar').length;
    var periodo = janela === 0 ? 'no histórico deste mapa' : janela === 365 ? 'nos últimos 12 meses' : 'nos últimos ' + janela + ' dias';
    estado.textContent = (c ? c + (c === 1 ? ' alteração publicada ' : ' alterações publicadas ') : 'Sem alterações publicadas ') + periodo
      + (p ? ' · ' + p + ' por publicar' : '') + '.';
    pintar();
  }

  function mudarModo(m) {
    modo = m; filtro = null; sel = null; painel.hidden = true;
    document.querySelectorAll('[data-modo]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.modo === m)); });
    var opcoes = m === 'area' ? Object.keys(AREAS).map(function (a) { return [a, AREAS[a][0]]; })
      : m === 'situacao' ? nos.filter(function (n) { return n.tipo === 'situacao'; }).map(function (n) { return [n.id, n.nome]; }) : [];
    sub.replaceChildren.apply(sub, opcoes.map(function (o) {
      var b = el('button', { type: 'button', 'data-filtro': o[0], 'aria-pressed': 'false', texto: o[1] });
      b.addEventListener('click', function () {
        filtro = o[0]; sel = null; painel.hidden = true;
        sub.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        atualizar();
        if (ctx) enquadrar(nos.filter(function (n) { return visiveis[n.id]; }));
        if (!ctx) mostrarLista();
      });
      return b;
    }));
    sub.hidden = !opcoes.length;
    atualizar();
    if (m === 'alteracoes') mostrarAlteracoes();
    if (ctx) enquadrar(m === 'alteracoes' && Object.keys(visiveis).length ? nos.filter(function (n) { return visiveis[n.id]; }) : nos);
  }

  /* ---------- gestos e teclado ---------- */
  function gestos() {
    var dedos = new Map(), andou = 0, dist = 0;
    function zoom(f) { alvo.z = Math.max(0.3, Math.min(4, alvo.z * f)); pintar(); }
    tela.addEventListener('pointerdown', function (e) { tela.setPointerCapture(e.pointerId); dedos.set(e.pointerId, [e.clientX, e.clientY]); if (dedos.size === 1) andou = 0; dist = 0; });
    tela.addEventListener('pointermove', function (e) {
      var antes = dedos.get(e.pointerId); if (!antes) return;
      var dx = e.clientX - antes[0], dy = e.clientY - antes[1]; dedos.set(e.pointerId, [e.clientX, e.clientY]); andou += Math.abs(dx) + Math.abs(dy);
      if (dedos.size === 2) {
        var p = Array.from(dedos.values()), d = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]);
        if (dist) { zoom(d / dist); cam.z = alvo.z; }
        dist = d; andou += 20;
      } else { alvo.x -= dx / cam.z; alvo.y -= dy / cam.z; cam.x = alvo.x; cam.y = alvo.y; }
      pintar();
    });
    function largar(e) {
      if (!dedos.delete(e.pointerId) || e.type === 'pointercancel' || andou > 8 || dedos.size) return;
      var r = tela.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, melhor = null, min = 26;
      nos.forEach(function (n) { var d = Math.hypot(n.sx - x, n.sy - y) - n.r; if (d < min) { min = d; melhor = n; } });
      if (melhor) escolher(melhor); else if (sel) limpar();
    }
    tela.addEventListener('pointerup', largar); tela.addEventListener('pointercancel', largar);
    tela.addEventListener('wheel', function (e) { e.preventDefault(); zoom(e.deltaY < 0 ? 1.12 : 0.89); }, { passive: false });
    tela.addEventListener('keydown', function (e) {
      var passo = 40 / cam.z;
      if (e.key === '+' || e.key === '=') zoom(1.2); else if (e.key === '-') zoom(0.83);
      else if (e.key === 'ArrowLeft') alvo.x -= passo; else if (e.key === 'ArrowRight') alvo.x += passo;
      else if (e.key === 'ArrowUp') alvo.y -= passo; else if (e.key === 'ArrowDown') alvo.y += passo;
      else return;
      e.preventDefault(); pintar();
    });
  }

  function ligarControlos() {
    document.querySelectorAll('[data-modo]').forEach(function (b) { b.addEventListener('click', function () { mudarModo(b.dataset.modo); }); });
    document.querySelectorAll('[data-janela]').forEach(function (b) {
      b.addEventListener('click', function () {
        janela = Number(b.dataset.janela);
        document.querySelectorAll('[data-janela]').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); });
        atualizar(); if (modo === 'alteracoes') { sel = null; mostrarAlteracoes(); calcularVisiveis(); if (ctx) enquadrar(Object.keys(visiveis).length ? nos.filter(function (n) { return visiveis[n.id]; }) : nos); }
      });
    });
    var pausa = document.getElementById('atlas-pausa');
    function rotulo() { pausa.textContent = pausado ? '▶ Animar' : '⏸ Parar'; }
    pausa.addEventListener('click', function () { pausado = !pausado; rotulo(); anterior = performance.now(); pintar(); });
    rotulo();
    document.getElementById('atlas-lista').addEventListener('click', function () { sel = null; atualizar(); mostrarLista(); painel.querySelector('h2').focus(); });
    var campo = document.getElementById('atlas-pesquisa'), res = document.getElementById('atlas-resultados');
    function simples(s) { return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
    campo.addEventListener('input', function () {
      var q = simples(campo.value.trim());
      var achados = q.length < 2 ? [] : nos.filter(function (n) { return simples(n.nome + ' ' + n.desc).indexOf(q) >= 0; }).slice(0, 8);
      res.replaceChildren.apply(res, achados.map(function (n) { var b = botaoNo(n); b.addEventListener('click', function () { res.hidden = true; campo.value = ''; }); return b; }));
      if (q.length >= 2 && !achados.length) res.replaceChildren(el('p', { 'class': 'atlas-no', texto: 'Sem resultados neste mapa.' }));
      res.hidden = q.length < 2;
    });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { res.hidden = true; if (!painel.hidden) limpar(); } });
    document.addEventListener('visibilitychange', function () { anterior = performance.now(); pintar(); });
  }

  fetch('/data/atlas.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
    dados = d; nos = d.nos; ligacoes = d.ligacoes;
    nos.forEach(function (n) { porId[n.id] = n; });
    ligarControlos();
    if (ctx) {
      medir(); dispor(); orientar(); enquadrar(nos); cam.x = alvo.x; cam.y = alvo.y; cam.z = calmo ? alvo.z : alvo.z * 0.55; gestos();
      window.addEventListener('resize', function () { medir(); pintar(); });
    }
    atualizar();
    if (!ctx) mostrarLista();
    var inicial = porId[location.hash.slice(1)];
    if (inicial) escolher(inicial);
    raiz.setAttribute('data-pronto', '1');
  }).catch(function () { estado.textContent = 'Não foi possível carregar o mapa. Tenta recarregar a página.'; });
})();
