/* LCD8500 — Simulation LCD IC-R8500 selon spec (viewBox 0 0 1000 400)
   Zones : meter gauche, bandeau modes/scan, freq 9 digits + canal, bandeau inferieur.
   API : LCD8500.mount(el) puis LCD8500.update(state) */
window.LCD8500 = (function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var INK = '#141418';

  /* ---------- themes retro + vues (options) ---------- */
  var THEMES = {
    orange: ['#FFA726', '#FF8F00', '#F57C00'],
    bleu:   ['#90CAF9', '#42A5F5', '#1565C0'],
    vert:   ['#C8E6C9', '#66BB6A', '#2E7D32']
  };
  var VIEWS = {
    icom:    { w: '100%', h: '100%', par: 'xMidYMid meet', st: '' },
    grand:   { w: '118%', h: '118%', par: 'xMidYMid meet', st: 'position:absolute;left:50%;top:50%;transform:translate(-50%,-50%)' },
    compact: { w: '72%',  h: '72%',  par: 'xMidYMid meet', st: 'position:absolute;left:50%;top:50%;transform:translate(-50%,-50%)' },
    plein:   { w: '100%', h: '100%', par: 'none',          st: '' }
  };
  var curTheme = 'orange', curView = 'icom';
  try {
    curTheme = localStorage.getItem('lcd_theme') || 'orange';
    curView = localStorage.getItem('lcd_view') || 'icom';
    if (!THEMES[curTheme]) curTheme = 'orange';
    if (!VIEWS[curView]) curView = 'icom';
  } catch (e) {}

  /* ---------- polices 7 segments ---------- */
  var SEG7 = {
    '0':'abcdef','1':'bc','2':'abdeg','3':'abcdg','4':'bcfg','5':'acdfg',
    '6':'acdefg','7':'abc','8':'abcdefg','9':'abcdfg','-':'g',' ':'',
    'E':'adefg','r':'eg','C':'adef','A':'abcefg','b':'cdefg','d':'bcdeg',
    'F':'aefg','H':'bcefg','h':'cefg','L':'def','n':'ceg','o':'cdeg',
    'P':'abefg','q':'abcfg','U':'bcdef','u':'cde','y':'bcdfg','t':'defg'
  };
  /* ---------- polices 14 segments (starburst) ----------
     ids: a,b,c,d,e,f (exterieur), g1,g2 (milieu), h,i,j (haut), k,l,m (bas) */
  var SEG14 = {
    ' ':'',
    '0':'abcdefjk',
    '1':'bcj',
    '2':'abdeg1g2',
    '3':'abcdg2',
    '4':'bcfg1g2',
    '5':'adfg1m',
    '6':'acdefg1g2',
    '7':'abc',
    '8':'abcdefg1g2',
    '9':'abcdfg1g2',
    'A':'abcefg1g2',
    'B':'abcdg2il',
    'C':'adef',
    'D':'abcdil',
    'E':'adefg1',
    'F':'aefg1',
    'G':'acdefg2',
    'H':'bcefg1g2',
    'I':'adil',
    'J':'bcde',
    'K':'efg1jm',
    'L':'def',
    'M':'bcefhj',
    'N':'bcefhm',
    'O':'abcdef',
    'P':'abefg1g2',
    'Q':'abcdefm',
    'R':'abefg1g2m',
    'S':'acdfg1g2',
    'T':'ail',
    'U':'bcdef',
    'V':'efjk',
    'W':'bcefkm',
    'X':'hjkm',
    'Y':'hjl',
    'Z':'adjk',
    '-':'g1g2',
    '+':'g1g2il',
    '/':'jk',
    '\\':'hm',
    '*':'g1g2hijklm',
    '=':'dg1g2',
    '_':'d',
    '[':'adef',
    ']':'abcd',
    '<':'jm',
    '>':'hk',
    'ALL_ON':'abcdefg1g2hijklm'
  };
  /* ---------- geometrie templates (coords spec) ---------- */
  var P7 = {
    a:'8,0 42,0 36,12 14,12', b:'44,3 50,10 47,60 39,55 41,14',
    c:'46,68 43,120 36,127 33,116 36,73', d:'6,130 40,130 34,118 12,118',
    e:'3,68 11,73 8,116 1,125 0,118', f:'6,3 14,14 11,55 3,60 5,10',
    g:'7,64 13,58 37,58 43,64 37,70 13,70'
  };
  var P14 = {
    a:'6,0 44,0 38,8 12,8', b:'46,2 50,8 48,40 41,36 42,10',
    c:'48,44 46,76 42,82 39,74 41,48', d:'6,84 44,84 38,76 12,76',
    e:'2,44 9,48 8,74 4,82 2,76', f:'4,2 10,10 9,36 2,40 2,8',
    g1:'5,42 10,38 23,38 25,42 23,46 10,46', g2:'25,42 27,38 40,38 45,42 40,46 27,46',
    h:'11,11 16,11 23,33 21,36 18,35', i:'22,10 28,10 28,36 22,36',
    j:'39,11 34,11 27,33 29,36 32,35', k:'11,73 16,73 23,51 21,48 18,49',
    l:'22,48 28,48 28,74 22,74', m:'39,73 34,73 27,51 29,48 32,49'
  };
  var ORDER7 = ['a','b','c','d','e','f','g'];
  var ORDER14 = ['a','b','c','d','e','f','g1','g2','h','i','j','k','l','m'];

  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function txt(parent, x, y, s, cls, size, anchor) {
    var t = el('text', { x: x, y: y, 'font-size': size || 16, 'class': cls || 'txt-on',
      'text-anchor': anchor || 'start', 'font-family': "'Arial Narrow','Helvetica Neue',Arial,sans-serif", 'font-weight': 800 }, parent);
    t.textContent = s;
    return t;
  }

  /* ---------- construction ---------- */
  var svg, refs = {};

  function buildDigit(parent, id, x, y, sc) {
    var g = el('g', { id: id, transform: 'translate(' + x + ',' + y + ')' + (sc ? ' scale(' + sc + ')' : '') }, parent);
    var segs = {};
    ORDER7.forEach(function (s) {
      var p = el('polygon', { 'class': 'seg-off s7-' + s, points: P7[s], id: id + '-' + s }, g);
      segs[s] = p;
    });
    refs[id] = segs;
    return g;
  }
  function buildChar(parent, id, x, y, sc) {
    var g = el('g', { id: id, transform: 'translate(' + x + ',' + y + ')' + (sc ? ' scale(' + sc + ')' : '') }, parent);
    var segs = {};
    ORDER14.forEach(function (s) {
      var p = el('polygon', { 'class': 'seg-off s14-' + s, points: P14[s], id: id + '-' + s }, g);
      segs[s] = p;
    });
    refs[id] = segs;
    return g;
  }
  function setDigit(id, ch) {
    var segs = refs[id]; if (!segs) return;
    var on = SEG7[ch] || '';
    ORDER7.forEach(function (s) {
      segs[s].setAttribute('class', on.indexOf(s) >= 0 ? 'seg-on s7-' + s : 'seg-off s7-' + s);
    });
  }
  function setChar(id, ch) {
    var segs = refs[id]; if (!segs) return;
    var on = SEG14[ch] || '';
    ORDER14.forEach(function (s) {
      segs[s].setAttribute('class', on.indexOf(s) >= 0 ? 'seg-on s14-' + s : 'seg-off s14-' + s);
    });
  }
  function setTxt(id, on) {
    var n = document.getElementById(id); if (!n) return;
    n.setAttribute('class', on ? 'txt-on' : 'txt-off');
  }
  function setBar(id, on) {
    var n = document.getElementById(id); if (!n) return;
    n.setAttribute('class', on ? 'seg-on' : 'seg-off');
  }

  function build() {
    svg = el('svg', { viewBox: '0 0 1000 400', width: '100%', height: '100%',
      preserveAspectRatio: 'xMidYMid meet', xmlns: NS, style: 'display:block' });
    var defs = el('defs', {}, svg);
    var st = el('style', {}, defs);
    st.textContent = '.seg-on{fill:' + INK + ';opacity:.96}.seg-off{fill:' + INK + ';opacity:.08}' +
      '.txt-on{fill:' + INK + ';opacity:.96;font-family:\'Arial Narrow\',\'Helvetica Neue\',Arial,sans-serif;font-weight:800;letter-spacing:.5px}' +
      '.txt-off{fill:' + INK + ';opacity:.08;font-family:\'Arial Narrow\',\'Helvetica Neue\',Arial,sans-serif;font-weight:800;letter-spacing:.5px}' +
      '.meter-line{stroke:' + INK + ';stroke-width:2;fill:none;opacity:.92}';
    var grad = el('linearGradient', { id: 'lcdGrad', x1: '0%', y1: '0%', x2: '100%', y2: '100%' }, defs);
    var tc = THEMES[curTheme] || THEMES.orange;
    svg._stops = [
      el('stop', { offset: '0%', 'stop-color': tc[0] }, grad),
      el('stop', { offset: '50%', 'stop-color': tc[1] }, grad),
      el('stop', { offset: '100%', 'stop-color': tc[2] }, grad)
    ];

    el('rect', { x: 2, y: 2, width: 996, height: 396, rx: 10, fill: 'url(#lcdGrad)', stroke: '#222', 'stroke-width': 4 }, svg);

    /* ===== ZONE METER ===== */
    var zm = el('g', {}, svg);
    el('rect', { x: 58, y: 32, width: 198, height: 192, rx: 4, 'class': 'meter-line' }, zm);
    /* echelle S : RETIREE (l'aiguille d'origine a gauche reste l'unique S-mettre) */
    /* center meter */
    txt(zm, 120, 136, 'CENTER', 'txt-on', 14);
    el('polygon', { points: '154,142 162,142 158,150', 'class': 'seg-on' }, zm);
    var cOff = [-7,-6,-5,-4,-3,-2,-1,0,1,2,3,4,5,6,7];
    cOff.forEach(function (o) {
      var x = o === 0 ? 154 : 158 + o * 12 - (o < 0 ? 8 : 0);
      var w = 8, y = 160, h = 22;
      if (o === 0) { x = 154; y = 154; h = 32; }
      el('rect', { x: x, y: y, width: w, height: h, id: 'c-bar-' + (o < 0 ? 'm' + (-o) : (o === 0 ? '0' : 'p' + o)), 'class': 'seg-off' }, zm);
    });
    /* indicateurs marginaux */
    var rem = txt(zm, 22, 60, 'REMOTE', 'txt-on', 13);
    rem.setAttribute('transform', 'rotate(-90 22,55)');
    rem.setAttribute('id', 'ind-remote');
    txt(zm, 20, 250, 'LOCK', 'txt-off', 16).setAttribute('id', 'ind-lock');
    txt(zm, 72, 250, 'SLEEP', 'txt-off', 16).setAttribute('id', 'ind-sleep');
    txt(zm, 132, 250, 'REC', 'txt-off', 16).setAttribute('id', 'ind-rec');
    txt(zm, 178, 250, 'M/P', 'txt-off', 16).setAttribute('id', 'ind-mp');

    /* ===== ZONE BANDEAU SUPERIEUR ===== */
    var zt = el('g', {}, svg);
    var modes = [['WFM',278],['FM',336],['AM',376],['USB',418],['LSB',466],['CW',514]];
    modes.forEach(function (m) { txt(zt, m[1], 46, m[0], 'txt-off', 20).setAttribute('id', 'mode-' + m[0].toLowerCase()); });
    txt(zt, 376, 74, 'WIDE', 'txt-off', 16).setAttribute('id', 'bw-wide');
    txt(zt, 430, 74, 'NAR', 'txt-off', 16).setAttribute('id', 'bw-nar');
    var scans = [['SKIP',655],['VSC',708],['PRIO',758],['SCAN',812],['DLY',872],['HOLD',920]];
    scans.forEach(function (s) { txt(zt, s[1], 46, s[0], 'txt-off', 18).setAttribute('id', 'scan-' + s[0].toLowerCase()); });
    txt(zt, 655, 74, 'TS', 'txt-off', 16).setAttribute('id', 'ind-ts');
    txt(zt, 872, 74, 'BANK', 'txt-off', 16).setAttribute('id', 'ind-bank-top');

    /* ===== ZONE FREQUENCE ===== */
    var zf = el('g', {}, svg);
    /* digits 7 segments : gabarit 50x130 ; d1 partiel (chiffre des 1000 MHz) */
    buildDigit(zf, 'fd1', 240, 105);
    buildDigit(zf, 'fd2', 332, 105);
    buildDigit(zf, 'fd3', 390, 105);
    buildDigit(zf, 'fd4', 448, 105);
    el('circle', { cx: 506, cy: 235, r: 6, id: 'freq-dot1', 'class': 'seg-off' }, zf);
    buildDigit(zf, 'fd5', 516, 105);
    buildDigit(zf, 'fd6', 574, 105);
    buildDigit(zf, 'fd7', 632, 105);
    el('circle', { cx: 695, cy: 235, r: 6, id: 'freq-dot2', 'class': 'seg-off' }, zf);
    buildDigit(zf, 'fd8', 708, 118, '0.85');
    buildDigit(zf, 'fd9', 756, 118, '0.85');
    /* pointilles fixés spec : allumes quand digits voisins */
    /* unites */
    txt(zf, 808, 240, 'MHz', 'txt-off', 16).setAttribute('id', 'unit-mhz');
    txt(zf, 808, 212, 'kHz', 'txt-off', 16).setAttribute('id', 'unit-khz');
    /* canal */
    txt(zf, 858, 118, 'SEL', 'txt-off', 14).setAttribute('id', 'ch-sel');
    txt(zf, 900, 118, 'CH', 'txt-on', 14);
    txt(zf, 935, 118, 'SKIP CH', 'txt-off', 12).setAttribute('id', 'ch-skip');
    buildDigit(zf, 'ch-d1', 862, 140, '0.62');
    buildDigit(zf, 'ch-d2', 915, 140, '0.62');
    txt(zf, 862, 252, 'BANK', 'txt-off', 14).setAttribute('id', 'ch-bank-txt');
    buildDigit(zf, 'ch-bank', 920, 228, '0.5');

    /* ===== ZONE INFERIEURE ===== */
    var zb = el('g', {}, svg);
    txt(zb, 28, 310, 'RECV', 'txt-off', 20).setAttribute('id', 'ind-recv');
    txt(zb, 28, 360, 'AFC', 'txt-off', 16).setAttribute('id', 'ind-afc');
    txt(zb, 88, 360, 'NB', 'txt-off', 16).setAttribute('id', 'ind-nb');
    txt(zb, 140, 360, 'APF', 'txt-off', 16).setAttribute('id', 'ind-apf');
    txt(zb, 192, 360, 'N', 'txt-off', 14).setAttribute('id', 'ind-apfn');
    /* 8 cellules 14 segments */
    for (var c = 0; c < 8; c++) {
      buildChar(zb, 'alnum-' + c, 275 + c * 60, 288, '1.0');
    }
    /* attenuateur / agc */
    txt(zb, 785, 318, 'ATT', 'txt-off', 18).setAttribute('id', 'ind-att');
    txt(zb, 838, 318, '10', 'txt-off', 18).setAttribute('id', 'ind-att10');
    txt(zb, 875, 318, '20', 'txt-off', 18).setAttribute('id', 'ind-att20');
    txt(zb, 785, 366, 'AGC', 'txt-off', 16).setAttribute('id', 'ind-agc');
    txt(zb, 844, 366, 'F', 'txt-off', 14).setAttribute('id', 'ind-agcf');
    /* cellules alnum agrandies pour remplir 88px de haut : scale y 1.04, x centre */
    /* (gabarit 50x84 -> cellule ~52x88 : scale(1.04,1.05) déjà proche) */

    applyView();
    /* test all-segments au boot (comportement firmware) */
    setTimeout(function () { allSegments(); }, 350);
    setTimeout(function () { if (window._lcdState) update(window._lcdState); }, 1400);
    return svg;
  }

  function applyTheme() {
    var c = THEMES[curTheme] || THEMES.orange;
    if (svg && svg._stops) svg._stops.forEach(function (s, i) { s.setAttribute('stop-color', c[i]); });
  }
  function applyView() {
    if (!svg) return;
    var v = VIEWS[curView] || VIEWS.icom;
    svg.setAttribute('width', v.w);
    svg.setAttribute('height', v.h);
    svg.setAttribute('preserveAspectRatio', v.par);
    svg.setAttribute('style', 'display:block;' + v.st);
  }
  function setTheme(t) {
    if (!THEMES[t]) t = 'orange';
    curTheme = t;
    try { localStorage.setItem('lcd_theme', t); } catch (e) {}
    applyTheme();
  }
  function setView(v) {
    if (!VIEWS[v]) v = 'icom';
    curView = v;
    try { localStorage.setItem('lcd_view', v); } catch (e) {}
    applyView();
  }

  function allSegments() {
    ORDER7.forEach(function (s) {});
    for (var id in refs) {
      for (var s in refs[id]) refs[id][s].setAttribute('class', 'seg-on ' + (id[0] === 'a' ? 's14-' : 's7-') + s);
    }
    document.querySelectorAll('#lcd8500-host text').forEach(function (t) { t.setAttribute('class', 'txt-on'); });
    document.querySelectorAll('#lcd8500-host [id^="s-bar-"],#lcd8500-host [id^="c-bar-"],#lcd8500-host #smeter-over-bar,#lcd8500-host #freq-dot1,#lcd8500-host #freq-dot2').forEach(function (n) { n.setAttribute('class', 'seg-on'); });
    setTimeout(function () { if (window._lcdState) update(window._lcdState); }, 1200);
  }

  /* ---------- mise a jour ---------- */
  var MODEMAP = { 'WFM':'wfm', 'FM':'fm', 'NFM':'fm', 'AM':'am', 'USB':'usb', 'LSB':'lsb', 'CW':'cw' };
  function update(st) {
    window._lcdState = st = st || {};
    var freq = st.freq || 0;
    /* --- frequence : 9 digits "MMMM.kkk.hh" --- */
    var hz10 = Math.max(0, Math.round(freq / 10));
    var mhz = Math.floor(hz10 / 100000), rem = hz10 % 100000;
    var khz = Math.floor(rem / 100), hh = rem % 100;
    var ds = (mhz >= 1000 ? '1' : ' ') + String(mhz % 1000).padStart(3, '0') +
             String(khz).padStart(3, '0') + String(hh).padStart(2, '0');
    /* ds = 9 chars : [m1 m2 m3 m4] . [k1 k2 k3] . [h1 h2] */
    var fids = ['fd1','fd2','fd3','fd4','fd5','fd6','fd7','fd8','fd9'];
    for (var i = 0; i < 9; i++) setDigit(fids[i], ds[i] || ' ');
    setBar('freq-dot1', mhz >= 1000 || true); setBar('freq-dot2', true);
    /* leading zero blank sur fd1 */
    if (ds[0] !== '1') setDigit('fd1', ' ');
    setTxt('unit-mhz', true); setTxt('unit-khz', false);
    /* --- mode (un seul) + regles firmware --- */
    var mm = MODEMAP[(st.mode || '').toUpperCase()] || '';
    ['wfm','fm','am','usb','lsb','cw'].forEach(function (m) { setTxt('mode-' + m, m === mm); });
    var isFM = mm === 'fm' || mm === 'wfm';
    var isSSB = mm === 'usb' || mm === 'lsb' || mm === 'cw';
    var isAM = mm === 'am';
    /* WIDE/NAR : WFM et FM larges par defaut, SSB/CW etroit */
    setTxt('bw-wide', mm === 'wfm' || mm === 'fm');
    setTxt('bw-nar', mm === 'am' || mm === 'usb' || mm === 'lsb' || mm === 'cw');
    /* scan */
    setTxt('scan-skip', !!st.skip); setTxt('scan-vsc', !!st.vsc);
    setTxt('scan-prio', !!st.prio); setTxt('scan-scan', !!st.scan);
    setTxt('scan-dly', !!st.dly); setTxt('scan-hold', !!st.hold);
    setTxt('ind-ts', !!st.ts); setTxt('ind-bank-top', !!st.bankMode);
    /* S-mettre interne : desactive (aiguille externe conservee) */
    /* center meter : accord parfait (pas de donnee deviation) -> segment central */
    setBar('c-bar-0', true);
    /* --- indicateurs marginaux --- */
    setTxt('ind-remote', st.remote !== false);
    setTxt('ind-lock', !!st.lock);
    setTxt('ind-sleep', !!st.sleep);
    setTxt('ind-rec', !!st.rec);
    setTxt('ind-mp', !!st.mp);
    /* --- bandeau inferieur --- */
    setTxt('ind-recv', !!st.recv);
    setTxt('ind-afc', isFM && st.afc !== false);
    setTxt('ind-nb', !!st.nb);
    setTxt('ind-apf', (isAM || isSSB) && !!st.apf);
    setTxt('ind-apfn', (isAM || isSSB) && !!st.apf && !!st.apfN);
    /* alphanum 8 chars */
    var an = (st.setMode || st.memName || st.alnum || '').toUpperCase().substring(0, 8);
    if (st.setMode) { /* en mode SET : freq eteinte, alnum = option */ }
    for (var c2 = 0; c2 < 8; c2++) setChar('alnum-' + c2, an[c2] || ' ');
    /* canal + banque */
    var ch = String(st.ch || '00').slice(-2);
    setDigit('ch-d1', ch[0] || '0'); setDigit('ch-d2', ch[1] || '0');
    setDigit('ch-bank', String(st.bank != null ? st.bank : '0').slice(-1));
    setTxt('ch-bank-txt', st.bankMode || st.bank != null);
    setTxt('ch-sel', !!st.sel); setTxt('ch-skip', !!st.skipCh);
    /* --- attenuateur / agc --- */
    var att10 = !!st.att10 && freq >= 500000; /* regle firmware : ATT10 interdit < 500 kHz */
    var att20 = !!st.att20;
    setTxt('ind-att', att10 || att20);
    setTxt('ind-att10', att10);
    setTxt('ind-att20', att20);
    setTxt('ind-agc', st.agc !== false);
    setTxt('ind-agcf', !!st.agcFast);
    /* points decimaux : allumes si le digit de droite est allume */
    setBar('freq-dot1', ds[3] !== ' ' || ds[4] !== ' ');
    setBar('freq-dot2', ds[6] !== ' ' || ds[7] !== ' ');
    /* set mode : eteindre freq si demande */
    if (st.setMode) { for (var fd = 0; fd < 9; fd++) setDigit(fids[fd], ' '); setTxt('unit-mhz', false); }
  }

  function mount(host) {
    host.innerHTML = '';
    host.appendChild(build());
    return host;
  }

  return { mount: mount, update: update, allSegments: allSegments,
           setTheme: setTheme, setView: setView,
           getTheme: function () { return curTheme; },
           getView: function () { return curView; } };
})();
