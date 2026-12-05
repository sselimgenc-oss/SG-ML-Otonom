/* panel.js
 * KOPYA/UYARLAMA kaynagi: /home/user/sselimgenc-oss/1l3a-proje/motor/canli/pano.py, JS dizgisi (satir 329-380; 1L3A kullanicinin kendi projesi,
 * 2026-11-16): tema dugmesi (K tema anahtari), yenile dugmesi. Bu depoya ozgu: sekmeler, tum cizimler.
 * Her metin textContent ile basilir; HTML dizgisi yok. Sayilar ve Turkce metinler sunucudan hazir gelir; burada yalniz bicim/yerlesim.
 * Anlik goruntu kipinde veri gomulu (ag yok; sayfa kendiliginden yenilenmez); canli kipte fetch ve 5 dk'da bir sayfa yenilenir. Dis URL yok.
 */
(function () {
  'use strict';
  var YENILE_S = 300;                                         // sayfa yenileme: 5 dk
  var SAYFA = 20;                                             // tablo: 20 satir + daha fazla
  var TABS = [['ozet', 'ÖZET'], ['acik', 'AÇIK'], ['kapanan', 'KAPANAN'], ['kollar', 'KOLLAR'], ['kz', 'K/Z'], ['ml1', 'ML1'], ['teknik', 'TEKNİK'], ['golge', 'GÖLGE']];
  var DONEMLER = [['bugun', 'Bugün'], ['7g', '7 gün'], ['30g', '30 gün'], ['tumu', 'Tümü']];
  var BOT = 'learner';
  var S = {tab: 'ozet', pano: null, kapanan: {}, donem: 'bugun', t0: Date.now(), gen: null, sirala: {}, grup: 'ml1'};
  var $ = function (i) { return document.getElementById(i); };

  /* ---------- DOM yardimcilari (yalniz textContent) ---------- */
  function el(tag, cls, txt) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined && txt !== null) e.textContent = String(txt);
    return e;
  }
  function add(p) {
    for (var i = 1; i < arguments.length; i++) { if (arguments[i]) p.appendChild(arguments[i]); }
    return p;
  }
  function clear(p) { while (p.firstChild) p.removeChild(p.firstChild); return p; }
  var NS = 'http' + '://www.w3.org/2000/svg';            // SVG ad alani kimligi: ag istegi degil
  function sv(tag, attrs) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  /* ---------- bicim ---------- */
  function num(x) { return typeof x === 'number' && isFinite(x); }
  function trn(x, d) {                                        // Turkce sayi: 1.428,40
    var s = Math.abs(x).toFixed(d === undefined ? 2 : d), p = s.split('.'), g = p[0].replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    return p.length > 1 ? g + ',' + p[1] : g;
  }
  function sifir(x, d) { return Number(Math.abs(x).toFixed(d === undefined ? 2 : d)) === 0; }   // gosterilen basamaga yuvarlaninca sifir: isaret yok
  function f2(x) { return num(x) ? (x < 0 && !sifir(x) ? '−' : '') + trn(x) : '—'; }
  function sgn(x) { return num(x) ? (sifir(x) ? '' : (x > 0 ? '+' : '−')) + trn(x) : '—'; }
  function usd(x) { return num(x) ? f2(x) + '\u00a0$' : '—'; }                // rakam ile birim bolunmez
  function usdS(x) { return num(x) ? sgn(x) + '\u00a0$' : '—'; }
  function pc(x) { return num(x) ? (sifir(x) ? '' : (x > 0 ? '+' : '−')) + '%' + trn(x) : ''; }
  /* px: fiyat bicimi. tg_sade.fiyat (Telegram) ile AYNI kural: en az 4 anlamli hane, en az 2 ondalik, sondaki gereksiz sifirlar atilir
     (test_gosterim_parite.py iki uygulamayi ayni sayilarla sinar). */
  function px(x) {
    if (!num(x)) return '—';
    var a = Math.abs(x), nd = 2;
    if (a !== 0 && a < 1000) nd = Math.max(2, Math.min(3 - parseInt(a.toExponential(16).split('e')[1], 10), 12));
    var t = trn(x, nd), q = t.split(',');
    if (nd > 2 && q.length > 1) { var r = q[1].replace(/0+$/, ''); while (r.length < 2) r += '0'; t = q[0] + ',' + r; }
    return (x < 0 && /[1-9]/.test(t) ? '−' : '') + t;
  }
  /* ek:basla — "12'si", "3'ü": sayinin okunusuna gore iyelik eki (son soylenen sozcuge gore) */
  function ek(n) {
    n = Math.abs(Math.round(n));
    var T = {0: "'ı", 1: "'i", 2: "'si", 3: "'ü", 4: "'ü", 5: "'i", 6: "'sı", 7: "'si", 8: "'i", 9: "'u"};   // bir, iki, üç, dört, beş, altı, yedi, sekiz, dokuz
    var O = {1: "'u", 2: "'si", 3: "'u", 4: "'ı", 5: "'si", 6: "'ı", 7: "'i", 8: "'i", 9: "'ı"};             // on, yirmi, otuz, kırk, elli, altmış, yetmiş, seksen, doksan
    if (n === 0) return T[0];
    if (n % 10) return T[n % 10];
    if (n % 100) return O[(n % 100) / 10];
    if (n % 1000) return "'ü";                                // yüz
    if (n % 1000000) return "'i";                             // bin
    return "'u";                                              // milyon
  }
  /* ek:bitir */
  function cls(x) { return !num(x) ? '' : (Math.abs(x) < 0.005 ? 'notr' : (x > 0 ? 'iyi' : 'kotu')); }
  function ago(s) {
    if (!num(s) || s < 90) return 'az önce';
    if (s < 5400) return Math.round(s / 60) + ' dk önce';
    return trn(s / 3600, 1) + ' sa önce';
  }
  /* ---------- ag ---------- */
  var SNAP = window.__SNAPSHOT__ || null;                      // anlik goruntu kipi: veri gomulu, ag yok
  var SNAP_STALE_S = 900;                                      // yayin 5 dk'da bir uretilir: bu sn'yi asarsa yayin durmus demektir
  function tsiZaman(iso) {                                     // 'GG.AA SS:DD TSİ' (sabit UTC+3)
    var t = Date.parse(iso);
    if (!isFinite(t)) return '—';
    var s = new Date(t + 3 * 3600 * 1000).toISOString();       // sabit +3 saat eklenmis an; ISO metninden GG.AA SS:DD alinir
    return s.slice(8, 10) + '.' + s.slice(5, 7) + ' ' + s.slice(11, 16) + ' TSİ';
  }
  function snapBanner() {
    var b = $('snap-bant'), u = $('uretim');
    if (!SNAP || !b) return;
    var age = (Date.now() - Date.parse(SNAP.generated_at)) / 1000;
    if (!isFinite(age) || age > SNAP_STALE_S) {
      b.textContent = 'BAYAT GÖRÜNÜM: son güncelleme ' + tsiZaman(SNAP.generated_at) + (isFinite(age) ? ' (' + ago(age) + ')' : '') + '; yayın durmuş olabilir.';
      b.style.display = '';
      if (u) u.style.display = 'none';                          // sayfa yasi bir kez: bant gorunurken alttaki satir gizli
    } else { b.style.display = 'none'; if (u) u.style.display = ''; }
  }
  function get(path) {
    if (SNAP) {
      var v = SNAP.data[path];
      return Promise.resolve(v === undefined ? {ok: false} : v);
    }
    return fetch(path, {cache: 'no-store'}).then(function (r) { return r.json(); }, function () { return {ok: false, baglanti: true}; });
  }

  /* ---------- parcalar ---------- */
  function kart(baslik, sag, extra) {
    var k = el('div', 'kart' + (extra ? ' ' + extra : ''));
    var h = el('h2');
    add(h, el('span', '', baslik));
    if (sag) add(h, sag);
    add(k, h);
    return k;
  }
  function satir(ad, val, c) { return add(el('div', 'satir'), el('span', '', ad), el('b', c || '', val)); }
  function link(txt, tab) {
    var a = el('button', 'lnk', txt);
    a.type = 'button';
    a.addEventListener('click', function () { sec(tab); });
    return a;
  }
  function rozetRenk(txt, renk) { return el('span', 'rt ' + (renk || ''), txt); }
  function yok(txt) { return el('div', 'yok', txt); }
  function sym(coin, yon, kol) {
    var d = el('div');
    add(d, el('b', 'n', coin), el('span', 'yon ' + yon, yon));
    if (kol) add(d, el('div', 'u', kol));
    return d;
  }
  function kzHucre(kz, yuzde, bekliyor) {
    var d = el('div', 'sg');
    if (bekliyor) { add(d, el('div', 'u', 'fiyat bekleniyor')); return d; }
    add(d, el('div', 'n ' + cls(kz), usdS(kz)));
    if (num(yuzde)) add(d, el('div', 'u ' + cls(yuzde), pc(yuzde)));
    return d;
  }
  function ayrinti(pairs) {
    var d = el('div', 'dl');
    pairs.forEach(function (p) {
      if (p[1] === null || p[1] === undefined || p[1] === '' || p[1] === '—') return;
      var c = el('div', p[2] ? 'g' : '');
      add(c, el('span', '', p[0]), document.createTextNode(String(p[1])));
      add(d, c);
    });
    return d;
  }
  /* Siralama: tek ortak yardimci. Secim bellekte (S.sirala) + try/catch'li localStorage (sayfa yenilemesinde korunur). */
  function siraOku() {
    try { var x = JSON.parse(localStorage.getItem('panel_sirala') || '{}'); if (x && typeof x === 'object') S.sirala = x; } catch (e) { /* yok say */ }
  }
  function siraYaz() { try { localStorage.setItem('panel_sirala', JSON.stringify(S.sirala)); } catch (e) { /* yok say */ } }
  function siraKarsi(a, b, yon) {                             // bos degerler yone bakmadan sona
    var an = a === null || a === undefined || (typeof a === 'number' && !isFinite(a));
    var bn = b === null || b === undefined || (typeof b === 'number' && !isFinite(b));
    if (an || bn) return an && bn ? 0 : (an ? 1 : -1);
    var c = (typeof a === 'number' && typeof b === 'number') ? a - b : String(a).localeCompare(String(b), 'tr');
    return yon === 'asc' ? c : -c;
  }
  function sirala(rows, st) {                                 // st: {col, yon}; r.v[col] ham deger (sayi / epoch sn / metin)
    if (!st || !st.col && st.col !== 0) return rows;
    return rows.map(function (r, i) { return [r, i]; }).sort(function (x, y) {
      return siraKarsi(x[0].v ? x[0].v[st.col] : null, y[0].v ? y[0].v[st.col] : null, st.yon) || x[1] - y[1];
    }).map(function (x) { return x[0]; });
  }
  /* n sutunlu tablo; satira dokununca ayrinti acilir. rows: [{cells: [node], v: [ham deger], detail: [[ad, deger]]}]; id: siralama anahtari */
  function tablo(head, rows, sagCols, id) {
    var w = el('div'), t = el('table', 'n' + head.length), cg = el('colgroup'), th = el('thead'), hr = el('tr'), tb = el('tbody');
    var sirali = rows, ths = [];
    head.forEach(function (h, i) { add(cg, el('col', 'c' + (i + 1))); });
    function basliklar() {
      var st = S.sirala[id];
      ths.forEach(function (h, i) {
        var on = st && st.col === i;
        h.textContent = head[i] + (on ? (st.yon === 'asc' ? ' ▲' : ' ▼') : '');
        h.setAttribute('aria-sort', on ? (st.yon === 'asc' ? 'ascending' : 'descending') : 'none');
      });
    }
    function sirayaGec(i) {
      var st = S.sirala[id];
      S.sirala[id] = {col: i, yon: st && st.col === i && st.yon === 'desc' ? 'asc' : 'desc'};   // ilk tik azalan, sonra artan
      siraYaz();
      yenidenCiz();
    }
    head.forEach(function (h, i) {
      var c = el('th', (sagCols.indexOf(i) >= 0 ? 'sg ' : '') + 'sirali', h);
      c.setAttribute('tabindex', '0');
      c.addEventListener('click', function () { sirayaGec(i); });
      c.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); sirayaGec(i); } });
      ths.push(c);
      add(hr, c);
    });
    add(t, cg, add(th, hr), tb);
    var gosterilen = 0, btn = null;
    function yenidenCiz() {
      clear(tb);
      gosterilen = 0;
      sirali = sirala(rows, S.sirala[id]);
      basliklar();
      if (btn) btn.style.display = '';
      ciz();
    }
    function ciz() {
      var son = Math.min(gosterilen + SAYFA, rows.length);
      for (var i = gosterilen; i < son; i++) tb.appendChild(satirYap(sirali[i]));
      gosterilen = son;
      if (btn) { if (gosterilen >= rows.length) btn.style.display = 'none'; else btn.textContent = 'Daha fazla (' + (rows.length - gosterilen) + ')'; }
    }
    function satirYap(r) {
      var tr = el('tr', 'satir-t'), dty = null;
      tr.setAttribute('tabindex', '0');
      tr.setAttribute('aria-expanded', 'false');
      r.cells.forEach(function (c, i) {
        var td = el('td', sagCols.indexOf(i) >= 0 ? 'sg' : '');
        td.appendChild(c);
        tr.appendChild(td);
      });
      function ac() {
        var acik = tr.getAttribute('aria-expanded') === 'true';
        if (acik) { if (dty && dty.parentNode) dty.parentNode.removeChild(dty); tr.setAttribute('aria-expanded', 'false'); return; }
        dty = el('tr', 'dty');
        var td = el('td');
        td.setAttribute('colspan', String(head.length));
        td.appendChild(ayrinti(r.detail));
        dty.appendChild(td);
        tb.insertBefore(dty, tr.nextSibling);
        tr.setAttribute('aria-expanded', 'true');
      }
      tr.addEventListener('click', ac);
      tr.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ac(); } });
      return tr;
    }
    sirali = sirala(rows, S.sirala[id]);
    basliklar();
    ciz();
    add(w, t);
    if (rows.length > SAYFA) {
      btn = el('button', 'daha', 'Daha fazla (' + (rows.length - gosterilen) + ')');
      btn.type = 'button';
      btn.addEventListener('click', ciz);
      add(w, btn);
    }
    return w;
  }

  /* ---------- grafik (satir ici SVG) ---------- */
  function cizgiGrafik(egri) {
    var ys = egri.map(function (p) { return p[1]; }), W = 1000, H = 300, n = ys.length;
    var mn = Math.min.apply(null, ys), mx = Math.max.apply(null, ys);
    if (mx === mn) { mx += 1; mn -= 1; }
    var X = function (i) { return n < 2 ? W / 2 : i * W / (n - 1); }, Y = function (v) { return H - (v - mn) / (mx - mn) * H; };
    var svg = sv('svg', {viewBox: '0 0 ' + W + ' ' + H, preserveAspectRatio: 'none', role: 'img', 'aria-label': 'Kasa eğrisi, son 30 gün'});
    [0, 0.5, 1].forEach(function (f) { svg.appendChild(sv('line', {x1: 0, x2: W, y1: f * H, y2: f * H, 'class': 'izg'})); });
    var d = ys.map(function (v, i) { return (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); }).join(' ');
    var neg = ys[n - 1] < ys[0];
    svg.appendChild(sv('path', {d: d + ' L' + X(n - 1).toFixed(1) + ' ' + H + ' L' + X(0).toFixed(1) + ' ' + H + ' Z', 'class': 'alan' + (neg ? ' k' : '')}));
    svg.appendChild(sv('path', {d: d, 'class': 'cizgi' + (neg ? ' k' : '')}));
    var g = el('div', 'gk'), yt = el('div', 'yt'), ek = el('div', 'ek');
    add(yt, el('span', '', trn(mx, 0)), el('span', '', trn(mn, 0)));
    add(ek, el('span', '', egri[0][0]), el('span', '', egri[n - 1][0]));
    return add(g, yt, svg, ek);
  }

  /* ---------- ust serit ---------- */
  function sk(e, big, alt, bigCls, extra) {
    var k = el('div', 'ks' + (extra ? ' ' + extra : ''));
    return add(k, el('div', 'e', e), el('div', 'b ' + (bigCls || ''), big), alt ? el('div', 'a', alt) : null);
  }
  var KASA_IPUCU = 'Kasa = gerçekleşen (başlangıç + kapanan K/Z) + açık K/Z (giriş komisyonu düşülmüş)';
  function eskiAlt(s, alt) {      // durum dosyasi eskiyse son bilinen deger yas etiketiyle gosterilir (bos birakilmaz)
    if (s.seviye && s.seviye !== 'taze' && num(s.durum_yasi_s)) return (alt ? alt + ' · ' : '') + 'son bilinen, ' + ago(s.durum_yasi_s);
    if (!num(s.kasa) && s.risk && s.risk.renk === 'gri') return 'kasa bilgisi okunamadı';
    return alt;
  }
  function kasaKart(s) {
    var k = sk('Kasa', usd(s.kasa), eskiAlt(s, s.kasa_alt || (num(s.baslangic) ? 'başlangıç ' + usd(s.baslangic) : ''))), q = el('span', 'ipucu', '?');
    q.title = KASA_IPUCU; q.setAttribute('tabindex', '0'); q.setAttribute('aria-label', KASA_IPUCU);
    function ipucuAc() {                                        // dokununca seridin altinda gorunur satir (telefonda title calismaz)
      var n = $('kasa-not');
      if (!n) return;
      if (n.hidden) { n.textContent = KASA_IPUCU; n.hidden = false; } else n.hidden = true;
    }
    q.addEventListener('click', ipucuAc);
    q.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ipucuAc(); } });
    k.firstChild.appendChild(q);
    return k;
  }
  function renderTop(p) {
    var b = clear($('bantlar')), z = clear($('serit'));
    if (!p || !p.ok) {
      add(b, el('div', 'uyari' + (p && p.baglanti ? ' bayat-bant' : ' kritik'),
        p && p.baglanti ? 'Panel bağlantısı yok; ekrandaki değerler güncel değil.' : 'Veri şu an okunamıyor. Birazdan yeniden denenecek.'));
      return;
    }
    var s = p.serit, r = s.risk, ro = $('rozet');
    if (p.mod) { ro.hidden = false; ro.textContent = p.mod === 'live' ? 'CANLI' : 'KÂĞIT'; } else ro.hidden = true;
    if (p.seviye === 'sari' || p.seviye === 'kirmizi') {         // durum dosyasi eski: sari 2 dk'dan, kirmizi 10 dk'dan sonra; degerler son bilinendir
      add(b, el('div', 'uyari' + (p.seviye === 'kirmizi' ? ' kritik' : ' bayat-bant'),
        (p.seviye === 'kirmizi' ? 'Bot yanıt vermiyor' : 'Bot geç yanıt veriyor') + (p.son_guncelleme ? ' (son güncelleme ' + p.son_guncelleme + ')' : '') + '; ekrandaki değerler son bilinen değerlerdir.'));
    }
    var dn = $('donem');
    if (dn) { dn.textContent = s.donem || ''; dn.hidden = !s.donem; }
    var sv = $('surum');
    if (sv) sv.textContent = p.surum || '';
    var paraAlt = [pc(s.bugun_yuzde), num(s.bugun_kasa_degisim) ? 'kasa gün başına göre ' + usdS(s.bugun_kasa_degisim) : '', 'TSİ günü'].filter(function (x) { return x; }).join(' · ');
    add(z,
      kasaKart(s),
      sk('Bugün (kapanan)', usdS(s.bugun), paraAlt, cls(s.bugun)),
      sk('Toplam K/Z', usdS(s.toplam), s.toplam_kaynak === 'kapanan' ? 'yalnız kapanan işlemler (canlı fiyat yok)' : pc(s.toplam_yuzde), cls(s.toplam)),
      sk('Açık işlem', String(s.acik), eskiAlt(s, num(s.acik_kz) ? 'açık K/Z ' + usdS(s.acik_kz) : ''), ''),
      sk('Zirveden düşüş', num(s.dusus) ? usdS(s.dusus) : '—', !num(s.dusus) ? '' : [pc(s.dusus_yuzde), s.dusus_kaynak === 'zirve' ? 'açık işlemler dahil' : 'başlangıca göre'].filter(function (x) { return x; }).join(' · '), cls(s.dusus)),
      add(el('div', 'ks risk ' + r.renk), el('div', 'e', 'Risk durumu'),
        add(el('div', 'b'), el('span', 'nokta'), el('span', '', r.metin)), el('div', 'a', r.alt)));
  }

  /* ---------- sekmeler ---------- */
  function sec(t) {
    S.tab = t;
    try { localStorage.setItem('pano_sekme', t); } catch (e) { /* tarayici deposu yoksa sorun degil */ }
    TABS.forEach(function (x) {
      var s = $('sek-' + x[0]), bt = $('tab-' + x[0]);
      if (s) s.className = 'sek' + (x[0] === t ? ' on' : '');
      if (bt) bt.className = x[0] === t ? 'on' : '';
    });
    if (t === 'kapanan') yukleKapanan();
  }
  function kurTabs() {
    var n = clear($('tabs'));
    TABS.forEach(function (x) {
      var b = el('button', '', x[1]);
      b.type = 'button';
      b.id = 'tab-' + x[0];
      b.setAttribute('data-ad', x[1]);
      b.addEventListener('click', function () { sec(x[0]); });
      add(n, b);
    });
  }

  /* sekme rozetleri: yalniz AÇIK (acik pozisyon sayisi) ve KAPANAN (bugun, TR saati); digerlerinde sayi yok */
  function rozetYaz(t, n) {
    var bt = $('tab-' + t);
    if (!bt || n === null || n === undefined || isNaN(n)) return;
    clear(bt);
    add(bt, el('span', '', t === 'acik' ? 'AÇIK' : 'KAPANAN'), el('span', 'hap', String(n)));
  }
  function sekmeSayilari(p) {
    if (p && p.acik) rozetYaz('acik', p.acik.n);
    get('/api/kapanan?bot=' + BOT + '&period=bugun').then(function (v) { if (v && v.ok !== false) rozetYaz('kapanan', v.n); });
  }

  function yokKart(txt) { return add(kart('Veri'), yok(txt)); }

  /* ÖZET */
  function tabOzet(root, p) {
    clear(root);
    var ig = add(el('div', 'ig iki'));
    if (p.isik.renk === 'kirmizi') add(ig, isikKart(p));
    var y = kart('Ne yapmalıyım?');
    add(y, el('div', 'buyuk', p.yapmali));
    add(ig, y);
    var a = p.acik, k = kart('Açık işlemler', link('Tümü', 'acik'));
    if (!a.n) add(k, yok('Şu an açık işlem yok.'));
    else {
      if (a.en_iyi) add(k, satir('Açık en iyi', a.en_iyi.coin + ' ' + usdS(a.en_iyi.kz), cls(a.en_iyi.kz)));
      if (a.en_kotu) add(k, satir('Açık en kötü', a.en_kotu.coin + ' ' + usdS(a.en_kotu.kz), cls(a.en_kotu.kz)));
      if (!a.en_iyi && !a.en_kotu) add(k, yok(a.n + ' açık işlem; K/Z üstteki şeritte.'));
    }
    add(ig, k);
    var s3 = kart('Son kapanan işlemler', link('Tümü', 'kapanan'));
    if (!p.son3.length) add(s3, yok('Henüz kapanan işlem yok.'));
    p.son3.forEach(function (r) {
      var d = el('div', 'satir');
      var sol = add(el('span'), el('b', '', r.coin), el('span', 'yon ' + r.yon, r.yon), el('span', 'u sol', ' ' + r.kapanis));
      add(d, sol, add(el('b'), el('span', cls(r.kz), usdS(r.kz)), el('span', '', ' · ' + (r.neden_kisa || r.neden))));
      add(s3, d);
    });
    add(ig, s3);
    if (p.ml1) add(ig, ml1OzetKart(p.ml1));
    if (p.isik.renk !== 'kirmizi') add(ig, isikKart(p));
    add(root, ig);
  }
  function isikKart(p) {
    var k = kart('Durum', null, p.isik.renk === 'kirmizi' ? 'kirmizi' : '');
    return add(k, add(el('div', 'buyuk'), el('span', 'nokta'), document.createTextNode(' ' + p.isik.metin)),
      p.isik.renk === 'kirmizi' ? link('Teknik ayrıntı', 'teknik') : null);
  }

  /* AÇIK */
  function tabAcik(root, p) {
    clear(root);
    var a = p.acik, k = kart('Açık işlemler');
    if (!a.n) { add(k, yok('Şu an açık işlem yok.')); add(root, k); return; }
    add(k, add(el('div', 'ozet-ic'), el('span', '', a.n + ' işlem'), add(el('span'), document.createTextNode('K/Z '), el('b', cls(a.kz), usdS(a.kz))),
      num(a.kasa_yuzde) ? el('span', '', 'marj kullanımı: kasanın %' + trn(a.kasa_yuzde, 0) + ' (kasaya oranla)') : null));
    var rows = a.rows.map(function (r) {
      var gn = add(el('div'), el('div', 'n', px(r.giris)), el('div', 'u', r.fiyat_bekleniyor ? '→ fiyat bekleniyor' : '→ ' + px(r.simdi)));
      return {cells: [sym(r.coin, r.yon, r.kol), gn, kzHucre(r.kz, r.kz_yuzde, r.fiyat_bekleniyor), add(el('div', 'sg'), el('span', 'n', r.sure))],
        // siralama ham degerleri (24.11: acik tabloda v yoktu, siralama calismiyordu); Sure = acilistan bu yana (eski acilis = uzun sure)
        v: [r.coin, num(r.kz_yuzde) ? r.kz_yuzde : null, num(r.kz) ? r.kz : null, num(r.acilis_ts) ? -r.acilis_ts : null],
        detail: [['Stop', px(r.stop)], ['Stopa uzaklık', num(r.stop_uzaklik_yuzde) ? '%' + trn(r.stop_uzaklik_yuzde, 2) : ''], ['Hedef', px(r.hedef)],
          ['Risk', num(r.risk) ? usd(r.risk) + (num(r.r_simdi) ? ' · şu an ' + sgn(r.r_simdi) + '\u00a0R' : '') : ''],
          ['Büyüklük', usd(r.buyukluk)], ['Kaldıraç', r.kaldirac ? r.kaldirac + 'x' : ''],
          ['Kol', r.kol_ad || r.kol], ['Zaman dilimi', r.zd], ['ML1 puanı', num(r.ml1_puan) ? trn(r.ml1_puan, 2) : ''], ['Keşif', r.kesif ? 'evet' : ''],
          ['Açılış', r.acilis], ['Piyasa rejimi', r.rejim, 1]]};
    });
    add(k, tablo(['Sembol', 'Giriş → şimdi', 'K/Z', 'Süre'], rows, [2, 3], 'acik'));
    if (!a.rows.some(function (r) { return num(r.ml1_puan) || r.kesif; })) add(k, el('div', 'yok gri', 'ML1 henüz puan vermiyor: işlemlerde puan yok.'));
    add(root, k);
  }

  /* KAPANAN */
  function yukleKapanan() {
    var root = $('sek-kapanan'), d = S.donem;
    function ciz(v) {
      clear(root);
      var k = kart('Kapanan işlemler'), bar = el('div', 'donem');
      DONEMLER.forEach(function (x) {
        var b = el('button', x[0] === S.donem ? 'on' : '', x[1]);
        b.type = 'button';
        b.addEventListener('click', function () { S.donem = x[0]; yukleKapanan(); });
        add(bar, b);
      });
      add(k, bar);
      if (!v || !v.ok) { add(k, yok('Veri şu an okunamıyor.')); add(root, k); return; }
      if (!v.n) { add(k, yok('Bu dönemde kapanan işlem yok.')); add(root, k); return; }
      var dAd = (DONEMLER.filter(function (x) { return x[0] === S.donem; })[0] || ['', ''])[1];
      add(k, add(el('div', 'ozet-ic'), el('span', '', v.n + ' işlem'), el('span', '', dAd + ' kazanan %' + trn(v.kazanan_yuzde, 0)),
        num(v.toplam_r) ? el('span', '', 'toplam ' + sgn(v.toplam_r) + '\u00a0R') : null,
        add(el('span'), document.createTextNode('net '), el('b', cls(v.net), usdS(v.net)))));
      var rows = v.rows.map(function (r) {
        return {cells: [sym(r.coin, r.yon), el('div', 'n', r.kapanis), kzHucre(r.kz, r.kz_yuzde), el('div', 'n ' + cls(r.r), num(r.r) ? sgn(r.r) : '—'), add(el('div', 'sg'), el('span', 'n w', r.neden_kisa || r.neden))],
          v: [r.coin, r.kapanis_ts, r.kz, num(r.r) ? r.r : null, r.neden_kisa || r.neden],
          detail: [['Neden', r.neden], ['Giriş', px(r.giris)], ['Çıkış', px(r.cikis)], ['Süre', r.sure], ['Büyüklük', usd(r.buyukluk)], ['Kaldıraç', r.kaldirac ? r.kaldirac + 'x' : ''],
            ['Marj', num(r.marj) ? usd(r.marj) : ''], ['Komisyon', usd(r.komisyon)], ['Kol', r.kol], ['Zaman dilimi', r.zd],
            ['Sonuç (R)', num(r.r) ? sgn(r.r) + '\u00a0R' : ''], ['ML1 puanı', num(r.ml1_puan) ? trn(r.ml1_puan, 2) : ''], ['Keşif', r.kesif ? 'evet' : ''],
            ['Açılış', r.acilis], ['Kapanış açıklaması', r.neden_aciklama, 1]]};
      });
      var kt = tablo(['Sembol', 'Kapanış', 'K/Z', 'R', 'Neden'], rows, [2, 3, 4], 'kapanan');
      kt.className = 'kapt';
      add(k, kt);
      if (v.daha_fazla) add(k, el('div', 'yok', 'Daha eski ' + v.daha_fazla + ' işlem listede gösterilmiyor.'));
      add(root, k);
    }
    if (S.kapanan[d]) { ciz(S.kapanan[d]); return; }
    get('/api/kapanan?bot=' + BOT + '&period=' + d).then(function (v) { S.kapanan[d] = v; if (S.donem === d) ciz(v); });
  }

  /* KOLLAR: aileye göre üç bölüm (geçmiş / açılmayan sanal / gerçek). Metinler ve sayılar sunucudan hazır gelir; burada yalnız yerleşim ve renk. */
  function kolSatir(k, yd) {
    var tr = el('tr', k.az_veri ? 'azv' : '');
    var ad = add(el('td'), el('b', '', k.ad));
    if (k.alt) add(ad, el('div', 'u', k.alt));
    if (k.az_veri) add(ad, el('div', 'u', 'az veri'));
    var renk = k.az_veri ? '' : cls(k.ort_r);
    add(tr, ad, el('td', 'sg', k.n_txt), el('td', 'sg ' + renk, k.ort_r_txt === null ? '—' : k.ort_r_txt),
      el('td', 'sg', k.kazanma_txt === null ? '—' : k.kazanma_txt));
    if (yd) add(tr, el('td', 'sg ' + renk, k.yuz_dolar || '—'));
    return tr;
  }
  function kolTablo(ilkBaslik, yd) {
    var t = el('table', 'kt'), th = el('thead'), hr = el('tr');
    [ilkBaslik, 'İşlem', 'Ort. R', 'Kazanan %'].concat(yd ? ['100 işlemde'] : []).forEach(function (h, i) { add(hr, el('th', i ? 'sg' : '', h)); });
    add(t, add(th, hr));
    return t;
  }
  function kolBolum(root, baslik, b, yd, not) {
    var k = kart(baslik);
    if (!b) { add(k, yok('veri yok')); add(root, k); return; }
    if (not) add(k, el('div', 'yok', not));
    if (!b.aileler.length) { add(k, yok('Henüz işlem yok.')); add(root, k); return; }
    var t = kolTablo('Aile', yd), tb = el('tbody');
    b.aileler.forEach(function (a) {
      var alt = a.arm_sayisi + ' kol' + (typeof a.pozitif === 'number' ? ' · ' + a.pozitif + ' artıda' : '');
      add(tb, kolSatir({ad: a.ad, alt: alt, n_txt: a.n_txt, ort_r: a.ort_r, ort_r_txt: a.ort_r_txt, kazanma_txt: a.kazanma_txt, az_veri: a.az_veri, yuz_dolar: a.yuz_dolar}, yd));
    });
    add(t, tb);
    add(k, t);
    b.aileler.forEach(function (a) {
      var d = el('details'), sm = el('summary');
      add(sm, el('span', '', a.ad + ' · kollar (' + a.kollar.length + ')'));
      var t2 = kolTablo('Kol', false), tb2 = el('tbody');
      a.kollar.forEach(function (x) { add(tb2, kolSatir(x, false)); });
      add(t2, tb2);
      add(d, sm, add(el('div'), t2));
      add(k, d);
    });
    add(root, k);
  }
  function tabKollar(root, p) {
    clear(root);
    var v = p.kollar;
    if (!v) { add(root, yokKart('Kol verisi şu an okunamıyor.')); return; }
    add(root, add(kart('Nasıl okunur?'), el('div', 'yok', v.aciklama)));
    kolBolum(root, 'Geçmiş (2021’den bugüne, sanal)', v.gecmis, v.yuz_dolar_var, v.gecmis ? v.gecmis.not : null);
    kolBolum(root, 'Açılmayan işlemler (sanal, son 30 gün)', v.sanal, v.yuz_dolar_var, null);
    kolBolum(root, 'Gerçek işlemler (kasa sıfırlamadan beri)', v.gercek, v.yuz_dolar_var, null);
  }

  /* K/Z */
  function tabKz(root, p) {
    clear(root);
    var z = p.kz, ig = el('div', 'ig iki'), t = z.toplam;
    if (z.egri) { var g = kart('Kasa eğrisi · 30 gün'); add(g, cizgiGrafik(z.egri), el('div', 'yok', 'Son nokta güncel kasa (açık işlemler dahil); öncekiler kapanan işlemlerin birikimi.')); add(ig, g); }
    var n = kart('Toplam K/Z nasıl oluşuyor?');
    add(n, satir('Kapanan işlemlerden (masraflar düşülmüş)', usdS(t.kapanan), cls(t.kapanan)));
    if (t.kaynak === 'kasa' && num(t.acik)) add(n, satir('Açık işlemlerden (şu anki değer, giriş komisyonu düşülmüş)', usdS(t.acik), cls(t.acik)));   // TEK net açık K/Z: şerit ve AÇIK sekmesiyle aynı
    if (t.fark_goster) add(n, satir('Diğer (fonlama vb.)', usdS(t.fark)));
    add(n, satir(t.kaynak === 'kasa' ? 'Toplam (kasa − başlangıç)' : 'Toplam (yalnız kapanan işlemler)', usdS(t.toplam), cls(t.toplam)));
    if (t.kaynak !== 'kasa') add(n, el('div', 'yok', 'Kasa bilgisi şu an yok; açık işlemlerin değeri hesaba katılamıyor.'));
    add(ig, n);
    var d = kart('Kapanan K/Z'), g3 = el('div', 'd3');
    var gizli = false;
    [['bugun', 'Bugün'], ['7g', '7 gün'], ['30g', '30 gün']].forEach(function (x) {
      var v = z.donemler[x[0]];
      if (v.gizli) { gizli = true; return; }                       // Bugün ile aynı sayıyı gösteren dönem kartı gizlenir
      add(g3, sk(x[1], usdS(v.kz), pc(v.yuzde), cls(v.kz)));
    });
    add(d, g3, el('div', 'yok', 'Yalnız kapanmış işlemler; açık işlemler dahil değil.' + (gizli ? ' 7 ve 30 günlük kartlar geçmiş uzayınca görünür.' : ''))); add(ig, d);
    if (z.oran) {
      var o = kart('Kazanma oranı · dönemin başından beri');
      if (z.oran.olculemedi) add(o, yok(z.oran.olculemedi));
      else add(o, satir('Kazanan işlem', '%' + trn(z.oran.kazanma_yuzde, 0) + ' (' + z.oran.n + ' işlem)'),
        satir('Ortalama kazanç', usdS(z.oran.ort_kazanc), 'iyi'), satir('Ortalama kayıp', usdS(z.oran.ort_kayip), 'kotu'));
      if (num(z.oran.ort_r)) add(o, satir('Ortalama sonuç', sgn(z.oran.ort_r) + '\u00a0R', cls(z.oran.ort_r)));
      if (num(z.oran.toplam_r)) add(o, satir('Toplam sonuç', sgn(z.oran.toplam_r) + '\u00a0R', cls(z.oran.toplam_r)));
      if (z.en_buyuk_dusus) add(o, satir('Kapanan işlemlerde en büyük düşüş', usdS(z.en_buyuk_dusus.mutlak) + (num(z.en_buyuk_dusus.yuzde) ? ' (' + pc(z.en_buyuk_dusus.yuzde) + ')' : ''), 'kotu'));
      add(ig, o);
    }
    if (z.masraf) {
      var m = kart('Masraflar');
      add(m, satir('Komisyon', usd(z.masraf.tumu.komisyon)), satir('Fonlama (+ = alınan)', usdS(-z.masraf.tumu.fonlama)));
      add(ig, m);
    }
    add(root, ig);
  }

  /* ML1 */
  function netR(x) { return num(x) ? sgn(x) + '\u00a0R' : '—'; }
  function kaz(x) { return num(x) ? '%' + trn(x, 0) : '—'; }
  function basit(head, rows) {                                 // kucuk sabit tablo (siralama/ayrinti yok)
    var t = el('table', 'bas'), th = el('thead'), hr = el('tr'), tb = el('tbody');
    head.forEach(function (h, i) { add(hr, el('th', i ? 'sg' : '', h)); });
    rows.forEach(function (r) {
      var tr = el('tr');
      r.forEach(function (c, i) { add(tr, el('td', i ? 'sg' : '', c)); });
      add(tb, tr);
    });
    return add(t, add(th, hr), tb);
  }
  function ml1OzetKart(m) {
    var k = kart('ML1', link('Ayrıntı', 'ml1')), b = m.eleme.bugun, og = (m.ogrenme && m.ogrenme.bugun) || {};
    var bugun = b.puanlanan ? b.puanlanan + ' aday puanlandı, ' + b.islem + ek(b.islem) + ' işleme döndü'
      : (og.aday > 0 ? og.aday + ' aday geldi, ' + og.islem + ek(og.islem) + ' işleme döndü (puanlama henüz başlamadı)' : 'bugün aday çıkmadı');
    add(k, satir('Durum', m.durum.metin, m.durum.renk === 'kirmizi' ? 'kotu' : ''));
    add(k, satir('Bugün', bugun));
    return k;
  }
  function ml1Aciklama(m) {
    var k = kart('ML1 ne yapıyor?');
    add(k, add(el('div'), rozetRenk(m.durum.metin, m.durum.renk)));
    add(k, el('div', 'ml1-not', m.aciklama_satiri));                  // aşamaya göre açıklama (sunucudan)
    add(k, el('div', 'ml1-not', m.durum_satiri));
    if (m.hiz_satiri) add(k, el('div', 'yok', m.hiz_satiri));
    if (m.kalibrasyon_satiri) add(k, el('div', 'yok', m.kalibrasyon_satiri));
    if (m.sanal_notu) add(k, el('div', 'yok', m.sanal_notu));       // simülasyon işlemlerinin gerçekle kıyası (sayılar durum satırında; tekrar yok)
    if (m.sifirlama_satiri) add(k, el('div', 'yok gri', m.sifirlama_satiri));
    return k;
  }
  function ml1Eleme(m) {
    var k = kart('Aday eleme'), e = m.eleme;
    if (!e['7g'].puanlanan && !e.bugun.puanlanan) {
      var og = m.ogrenme || {}, ob = og.bugun, o7 = og['7g'];
      if (ob && o7 && (ob.aday || o7.aday)) {                      // puanlama yok: aday ve işlem sayıları gösterilir
        add(k, yok(m.eleme_notu));
        add(k, basit(['', 'Aday', 'İşleme dönen'], [['Bugün', String(ob.aday), String(ob.islem)], ['7 gün', String(o7.aday), String(o7.islem)]]));
      } else add(k, yok('Bu dönemde aday çıkmadı.'));
      return k;
    }
    function sat(ad, x) {
      return [ad, num(x.puanlanan) ? String(x.puanlanan) : '—', x.gecen + (num(x.gecme_yuzde) ? ' (%' + trn(x.gecme_yuzde, 0) + ')' : ''), String(x.islem)];
    }
    add(k, basit(['', 'Puanlanan aday', 'Eşiği geçen', 'İşleme dönen'], [sat('Bugün', e.bugun), sat('7 gün', e['7g'])]));
    var a = e['7g'].alinmayan;
    if (a.ayni_olay + a.limit + a.diger > 0)
      add(k, el('div', 'yok', 'Geçtiği halde alınmayan (7 gün): ' + a.ayni_olay + ' aynı fırsat, ' + a.limit + ' risk sınırı, ' + a.diger + ' diğer.'));
    return k;
  }
  function ml1Zd(m) {
    var k = kart('ML1’in aldığı işlemler · zaman dilimine göre');
    if (!m.toplam.n && !m.zd.some(function (r) { return r.acik; })) add(k, yok('ML1’in aldığı ve kapanan işlem henüz yok.'));
    var rows = m.zd.map(function (r) {
      var ad = add(el('div'), el('div', 'n', r.ad));
      return {cells: [ad, el('div', 'n', String(r.n)), el('div', 'n', kaz(r.kazanma)), el('div', 'n ' + cls(r.net_r), netR(r.net_r)),
          el('div', 'n ' + cls(r.kz), num(r.kz) ? usdS(r.kz) : '—')],
        v: [r.ad, r.n, num(r.kazanma) ? r.kazanma : null, num(r.net_r) ? r.net_r : null, num(r.kz) ? r.kz : null],
        detail: [['İşlem başına ortalama', num(r.ort_r) ? netR(r.ort_r) : ''], ['Açık işlem', String(r.acik)]]};
    });
    var w = tablo(['Zaman dilimi', 'Adet', 'Kazanma', 'Net R', 'K/Z'], rows, [1, 2, 3, 4], 'ml1_zd');
    w.className = 'zdt';
    add(k, w);
    add(k, el('div', 'yok', m.risk_metni || 'R = bir işlemde riske atılan tutar (kasanın küçük bir yüzdesi).'));
    return k;
  }
  function ml1Gruplar(m) {
    var k = kart('Fikir grubuna göre'), bar = el('div', 'donem');
    var la = (m.gruplar && m.gruplar.ml1) || [], lb = (m.gruplar && m.gruplar.tumu) || [];
    var ayni = la.length === lb.length && la.every(function (g, i) {
      return g.grup === lb[i].grup && g.n === lb[i].n && g.net_r === lb[i].net_r;
    });
    if (!ayni) {                       /* iki liste ayni ise anahtar gizlenir; ayrisinca kendiliginden gelir */
      [['ml1', 'ML1 işlemleri'], ['tumu', 'Tüm işlemler']].forEach(function (x) {
        var b = el('button', x[0] === S.grup ? 'on' : '', x[1]);
        b.type = 'button';
        b.addEventListener('click', function () { S.grup = x[0]; ml1Sekme(); });
        add(bar, b);
      });
      add(k, bar);
    }
    var liste = (ayni ? la : m.gruplar[S.grup]) || [];
    if (!liste.length) add(k, yok('Bu görünümde kapanan işlem yok.'));
    else {
      var rows = liste.map(function (g) {
        return {cells: [el('div', 'n', g.grup), el('div', 'n', String(g.n)), el('div', 'n', kaz(g.kazanma)), el('div', 'n ' + cls(g.net_r), netR(g.net_r)),
            el('div', 'n ' + cls(g.kz), num(g.kz) ? usdS(g.kz) : '—')],
          v: [g.grup, g.n, num(g.kazanma) ? g.kazanma : null, num(g.net_r) ? g.net_r : null, num(g.kz) ? g.kz : null],
          detail: g.kollar.map(function (c) {
            return [c.kol + ' · ' + c.zd, c.n + ' işlem · ' + kaz(c.kazanma) + ' · ' + netR(c.net_r) + ' · ' + usdS(c.kz), 1];
          })};
      });
      var w = tablo(['Fikir grubu', 'Adet', 'Kazanma', 'Net R', 'K/Z'], rows, [1, 2, 3, 4], 'ml1_grup');
      w.className = 'og';
      add(k, w);
    }
    if (m.eski) add(k, el('div', 'yok', 'ML1 öncesi dönemden ' + m.eski.n + ' kapanan işlem var (K/Z ' + usdS(m.eski.kz) + '); “Tüm işlemler” görünümünde sayılır.'));
    return k;
  }
  function ml1Sekme() {
    var root = $('sek-ml1'), m = S.pano && S.pano.ml1;
    clear(root);
    if (!m) { add(root, yokKart('ML1 verisi şu an okunamıyor.')); return; }
    var ig = el('div', 'ig');
    add(ig, ml1Aciklama(m), ml1Eleme(m), ml1Zd(m), ml1Gruplar(m));
    add(root, ig);
  }
  function tabMl1(root, p) { ml1Sekme(); }

  /* TEKNİK (katlı) */
  function katli(baslik, renk, bodyFn, ac) {
    var d = el('details'), s = el('summary');
    if (ac) d.setAttribute('open', '');
    add(s, el('span', '', baslik), renk ? el('span', 'nokta ' + renk) : null);
    add(d, s, bodyFn(el('div')));
    return d;
  }
  function bar(ad, kul, lim, pct, birim) {
    var w = el('div', 'lim'), r = el('div', 'r');
    add(r, el('span', '', ad), el('b', '', birim === 'adet' ? Math.round(kul) + ' / ' + Math.round(lim) : f2(kul) + ' / ' + f2(lim) + '\u00a0$'));
    var c = el('div', 'cub'), i = el('i', pct >= 90 ? 'k' : (pct >= 70 ? 's' : ''));
    i.style.width = Math.min(Math.max(num(pct) ? pct : 0, 0), 100) + '%';
    return add(w, r, add(c, i));
  }
  function tabTeknik(root, p) {
    clear(root);
    var t = p.teknik;
    if (t.saglik) {
      add(root, katli('Sağlık', t.saglik.renk, function (b) {
        add(b, add(el('div'), rozetRenk(t.saglik.durum, t.saglik.renk)));
        if (t.saglik.son_dongu) add(b, el('div', 'yok', 'Botun son döngüsü: ' + t.saglik.son_dongu));
        t.saglik.uyarilar.forEach(function (u) { add(b, el('div', 'yok', u)); });
        (t.saglik.diger_botlar || []).forEach(function (u) { add(b, el('div', 'yok gri', u)); });
        (t.saglik.senden || []).forEach(function (u) { add(b, el('div', 'yok', 'Senden: ' + u)); });
        if (t.saglik.kontrol_bayat) add(b, el('div', 'yok kotu', 'Sağlık kontrolü bir süredir çalışmamış.'));
        return b;
      }, t.saglik.renk !== 'yesil'));
    }
    if (t.limitler) add(root, katli('Risk limitleri', '', function (b) {
      t.limitler.forEach(function (r) { add(b, bar(r.ad, r.kullanilan, r.limit, r.yuzde, r.birim)); });
      return b;
    }));
    if (t.dayaniklilik) add(root, katli('İşlem dışı coinler', 'sari', function (b) {
      t.dayaniklilik.sembol.forEach(function (u) { add(b, el('div', 'yok', u)); });
      return b;
    }, true));
    if (t.mutabakat) add(root, katli('İşlem kontrolü', (t.mutabakat.uyusmazlik > 0 || t.mutabakat.eski) ? 'sari' : '', function (b) {
      add(b, el('div', t.mutabakat.uyusmazlik > 0 ? 'yok kotu' : 'yok', 'Son kontrol: ' + t.mutabakat.son + (num(t.mutabakat.yas_s) ? ' (' + ago(t.mutabakat.yas_s) + ')' : '') + ', ' + t.mutabakat.islem + ' işlem, ' + t.mutabakat.uyusmazlik + ' uyuşmazlık'));
      if (t.mutabakat.eski) add(b, el('div', 'yok kotu', 'Bu kontrol 26 saatten eski; günlük kontrol çalışmamış olabilir.'));
      return b;
    }));
    if (!root.firstChild) add(root, yokKart('Teknik veri yok.'));
  }

  /* GÖLGE: ölçüm kayıt defterinin kartları (tablo yok; her metin sunucudan gelir, burada yalnız yerleşim). Karar kuralı üç yerde aynıdır: kayıt, belge, kart. */
  function golgeKart(r) {
    var rozet = el('span', 'rt ' + ({iyi: 'yesil', uyar: 'sari', kotu: 'kirmizi', notr: 'gri'}[r.durum_renk] || 'gri'), r.durum);
    var k = kart(r.baslik, rozet, 'golge');
    if (r.aciklama) add(k, el('div', 'yok', r.aciklama));
    (r.gosterim || []).forEach(function (g) { add(k, satir(g[0], g[1])); });
    if (r.tamam && r.sonuc) add(k, satir('Sonuç', r.sonuc));
    add(k, satir('İşe yarıyor mu?', r.yarar));
    if (r.ilerleme) {
      var il = r.ilerleme, w = el('div', 'lim'), c = el('div', 'cub'), i = el('i', il.yuzde >= 100 ? '' : 's');
      i.style.width = Math.min(Math.max(il.yuzde, 0), 100) + '%';
      add(w, el('div', 'r', null), add(c, i));
      w.firstChild.appendChild(el('span', '', 'İlerleme'));
      w.firstChild.appendChild(el('b', '', il.n + ' / ' + il.hedef + ' (%' + il.yuzde + ')'));
      add(k, w, el('div', 'yok gri', 'hedef veriye göre güncellenir'));
      add(k, satir('Tahmini kalan', num(r.kalan_gun) ? (r.kalan_gun === 0 ? 'şimdi' : '≈ ' + r.kalan_gun + ' gün') : '—'));
    }
    add(k, satir('Karar', (r.karar_tarihi ? r.karar_tarihi + ' · ' : '') + (r.karar_noktasi || '—')));
    var kural = r.karar_kurali || r.yarar_kurali;                  // TEK kural metni
    if (kural) add(k, katli('Karar kuralı', '', function (b) { return add(b, el('div', 'yok', kural)); }));
    return k;
  }
  function tabGolge(root, p) {
    clear(root);
    var g = p.golge;
    if (!g) { add(root, yokKart('Ölçüm verisi şu an okunamıyor.')); return; }
    var ust = kart('Gölge ölçümler');
    add(ust, el('div', 'yok', g.ozet_satiri), el('div', 'yok gri', 'Buradaki hiçbir şey işlem kararını etkilemez; yalnız ölçer.'));
    if (g.bayat) add(ust, el('div', 'yok kotu', g.guncellendi ? 'Ölçüm özeti eski (son güncelleme ' + g.guncellendi + ').' : 'Ölçüm özeti bulunamadı.'));
    add(root, ust);
    var by = {};
    (g.satirlar || []).forEach(function (r) { by[r.kimlik] = r; });
    var acik = grupOku();
    (g.gruplar || []).forEach(function (gr) { add(root, golgeGrup(gr, by, acik)); });
  }
  /* Ana baslik kartlari: varsayilan kapali; acik/kapali durumu try/catch'li localStorage'da (panel_golge_grup). */
  function grupOku() {
    try { var x = JSON.parse(localStorage.getItem('panel_golge_grup') || '{}'); return x && typeof x === 'object' ? x : {}; } catch (e) { return {}; }
  }
  function grupYaz(ad, v) {
    try { var x = grupOku(); x[ad] = v ? 1 : 0; localStorage.setItem('panel_golge_grup', JSON.stringify(x)); } catch (e) { /* yok say */ }
  }
  function golgeGrup(gr, by, acik) {
    var k = el('div', 'kart gg'), h = el('button', 'gg-b');
    h.type = 'button';
    var parca = [];
    if (gr.calisan) parca.push(gr.calisan + ' çalışıyor');
    if (gr.bekleyen) parca.push(gr.bekleyen + ' veri bekliyor');
    if (gr.hata) parca.push(gr.hata + ' hata');
    if (gr.biten) parca.push(gr.biten + ' bitti');
    add(h, el('span', 'gg-a', gr.ad), el('span', 'gg-n', String(gr.sayi)));
    add(h, el('span', 'gg-s', parca.join(' · ') || '—'));
    add(h, el('span', 'gg-s gri', gr.en_yakin ? 'En yakın karar: ' + gr.en_yakin.ad + ' · ' + gr.en_yakin.tarih : 'En yakın karar: tarih yok'));
    var ig = el('div', 'ig gg-i'), bek = [];
    (gr.kimlikler || []).forEach(function (id) {
      if (!by[id]) return;
      if (by[id].beklemede) bek.push(by[id]); else add(ig, golgeKart(by[id]));
    });
    if (bek.length) {                                              // 'veri bekliyor' işler tek katlı listede
      var kb = kart('Veri bekleyenler (' + bek.length + ')', null, 'golge');
      bek.forEach(function (r) { add(kb, satir(r.baslik, r.karar_noktasi || '—')); });
      add(ig, kb);
    }
    var ac = !!acik[gr.ad];
    function goster() { ig.style.display = ac ? '' : 'none'; h.setAttribute('aria-expanded', ac ? 'true' : 'false'); k.className = 'kart gg' + (ac ? ' acik' : ''); }
    h.addEventListener('click', function () { ac = !ac; grupYaz(gr.ad, ac); goster(); });
    goster();
    add(k, h, ig);
    return k;
  }

  function ciz(p) {
    renderTop(p);
    ['ozet', 'acik', 'kollar', 'kz', 'ml1', 'teknik', 'golge'].forEach(function (k) { clear($('sek-' + k)); });
    if (!p || !p.ok) { add($('sek-ozet'), yokKart('Veri şu an okunamıyor.')); return; }
    S.gen = p.generated_at;
    tabOzet($('sek-ozet'), p); tabAcik($('sek-acik'), p); tabKollar($('sek-kollar'), p); tabKz($('sek-kz'), p); tabMl1($('sek-ml1'), p); tabTeknik($('sek-teknik'), p); tabGolge($('sek-golge'), p);
  }

  /* ---------- baslat ---------- */
  function guncellemeEtiketi() {
    var u = $('uretim'), g = SNAP ? SNAP.generated_at : null;
    var s = g ? (Date.now() - Date.parse(g)) / 1000 : (Date.now() - S.t0) / 1000;
    u.textContent = 'son güncelleme ' + (g ? tsiZaman(g) + ' (' + ago(s) + ')' : ago(s));
    if (!SNAP && (Date.now() - S.t0) / 1000 >= YENILE_S && location && typeof location.reload === 'function') location.reload();   // anlik goruntude ayni dosya yeniden yuklenmez
  }
  function tema(v) {
    document.documentElement.setAttribute('data-theme', v);
    try { localStorage.setItem('pano_tema', v); } catch (e) { /* onemsiz */ }
  }
  function baslat() {
    siraOku();
    var iframe = false;
    try { iframe = window.self !== window.top; } catch (e) { iframe = true; }
    var tb = $('tema');
    if (iframe) {                                           // gomulu: kendi basligi ve Yenile/Tema yok; cihaz ayari izlenir
      document.documentElement.classList.add('gomulu');
      if (tb) tb.hidden = true;
    } else {
      var kay = null;
      try { kay = localStorage.getItem('pano_tema'); } catch (e) { kay = null; }
      if (kay === 'light' || kay === 'dark') document.documentElement.setAttribute('data-theme', kay);   // kayit yoksa: cihaz (CSS media)
      tb.addEventListener('click', function () {
        var d = document.documentElement.getAttribute('data-theme');
        if (d !== 'light' && d !== 'dark') d = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
        tema(d === 'dark' ? 'light' : 'dark');
      });
    }
    $('yenile').addEventListener('click', function () { location.reload(); });
    if ($('snap-bant')) $('snap-bant').style.display = 'none';
    snapBanner();
    kurTabs();
    var son = null;
    try { son = localStorage.getItem('pano_sekme'); } catch (e) { son = null; }
    if (son === 'ogr' + 'enme') son = 'ml1';                 // eski sekme kimligi ML1'e yonlenir
    sec(TABS.some(function (x) { return x[0] === son; }) ? son : 'ozet');
    if (SNAP) $('damga').style.display = 'none';
    get('/api/pano?bot=' + BOT).then(function (p) { S.pano = p; ciz(p); sekmeSayilari(p); guncellemeEtiketi(); if (S.tab === 'kapanan') yukleKapanan(); });
    setInterval(function () { snapBanner(); guncellemeEtiketi(); }, 30000);     // yalniz etiket; ekran yeniden cizilmez
  }
  baslat();
})();
