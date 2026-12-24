/* Atlas dos direitos: a cena em WebGL2. Desenha o que atlas-rede.js teceu: milhares de fios de luz, as células dos nós, a
   esfera armilar no centro e a poeira, com profundidade de campo como numa lente. Só desenha: os lugares, o que está aceso
   e a câmara vêm de atlas.js, a cada imagem. Sem WebGL2, ou sem placa gráfica, devolve null e atlas.js desenha em 2D. */
(function () {
  'use strict';
  const REDE = window.AtlasRede,
    CELULA = 16, // números por célula: lugar(3) raio | cor(3) tipo | cor da alteração(3) calor | vida fase escolhida reserva
    COMETA = 15, // números por cometa: A(3) B(3) meio(3) | cor(3) força | avanço cauda
    AREAS = 6,
    PASSOS = 26, // troços de cada cometa
    EIXO = 32; // pontos guardados da linha do meio de cada ligação

  // ---------------------------------------------------------------- shaders
  const COMUM = `#version 300 es
precision highp float;
precision highp sampler2D;
uniform vec4 uRot;   // cos e sen do rumo, cos e sen da inclinação
uniform vec4 uLen;   // distância focal, distância da câmara, centro do palco
uniform vec4 uTela;  // largura, altura, píxeis por ponto, relógio em segundos
uniform vec3 uCam;
uniform vec4 uModo;  // cos e sen da volta do mapa (deitado ou ao alto), 0 em relevo e 1 em plano, amplitude do movimento
uniform vec4 uFoco;  // distância focada, abertura, entrada (segundos desde que a rede começou a nascer), -
const float TAU = 6.2831853;
float quad(float x) { return x * x; }
// Escrita por extenso para dar o mesmo em todas as placas: smoothstep() com os limites trocados não tem resultado definido
float passa(float a, float b, float x) { float t = clamp((x - a) / (b - a), 0., 1.); return t * t * (3. - 2. * t); }
float sorte(uint n, uint k) {
  n = (n ^ 61u) ^ (n >> 16); n += k * 374761393u; n = (n ^ (n >> 13)) * 1274126177u; n ^= n >> 16;
  return float(n & 0xffffffu) / 16777215.;
}
`;
  const LENTE = `
vec3 vive(vec3 p) { // a rede respira toda junta: é o mesmo movimento de atlas.js
  float T = uTela.w; vec3 q = p * .0062;
  return p + uModo.w * vec3(sin(q.y * 1.7 + T * .31) + sin(q.z * 2.3 - T * .23 + 1.7), sin(q.z * 1.9 + T * .27 + .6) + sin(q.x * 2.1 + T * .19 + 4.1),
    sin(q.x * 1.6 - T * .25 + 2.2) + sin(q.y * 2.2 + T * .21 + .9));
}
vec3 volta(vec3 p) { return vec3(p.x * uModo.x - p.y * uModo.y, p.x * uModo.y + p.y * uModo.x, p.z * (1. - uModo.z)); }
vec3 olho(vec3 p) { // no referencial da câmara: direita, cima e distância
  p -= uCam;
  float X = p.x * uRot.x - p.z * uRot.y, Z = p.x * uRot.y + p.z * uRot.x;
  return vec3(X, p.y * uRot.z - Z * uRot.w, uLen.y - (p.y * uRot.w + Z * uRot.z));
}
vec2 ecra(vec3 e) { float s = uLen.x / max(e.z, 30.); return vec2(uLen.z + e.x * s, uLen.w - e.y * s); } // em pontos
vec4 corta(vec2 t) { return vec4(t.x / uTela.x * 2. - 1., 1. - t.y / uTela.y * 2., 0., 1.); }
float desfoca(float w) { return min(uFoco.y * abs(1. - uFoco.x / max(w, 30.)), uFoco.y * 3.2); } // raio da mancha, em pontos
float nevoa(float w) { return exp(-max(0., w - uLen.y + 120.) * .00115) * passa(70., 300., w); }
vec3 vira(vec3 v, vec4 g) { return v * g.w + cross(g.xyz, v) + g.xyz * dot(g.xyz, v) / max(1. + g.w, .15); } // com a ligação, quando os nós mudam de sítio
`;
  const RUIDO = `
uniform sampler2D uRuido;
float n2(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return textureLod(uRuido, (i + f + .5) / 256., 0.).r; }
float n3(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
  vec2 r = textureLod(uRuido, (i.xy + vec2(37., 239.) * i.z + f.xy + .5) / 256., 0.).yx;
  return mix(r.x, r.y, f.z);
}
`;
  const TELA_CHEIA = `out vec2 vP;
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); vP = p; gl_Position = vec4(p * 2. - 1., 0., 1.); }`;

  // O fundo: tinta verde quase preta, com a luz do centro e manchas muito largas
  const FUNDO = `${RUIDO}
uniform vec4 uCentro; // onde está o centro da rede no ecrã, em pontos, e a força da luz
in vec2 vP; out vec4 o;
void main() {
  vec2 t = vec2(vP.x * uTela.x, (1. - vP.y) * uTela.y), q = (t - uCentro.xy) / uCentro.z;
  float d = length(q), T = uTela.w * .012;
  vec2 m = t / uCentro.z * 1.5 + vec2(uRot.y, uRot.w) * 1.4;
  float a = n2(m * 1.1 + T) * .6 + n2(m * 2.6 - T + 9.) * .4, b = n2(m * .8 + 31. + a * 1.6 - T);
  vec3 cor = vec3(.0030, .0150, .0138);
  cor += vec3(.006, .056, .049) * exp(-d * d * 1.7) * (.5 + .9 * a) * uCentro.w;
  cor += vec3(.004, .030, .030) * quad(passa(.42, .86, b)) * (.55 + .45 * exp(-d));
  cor += vec3(.014, .026, .006) * quad(passa(.58, .95, a * .5 + b * .5)) * .7;
  o = vec4(cor, 1.);
}`;

  const FIO_V = `${LENTE}
layout(location = 0) in vec3 aO; layout(location = 1) in float aU; layout(location = 2) in vec4 aT; layout(location = 3) in uvec4 aI; layout(location = 4) in vec4 aX;
uniform sampler2D uNos, uLig;
uniform vec3 uCor[${AREAS}];
out vec3 vC; out vec4 vA, vB; flat out vec4 vL, vF;
// vA: lado, avanço, meia largura (píxeis), píxeis por unidade de avanço | vB: alfa, nascido, desfocado, -
// vL: antes, depois, avanço da onda, sentido | vF: tipo, acaso, comprimento, fase da ligação
void main() {
  int tipo = int(aI.w), i = int(aI.z);
  vec4 A = texelFetch(uNos, ivec2(int(aI.x), 0), 0), B = texelFetch(uNos, ivec2(int(aI.y), 0), 0);
  float u = aU, K = uTela.z, T = uTela.w;
  vec3 o = aO * ${REDE.ESCALA.toFixed(1)}, t = aT.xyz, cA = uCor[int(aX.x * 255. + .5)], cB = uCor[int(aX.y * 255. + .5)];
  vec4 l = texelFetch(uLig, ivec2(i, 0), 0), k = texelFetch(uLig, ivec2(i, 1), 0);
  if (tipo <= ${REDE.TIPO.tema}) { vec4 g = texelFetch(uLig, ivec2(i, 2), 0); o = vira(o, g) * k.x; t = vira(t, g); } // encurtada, enrola menos os fios
  if (tipo == ${REDE.TIPO.esfera}) { // a esfera roda inteira sobre o seu eixo inclinado, sempre ao alto
    float g = T * .13, c = cos(g), s = sin(g); mat3 r = mat3(c, 0., -s, 0., 1., 0., s, 0., c);
    r = mat3(.927, .375, 0., -.375, .927, 0., 0., 0., 1.) * mat3(1., 0., 0., 0., .940, .342, 0., -.342, .940) * r;
    r = mat3(uModo.x, -uModo.y, 0., uModo.y, uModo.x, 0., 0., 0., 1.) * r;
    o = r * o; t = r * t;
  }
  vec3 p = volta(vive(mix(A.xyz, B.xyz, u) + o)), e = olho(p), f = olho(p + volta(t) * 2.);
  vec2 a = ecra(e), b = ecra(f), d = b - a;
  float porUnidade = length(d) * .5; d = porUnidade > 1e-4 ? d / (porUnidade * 2.) : vec2(1., 0.);
  float w = e.z, s = uLen.x / max(w, 30.);

  float larg, alfa; vec3 c;
  vL = vec4(1., 1., 9., 1.); vF = vec4(float(tipo), aX.z, 1., 0.);
  if (tipo <= ${REDE.TIPO.tema}) {
    vL = l; vF.z = k.y; vF.w = fract(float(i) * .618034);
    c = mix(cA, cB, passa(.12, .88, u));
    float v = fract(aX.z * 91.7);
    if (tipo == 0) { larg = .30 + .34 * v * v; alfa = .10 + .34 * v * v; c = mix(c, vec3(.10, .74, .58), .42 * fract(aX.z * 37.3)); }
    else { larg = .80 + .45 * v; alfa = .26 + .40 * v; c = mix(c, vec3(.45, .92, .80), .30); }
  } else if (tipo == ${REDE.TIPO.ramo}) { larg = mix(1.15, .16, sqrt(u)); alfa = .34 * pow(1. - u, 1.1) * A.w; c = mix(cA, vec3(.10, .62, .54), u * .8); }
  else if (tipo == ${REDE.TIPO.tecido}) { larg = .34; alfa = .155 * sin(u * 3.1416) * A.w; c = mix(cA, vec3(.04, .52, .46), .58); }
  else if (tipo == ${REDE.TIPO.longe}) { larg = .8; alfa = .30 * sin(u * 3.1416); c = mix(cA, vec3(.03, .42, .38), .80); }
  else { larg = .55 + .45 * aX.z; alfa = 1.5 * aX.z * (.30 + .70 * passa(100., -100., w - olho(volta(vive(A.xyz))).z)) * min(A.w * A.w, 1.25); c = vec3(.70, 1., .88); }

  float h = aX.w * ${REDE.HORA.toFixed(1)}, nasceu = passa(h, h + .30, uFoco.z), ponta = exp(-abs(uFoco.z - h - .1) * 7.) * step(uFoco.z, 7.);
  float mancha = desfoca(w) * K, fino = larg * s * K, meia = max(tipo == 1 ? 1.05 : .62, fino), total = sqrt(meia * meia + mancha * mancha);
  alfa *= mix(1., min(1., fino / meia), .55) * pow(meia / total, .86) * nevoa(w);
  vC = c * (1. + ponta * 2.2); vB = vec4(alfa, nasceu, mancha / total, 0.);
  vA = vec4(aT.w, u, total, porUnidade * K * vF.z);
  // o que não se vê fica sem largura, no seu lugar: posto fora do ecrã, puxava com ele um risco
  gl_Position = corta(a + vec2(-d.y, d.x) * aT.w * (alfa * nasceu < .0012 || w < 60. ? 0. : total * 1.5 + .5) / K);
}`;
  const FIO_F = `
in vec3 vC; in vec4 vA, vB; flat in vec4 vL, vF; out vec4 o;
void main() {
  float x = vA.x * 1.5, u = vA.y, T = uTela.w, i = exp(-x * x * 2.2), luz = 1.; vec3 c = vC;
  if (vF.x < 1.5) {
    float ao = vL.w > 0. ? u : 1. - u, passou = passa(ao - .02, ao + .06, vL.z), frente = exp(-abs(vL.z - ao) * 13.) * step(vL.z, 1.6);
    luz = mix(vL.x, vL.y, passou);
    if (vF.x < .5) { // lei citada: fio contínuo. De vez em quando, um impulso atravessa o feixe, das leis para as pessoas
      float n = max(1., floor(vF.z / 340.)), q = fract(u * n - T * (30. / vF.z) * n + vF.w + vF.y * .07) - .5;
      luz *= .82 + 1.25 * exp(-q * q * 90.);
    } else { // só junta temas: grãos soltos
      float n = floor(vF.z / 8.5), g = fract(u * n - T * .32 + vF.y) - .5, y = g / n * vA.w;
      i = exp(-(y * y + x * x * vA.z * vA.z) / (vA.z * vA.z) * 1.9);
    }
    luz += frente * (1.2 + luz * 1.4); c = mix(c, vec3(1.), frente * .4);
  }
  o = vec4(c * (i * luz * vB.x * vB.y), 0.);
}`;

  const PO_V = `${LENTE}
uniform vec3 uCor[${AREAS}];
out vec4 vC; flat out vec2 vR;
void main() {
  uint i = uint(gl_VertexID);
  float a = sorte(i, 1u) * TAU, y = sorte(i, 2u) * 2. - 1., r = pow(sorte(i, 3u), .62), b = sorte(i, 4u), g = sorte(i, 5u), T = uTela.w;
  vec3 p = vec3(cos(a) * r * 1050., y * 560. * (.45 + .55 * sorte(i, 6u)), sin(a) * r * 900.);
  p += vec3(sin(T * .05 + b * 40.), sin(T * .041 + g * 40.), cos(T * .045 + b * 23.)) * 26. * step(1e-3, uModo.w);
  vec3 e = olho(volta(vive(p))); float w = e.z, s = uLen.x / max(w, 30.), K = uTela.z;
  float base = (.55 + 1.15 * b * b * b) * s * K, m = desfoca(w) * K, tam = sqrt(quad(max(base, .7)) + m * m);
  gl_Position = w < 90. ? vec4(2., 2., 2., 1.) : corta(ecra(e));
  gl_PointSize = min(tam * 2.6 + 1., 120.);
  float brilho = .7 + .3 * sin(T * (.4 + 1.3 * g) + b * 60.);
  vC = vec4(mix(uCor[int(i % ${AREAS}u)], vec3(.45, .95, .82), .62), (.22 + .9 * b * b) * quad(max(base, .7) / tam) * nevoa(w) * brilho * passa(.4 + b * 2., 1.6 + b * 2., uFoco.z));
  vR = vec2(m / tam, gl_PointSize);
}`;
  const PO_F = `in vec4 vC; flat in vec2 vR; out vec4 o;
void main() { // focado é um ponto; desfocado é um disco, como numa fotografia
  float d = length(gl_PointCoord - .5) * 2., disco = passa(1., .82, d) * (.55 + .45 * passa(.3, .86, d)) * .62, ponto = exp(-d * d * 4.);
  o = vec4(vC.rgb * vC.a * mix(ponto, disco, passa(.72, .96, vR.x)), 0.);
}`;

  // Partículas: pontos de luz que correm pelos feixes com lei citada, sempre das leis para as pessoas
  const GRAO_V = `${LENTE}
layout(location = 0) in vec4 aL; layout(location = 1) in vec4 aX; // ligação, nó de partida, nó de chegada, acaso | cores, desvio, velocidade
uniform sampler2D uNos, uLig, uEixo;
uniform vec3 uCor[${AREAS}];
out vec4 vC;
void main() {
  int i = int(aL.x + .5); float T = uTela.w, K = uTela.z;
  vec4 A = texelFetch(uNos, ivec2(int(aL.y + .5), 0), 0), B = texelFetch(uNos, ivec2(int(aL.z + .5), 0), 0);
  vec4 l = texelFetch(uLig, ivec2(i, 0), 0), k = texelFetch(uLig, ivec2(i, 1), 0);
  float giro = T * aX.w / k.y + aL.w * 7., u = fract(giro), b = u * ${(EIXO - 1).toFixed(1)}; int j = int(min(b, ${(EIXO - 2).toFixed(1)}));
  vec3 o = mix(texelFetch(uEixo, ivec2(j, i), 0).xyz, texelFetch(uEixo, ivec2(j + 1, i), 0).xyz, b - float(j));
  uint s = uint(i * 97) + uint(aL.w * 9973.) + uint(int(floor(giro)) + 4096); // em cada volta segue por outro fio
  o += (vec3(sorte(s, 1u), sorte(s, 2u), sorte(s, 3u)) - .5) * aX.z * pow(sin(3.1416 * u), 1.35);
  vec3 e = olho(volta(vive(mix(A.xyz, B.xyz, u) + vira(o, texelFetch(uLig, ivec2(i, 2), 0)) * k.x)));
  float w = e.z, z = uLen.x / max(w, 30.), ao = l.w > 0. ? u : 1. - u, luz = mix(l.x, l.y, passa(ao - .02, ao + .06, l.z));
  float base = (.85 + .95 * aL.w * aL.w) * z * K * (.75 + .25 * min(luz, 3.)), m = desfoca(w) * K, tam = sqrt(quad(max(base, .8)) + m * m);
  gl_Position = w < 90. ? vec4(2., 2., 2., 1.) : corta(ecra(e));
  gl_PointSize = min(tam * 3.4 + 1., 90.);
  float brilho = min(luz, 3.4) * quad(max(base, .8) / tam) * nevoa(w) * passa(0., .09, u) * passa(1., .91, u) * passa(3.4, 5., uFoco.z);
  vC = vec4(mix(mix(uCor[int(aX.x)], uCor[int(aX.y)], u), vec3(1.), .5), brilho * 1.5);
}`;
  const GRAO_F = `in vec4 vC; out vec4 o;
void main() { float d = length(gl_PointCoord - .5) * 2.; o = vec4(vC.rgb * vC.a * (exp(-d * d * 7.) + .16 * exp(-d * d * 2.2)) * passa(1., .8, d), 0.); }`;

  const COMETA_V = `${LENTE}
layout(location = 0) in vec3 aA; layout(location = 1) in vec3 aB; layout(location = 2) in vec3 aM; layout(location = 3) in vec4 aC; layout(location = 4) in vec2 aF;
out vec4 vC; out vec2 vU;
vec3 curva(float u) { float v = 1. - u; return v * v * aA + 2. * u * v * aM + u * u * aB; }
void main() {
  float q = float(gl_VertexID >> 1) / ${PASSOS.toFixed(1)}, lado = float(gl_VertexID & 1) * 2. - 1., u = mix(max(0., aF.x - aF.y), aF.x, q);
  vec3 a = olho(volta(vive(curva(u)))), b = olho(volta(vive(curva(u + .01))));
  vec2 A = ecra(a), d = ecra(b) - A; d /= max(length(d), 1e-4);
  float l = (1.4 + 3.2 * aC.w) * clamp(uLen.x / max(a.z, 30.), .6, 2.2) * mix(.15, 1., q * q);
  gl_Position = corta(A + vec2(-d.y, d.x) * lado * l); vC = aC; vU = vec2(lado, q);
}`;
  const COMETA_F = `in vec4 vC; in vec2 vU; out vec4 o;
void main() {
  float q = vU.y, k = max(0., (q - .86) / .14), r = max(1. - k * k, 1e-3), i = q * q * .9 + passa(.74, .93, q) * 1.6;
  o = vec4(mix(vC.rgb, vec3(1.), passa(.82, .97, q) * .45) * i * exp(-vU.x * vU.x / r * 3.4) * passa(0., .3, r) * (.6 + vC.w), 0.);
}`;

  // As células: uma membrana, veios que rodam devagar e um núcleo. O desenho do núcleo diz o tipo, sem depender da cor
  const CELULA_V = `${LENTE}
layout(location = 0) in vec4 aP; layout(location = 1) in vec4 aC; layout(location = 2) in vec4 aH; layout(location = 3) in vec4 aX;
out vec2 vP; flat out vec3 vC, vH; flat out vec4 vX, vY; // tipo, calor, vida, fase | raio em píxeis, nitidez, escolhida, extensão
void main() {
  vec3 e = olho(aP.xyz); float w = e.z, s = uLen.x / max(w, 30.), K = uTela.z, m = desfoca(w), r = aP.w * s, R = sqrt(r * r + m * m * .8);
  float ext = aC.w > 5.5 ? 3.6 : 4.6;
  vec2 q = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2. - 1.;
  vP = q * ext; vC = aC.rgb; vH = aH.rgb; vX = vec4(aC.w, aH.w, aX.x * passa(70., 200., w), aX.y); vY = vec4(R * K, r / R, aX.z, ext);
  gl_Position = w < 60. ? vec4(2., 2., 2., 1.) : corta(ecra(e) + q * vec2(1., -1.) * R * ext);
}`;
  const CELULA_F = `${RUIDO}
in vec2 vP; flat in vec3 vC, vH; flat in vec4 vX, vY; out vec4 o;
mat2 gira(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
void main() {
  float d = length(vP), T = uTela.w, px = 1. / vY.x, nit = vY.y * vY.y, fase = vX.w; if (d > vY.w) discard;
  vec3 c = vC, claro = mix(c, vec3(1.), .62), cor = vec3(0.); float op = 0., t = vX.x, pulsa = .90 + .10 * sin(T * (.9 + .5 * fase) + fase * 40.);
  float fim = quad(1. - d / vY.w);
  if (t > 5.5) { // a Constituição: uma estrela pequena dentro da esfera
    cor = vec3(.62, 1., .84) * (exp(-d * 2.4) * .55 + exp(-d * d * 26.) * 1.1) + vec3(1.) * exp(-d * d * 190.) * 3.2;
    cor += vec3(.62, 1., .84) * (exp(-abs(vP.x) * 40.) * exp(-abs(vP.y) * 1.9) + exp(-abs(vP.y) * 40.) * exp(-abs(vP.x) * 1.9)) * .20;
    o = vec4((cor * pulsa + vH * vX.y * exp(-d * 1.5) * .5) * vX.z * fim, 0.); return;
  }
  float cheio = t < 1.5 ? 1. : t < 2.5 ? .30 : .55; // situação e apoio são cheios; a condição é quase só membrana
  if (d < 1. + px) {
    float dentro = passa(1. + px, 1. - px, d), z = sqrt(max(0., 1. - d * d)), fres = pow(1. - z, 2.4);
    vec3 q = vec3(vP, z); q.xz = gira(T * .10 + fase * 6.) * q.xz;
    float v = n3(q * 2.7 + fase * 20.) * .62 + n3(q * 6.1 + fase * 7.) * .38, veio = pow(1. - abs(v * 2. - 1.), 7.);
    cor = (c * (.05 + .95 * fres + .42 * veio * z * cheio) + claro * exp(-d * d * 6.5) * cheio * .95) * dentro;
    op = dentro * .62 * nit;
  }
  cor += c * exp(-max(0., d - 1.) * 2.6) * step(1., d) * .30 * (.4 + cheio * .6); // luz à volta
  cor += c * exp(-quad((d - 1.) / (px * .9 + .015))) * .55 * nit;
  // o sinal do tipo, quando há espaço para se ver
  float ve = passa(4.5, 8., vY.x) * nit, f = 1.;
  vec2 h = abs(vP);
  if (t < .5) f = min(abs(d - 1.34) - .035, abs(d - 1.62) - .02 + 9. * step(.0, sin(atan(vP.y, vP.x + 1e-5) * 3. + T * .5 + fase * 6.) - .35)); // situação: dois anéis de fora, um aberto
  else if (t < 1.5) f = 1.; // apoio: núcleo cheio
  else if (t < 2.5) f = abs(d - .42) - .06; // condição: um anel por dentro
  else if (t < 3.5) f = (h.x + h.y) * .7071 - .30; // quem trata: losango
  else if (t < 4.5) f = max(h.x - .42, abs(h.y - .17) - .075); // valor: dois traços
  else { vec2 g = abs(gira(fase * 3. + T * .05) * vP); f = abs(max(g.x * .8660254 + g.y * .5, g.y) - .46) - .06; } // lei: hexágono
  float sinal = clamp(.5 - f / px, 0., 1.) * ve; cor = mix(cor, claro * 1.25, sinal * .9); op = max(op, sinal * .8);
  cor += (vH * (exp(-max(0., d - .8) * 1.5) * .75 + exp(-quad((d - 1.9) * 3.2)) * .16) + exp(-d * d * 3.) * .35) * vX.y;
  o = vec4(cor * pulsa * (1. + vY.z * .35) * fim, op) * vX.z;
}`;

  const LIMPA = `vec3 limpa(vec3 c) { return any(isnan(c)) || any(isinf(c)) ? vec3(0.) : clamp(c, 0., 40.); }
`; // um píxel sem número espalhava-se pelo brilho todo
  const DESCE = `${LIMPA}uniform sampler2D uTex; uniform vec2 uPx; uniform float uCorte; in vec2 vP; out vec4 o;
void main() {
  vec3 c = limpa(textureLod(uTex, vP, 0.).rgb) * 4.;
  c += limpa(textureLod(uTex, vP + uPx, 0.).rgb) + limpa(textureLod(uTex, vP - uPx, 0.).rgb) + limpa(textureLod(uTex, vP + vec2(uPx.x, -uPx.y), 0.).rgb) + limpa(textureLod(uTex, vP + vec2(-uPx.x, uPx.y), 0.).rgb);
  o = vec4(max(c / 8. - uCorte, 0.), 1.);
}`;
  const SOBE = `uniform sampler2D uTex; uniform vec2 uPx; in vec2 vP; out vec4 o;
void main() {
  vec2 a = vec2(uPx.x, 0.), b = vec2(0., uPx.y);
  vec3 c = textureLod(uTex, vP + a * 2., 0.).rgb + textureLod(uTex, vP - a * 2., 0.).rgb + textureLod(uTex, vP + b * 2., 0.).rgb + textureLod(uTex, vP - b * 2., 0.).rgb;
  c += 2. * (textureLod(uTex, vP + a + b, 0.).rgb + textureLod(uTex, vP + a - b, 0.).rgb + textureLod(uTex, vP - a + b, 0.).rgb + textureLod(uTex, vP - a - b, 0.).rgb);
  o = vec4(c / 12., 1.);
}`;
  const FILME = `${LIMPA}uniform sampler2D uCena, uBrilho; uniform float uForca; in vec2 vP; out vec4 o;
void main() {
  vec2 q = vP - .5; q.x *= mix(1., uTela.x / uTela.y, .35);
  vec3 c = limpa(textureLod(uCena, vP, 0.).rgb), b = textureLod(uBrilho, vP, 0.).rgb * uForca, m = (c + b) * 1.30;
  // a luz forte clareia para branco sem perder a cor de uma vez
  float l = max(m.r, max(m.g, m.b)); m = mix(m, vec3(l), passa(1.1, 5.5, l) * .55);
  vec3 cor = 1. - exp(-m);
  cor = mix(vec3(dot(cor, vec3(.25, .60, .15))), cor, 1.12);
  cor *= 1. - passa(.30, .95, length(q)) * .62;
  cor += vec3(.0045, .0165, .0150) * (1. - cor);
  float g = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  o = vec4(cor + (g - .5) * .010, 1.); // um grão mínimo, para o fundo não fazer degraus
}`;

  // ---------------------------------------------------------------- arranque
  // «o»: «malha», que tece os fios em atlas-rede.js; «ligs», com a linha do meio de cada ligação; as cores das áreas
  // (6 × 3, de 0 a 1), o número de nós e o de ligações
  function cria(tela, o) {
    // sem placa gráfica o navegador desenharia isto no processador: aí o 2D é mais leve
    const gl = tela.getContext('webgl2', {alpha: false, antialias: false, depth: false, stencil: false, powerPreference: 'high-performance', failIfMajorPerformanceCaveat: !o.forca});
    if (!gl) return null;
    const malha = o.malha(); // só se tece se houver onde desenhar
    let perdida = false;
    tela.addEventListener('webglcontextlost', e => {
      e.preventDefault();
      perdida = true;
      if (o.perdeu) o.perdeu(); // parado, o mapa só volta a desenhar se lho pedirem
    });
    const flutua = gl.getExtension('EXT_color_buffer_float'),
      meio = gl.getExtension('EXT_color_buffer_half_float'),
      paralelo = gl.getExtension('KHR_parallel_shader_compile');

    function junta(vs, fs) {
      const p = gl.createProgram();
      [
        [gl.VERTEX_SHADER, vs],
        [gl.FRAGMENT_SHADER, fs]
      ].forEach(x => {
        const s = gl.createShader(x[0]);
        gl.shaderSource(s, COMUM + x[1]);
        gl.compileShader(s);
        gl.attachShader(p, s);
      });
      gl.linkProgram(p);
      return {p: p, u: {}};
    }
    // Pedem-se todos de uma vez, para o aparelho os poder compilar em paralelo; pronta() vai vendo se já acabaram
    const P = {
      fundo: junta(TELA_CHEIA, FUNDO),
      fio: junta(FIO_V, FIO_F),
      po: junta(PO_V, PO_F),
      grao: junta(GRAO_V, GRAO_F),
      cometa: junta(COMETA_V, COMETA_F),
      celula: junta(CELULA_V, CELULA_F),
      desce: junta(TELA_CHEIA, DESCE),
      sobe: junta(TELA_CHEIA, SOBE),
      filme: junta(TELA_CHEIA, FILME)
    };
    const porAcabar = Object.keys(P);
    let feita = false;
    function acaba(k) {
      const p = P[k].p;
      if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
        const erro =
          gl
            .getAttachedShaders(p)
            .map(s => gl.getShaderInfoLog(s))
            .join('') + gl.getProgramInfoLog(p);
        if (!gl.isContextLost()) console.warn('Atlas: cena em 2D (' + k + ': ' + erro.slice(0, 300) + ')');
        perdida = true;
        return;
      }
      for (let i = 0, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i < n; i++) {
        const nome = gl.getActiveUniform(p, i).name.replace('[0]', '');
        P[k].u[nome] = gl.getUniformLocation(p, nome);
      }
    }
    function pronta() {
      if (feita || perdida) return feita;
      if (paralelo && porAcabar.some(k => !gl.getProgramParameter(P[k].p, paralelo.COMPLETION_STATUS_KHR))) return false;
      // sem essa extensão, um por imagem: a página não pára à espera de todos
      do acaba(porAcabar.shift());
      while (paralelo && porAcabar.length && !perdida);
      feita = !porAcabar.length && !perdida;
      return feita;
    }

    // ruído: o canal G é o R deslocado, para fazer ruído em 3D com uma só leitura
    const R = new Uint8Array(65536),
      px = new Uint8Array(65536 * 2);
    for (let i = 0, h = 2463534242; i < 65536; i++) {
      h ^= h << 13;
      h ^= h >>> 17;
      h ^= h << 5;
      R[i] = h & 255;
    }
    for (let y = 0; y < 256; y++)
      for (let x = 0; x < 256; x++) {
        px[(y * 256 + x) * 2] = R[y * 256 + x];
        px[(y * 256 + x) * 2 + 1] = R[((y - 239) & 255) * 256 + ((x - 37) & 255)];
      }
    const textura = (w, h, dentro, fora, tipo, dados, filtro, volta) => {
      const t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texImage2D(gl.TEXTURE_2D, 0, dentro, w, h, 0, fora, tipo, dados);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filtro);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filtro);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, volta);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, volta);
      return t;
    };
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    const ruido = textura(256, 256, gl.RG8, gl.RG, gl.UNSIGNED_BYTE, px, gl.LINEAR, gl.REPEAT),
      // o estado de cada nó e de cada ligação, que os fios vão ler a cada imagem
      tNos = textura(o.nNos, 1, gl.RGBA32F, gl.RGBA, gl.FLOAT, null, gl.NEAREST, gl.CLAMP_TO_EDGE),
      tLig = textura(o.nLig, 3, gl.RGBA32F, gl.RGBA, gl.FLOAT, null, gl.NEAREST, gl.CLAMP_TO_EDGE),
      // o desvio da linha do meio de cada ligação em relação à reta entre os dois nós, para as partículas a seguirem
      linhas = new Float32Array(EIXO * o.nLig * 4),
      graos = [];
    o.ligs.forEach((l, i) => {
      for (let j = 0; j < EIXO; j++) {
        const u = j / (EIXO - 1),
          p = u * (l.m - 1),
          a = Math.min(l.m - 2, Math.floor(p));
        for (let c = 0; c < 3; c++) linhas[(i * EIXO + j) * 4 + c] = l.eixo[a * 3 + c] * (1 - p + a) + l.eixo[a * 3 + 3 + c] * (p - a) - l.de.casa[c] * (1 - u) - l.para.casa[c] * u;
      }
      if (!l.doc) return;
      const quantos = Math.max(2, Math.min(9, Math.round(l.comp / 42))),
        r = REDE.dado(l.id, 31);
      for (let k = 0; k < quantos; k++) graos.push([r(), i, l.de.i, l.para.i, (k + r() * 0.7) / quantos, o.area(l.de), o.area(l.para), 18 + l.comp * 0.1, 26 + 22 * r()]);
    });
    // baralhadas, para se poderem tirar algumas sem apagar nenhuma ligação
    const GRAOS = new Float32Array(graos.sort((a, b) => a[0] - b[0]).flatMap(x => x.slice(1))),
      tEixo = textura(EIXO, o.nLig, gl.RGBA32F, gl.RGBA, gl.FLOAT, linhas, gl.NEAREST, gl.CLAMP_TO_EDGE);

    const vazio = gl.createVertexArray(),
      vaFios = gl.createVertexArray(),
      vaCometas = gl.createVertexArray(),
      vaCelulas = gl.createVertexArray(),
      vaGraos = gl.createVertexArray(),
      bCometas = gl.createBuffer(),
      bCelulas = gl.createBuffer();
    gl.bindVertexArray(vaFios);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, malha.dados, gl.STATIC_DRAW);
    [
      [3, gl.SHORT, true, 0],
      [1, gl.UNSIGNED_SHORT, true, 6],
      [4, gl.BYTE, true, 8],
      [4, gl.UNSIGNED_BYTE, false, 12],
      [4, gl.UNSIGNED_BYTE, true, 16]
    ].forEach((a, i) => {
      gl.enableVertexAttribArray(i);
      if (i === 3) gl.vertexAttribIPointer(i, a[0], a[1], REDE.VERTICE, a[3]);
      else gl.vertexAttribPointer(i, a[0], a[1], a[2], REDE.VERTICE, a[3]);
    });
    const campos = (va, buf, total, l) => {
      gl.bindVertexArray(va);
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      let de = 0;
      l.forEach((n, i) => {
        gl.enableVertexAttribArray(i);
        gl.vertexAttribPointer(i, n, gl.FLOAT, false, total * 4, de * 4);
        gl.vertexAttribDivisor(i, 1);
        de += n;
      });
    };
    campos(vaCometas, bCometas, COMETA, [3, 3, 3, 4, 2]);
    campos(vaCelulas, bCelulas, CELULA, [4, 4, 4, 4]);
    gl.bindVertexArray(vaGraos);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, GRAOS, gl.STATIC_DRAW);
    [0, 1].forEach(i => {
      gl.enableVertexAttribArray(i);
      gl.vertexAttribPointer(i, 4, gl.FLOAT, false, 32, i * 16);
    });
    gl.bindVertexArray(null);

    // ---------------------------------------------------------------- alvos
    let W = 1,
      H = 1,
      escala = 1,
      T = null;
    const apaga = a => {
      if (!a) return;
      gl.deleteTexture(a.t);
      gl.deleteFramebuffer(a.f);
    };
    // Luz sem tecto em 32 bits por píxel; se o aparelho não deixar, em 64; em último caso, 8 bits por cor
    const FORMATOS = [];
    if (flutua) FORMATOS.push([gl.R11F_G11F_B10F, gl.RGB, gl.UNSIGNED_INT_10F_11F_11F_REV]);
    if (flutua || meio) FORMATOS.push([gl.RGBA16F, gl.RGBA, gl.HALF_FLOAT]);
    FORMATOS.push([gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE]);
    let formato = 0;
    function alvo(w, h) {
      w = Math.max(1, Math.round(w));
      h = Math.max(1, Math.round(h));
      const F = FORMATOS[formato],
        t = textura(w, h, F[0], F[1], F[2], null, gl.LINEAR, gl.CLAMP_TO_EDGE),
        f = gl.createFramebuffer();
      gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
      const a = {t: t, f: f, w: w, h: h};
      if (formato < FORMATOS.length - 1 && gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE && !gl.isContextLost()) {
        apaga(a);
        formato++;
        return alvo(w, h);
      }
      return a;
    }
    // largura e altura da página em pontos, e da imagem em píxeis
    function mede(w, h, larg, alto) {
      W = w;
      H = h;
      escala = larg / w;
      tela.width = Math.max(1, larg);
      tela.height = Math.max(1, alto);
      if (T) [T.cena].concat(T.brilho).forEach(apaga);
      const l = [];
      for (let i = 1; i <= 6; i++) {
        const a = tela.width >> i,
          b = tela.height >> i;
        if (l.length && Math.min(a, b) < 8) break;
        l.push(alvo(a, b));
      }
      T = {cena: alvo(tela.width, tela.height), brilho: l};
    }

    // ---------------------------------------------------------------- um quadro
    let q = null;
    function usa(k) {
      const p = P[k],
        u = p.u;
      gl.useProgram(p.p);
      if (u.uRot) gl.uniform4fv(u.uRot, q.rot);
      if (u.uLen) gl.uniform4fv(u.uLen, q.len);
      if (u.uCam) gl.uniform3fv(u.uCam, q.cam);
      if (u.uTela) gl.uniform4f(u.uTela, W, H, escala, q.t);
      if (u.uModo) gl.uniform4fv(u.uModo, q.modo);
      if (u.uFoco) gl.uniform4fv(u.uFoco, q.foco);
      if (u.uCor) gl.uniform3fv(u.uCor, o.cores);
      if (u.uRuido) {
        gl.activeTexture(gl.TEXTURE3);
        gl.bindTexture(gl.TEXTURE_2D, ruido);
        gl.uniform1i(u.uRuido, 3);
      }
      return u;
    }
    const para = a => {
      gl.bindFramebuffer(gl.FRAMEBUFFER, a ? a.f : null);
      gl.viewport(0, 0, a ? a.w : tela.width, a ? a.h : tela.height);
    };
    const le = (n, t, u) => {
      gl.activeTexture(gl.TEXTURE0 + n);
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.uniform1i(u, n);
    };
    const cheia = () => gl.drawArrays(gl.TRIANGLES, 0, 3);
    // um troço de fios, inteiro ou só uma parte, a acabar num número par de vértices
    const fios = (nome, parte) => {
      const x = malha.trocos[nome];
      gl.drawArrays(gl.TRIANGLE_STRIP, x[0], (x[1] * parte) & ~1);
    };

    // Marca o fim de cada quadro na fila da placa, para se saber quantos ela ainda tem por fazer
    const cercas = [];
    function ocupada() {
      if (perdida || gl.isContextLost()) return false;
      while (cercas.length && (gl.getSyncParameter(cercas[0].s, gl.SYNC_STATUS) === gl.SIGNALED || performance.now() - cercas[0].t > 1000))
        gl.deleteSync(cercas.shift().s);
      return cercas.length > 3;
    }

    function quadro(dados) {
      q = dados;
      if (perdida || gl.isContextLost()) {
        perdida = true;
        return;
      }
      let u;
      gl.activeTexture(gl.TEXTURE4);
      gl.bindTexture(gl.TEXTURE_2D, tNos);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, o.nNos, 1, gl.RGBA, gl.FLOAT, q.nos);
      gl.activeTexture(gl.TEXTURE5);
      gl.bindTexture(gl.TEXTURE_2D, tLig);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, o.nLig, 3, gl.RGBA, gl.FLOAT, q.lig);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(vazio);
      para(T.cena);
      u = usa('fundo');
      gl.uniform4fv(u.uCentro, q.centro);
      cheia();
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      if (q.poeira) {
        usa('po');
        gl.drawArrays(gl.POINTS, 0, q.poeira);
      }
      u = usa('fio');
      gl.uniform1i(u.uNos, 4);
      gl.uniform1i(u.uLig, 5);
      gl.bindVertexArray(vaFios);
      if (q.longe) fios('longe', q.longe);
      if (q.tecido) fios('tecido', q.tecido);
      fios('ramos', q.ramos);
      fios('ligacoes', q.fios);
      fios('esfera', 1);
      if (q.graos) {
        u = usa('grao');
        gl.uniform1i(u.uNos, 4);
        gl.uniform1i(u.uLig, 5);
        gl.uniform1i(u.uEixo, 6);
        gl.activeTexture(gl.TEXTURE6);
        gl.bindTexture(gl.TEXTURE_2D, tEixo);
        gl.bindVertexArray(vaGraos);
        gl.drawArrays(gl.POINTS, 0, Math.round((GRAOS.length / 8) * q.graos));
      }
      if (q.nCometas) {
        usa('cometa');
        gl.bindVertexArray(vaCometas);
        gl.bindBuffer(gl.ARRAY_BUFFER, bCometas);
        gl.bufferData(gl.ARRAY_BUFFER, q.cometas.subarray(0, q.nCometas * COMETA), gl.STREAM_DRAW);
        gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (PASSOS + 1) * 2, q.nCometas);
      }
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      usa('celula');
      gl.bindVertexArray(vaCelulas);
      gl.bindBuffer(gl.ARRAY_BUFFER, bCelulas);
      gl.bufferData(gl.ARRAY_BUFFER, q.celulas.subarray(0, q.nCelulas * CELULA), gl.STREAM_DRAW);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, q.nCelulas);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(vazio);
      // brilho: descer e voltar a subir, somando
      const B = T.brilho,
        nB = Math.min(B.length, q.brilho);
      u = usa('desce');
      for (let i = 0; i < nB; i++) {
        const de = i ? B[i - 1] : T.cena;
        para(B[i]);
        le(0, de.t, u.uTex);
        gl.uniform2f(u.uPx, 1 / de.w, 1 / de.h);
        gl.uniform1f(u.uCorte, i ? 0 : 0.05); // o fundo não entra no brilho
        cheia();
      }
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      u = usa('sobe');
      for (let i = nB - 1; i > 0; i--) {
        para(B[i - 1]);
        le(0, B[i].t, u.uTex);
        gl.uniform2f(u.uPx, 0.5 / B[i].w, 0.5 / B[i].h);
        cheia();
      }
      gl.disable(gl.BLEND);
      para(null);
      u = usa('filme');
      le(0, T.cena.t, u.uCena);
      le(1, B[0].t, u.uBrilho);
      gl.uniform1f(u.uForca, 0.34 / Math.sqrt(nB));
      cheia();
      gl.bindVertexArray(null);
      cercas.push({s: gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0), t: performance.now()});
      gl.flush();
    }
    // Devolve a memória da placa: as texturas grandes já, o resto com o contexto
    function larga() {
      perdida = true;
      if (T) [T.cena].concat(T.brilho).forEach(apaga);
      T = null;
      tela.width = tela.height = 1;
      const x = gl.getExtension('WEBGL_lose_context');
      if (x) x.loseContext();
    }
    return {quadro: quadro, mede: mede, pronta: pronta, ocupada: ocupada, larga: larga, perdida: () => perdida};
  }

  window.AtlasCena = {cria: cria, CELULA: CELULA, COMETA: COMETA, AREAS: AREAS};
})();
