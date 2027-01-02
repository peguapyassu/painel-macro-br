// Aba Ativos. Usa br, dec, tabela, esc (index.html) e REG, abrirDetalhe (extras.js).
(() => {
const SETORES = {'Financeiro/Seguros': 'ITUB4 ITSA4 BBAS3 BPAC11 BBDC4 PSSA3', 'Consumo/Educ./Alim.': 'LREN3 CEAB3 VIVA3 ABEV3 NATU3 COGN3 BEEF3',
  'Saúde': 'RADL3 FLRY3 RDOR3', 'Utilidades/Saneamento': 'AXIA3 ENEV3 CMIG4 CSMG3 TAEE11 SBSP3', 'Óleo/Gás': 'PETR4 PRIO3 VBBR3 UGPA3 CSAN3',
  'Mineração/Sider./Papel': 'VALE3 GGBR4 CSNA3 USIM5 CMIN3 BRAP4 SUZB3 KLBN11', 'Ind./Log./Shop./Telecom': 'WEGE3 RAIL3 RENT3 MULT3 VIVT3'};
const setor = t => Object.keys(SETORES).find(s => SETORES[s].split(' ').indexOf(t) >= 0) || '—';
const UNID = {Brent: 'barril', Ouro: 'onça troy', Cobre: 'libra', Prata: 'onça troy', 'Minério': 'tonelada', Soja: 'bushel', Milho: 'bushel', 'Café': 'libra', Boi: 'libra'};
const el = id => document.getElementById(id);
const fmt = (v, c = 2) => v == null ? '—' : Number(v).toLocaleString('pt-BR', {minimumFractionDigits: c, maximumFractionDigits: c});
if (document.head) document.head.insertAdjacentHTML('beforeend', '<style>#painel td{white-space:nowrap}</style>');
const datas = chaves => [...new Set(chaves.map(k => C.ativos[k] && C.ativos[k].ref).filter(Boolean))].sort().map(d => br(d)).join(' e ') || '—';
const cabData = txt => `<p><small>Cotações: ${txt}</small></p>`;
const nome = k => k.replace(' (opcional)', '');
let C = null, F = {acoes: {}, fundos: {}, saude: {}, notas: {}}, aba = 'indices', filtro = '', busca = '', ordem = [0, 1];

const varia = (v, neutro) => v == null ? '—' : `<span class="${neutro || !v ? 'n' : v > 0 ? 'bom' : 'ruim'}" style="white-space:nowrap">${v > 0 ? '▲ +' : v < 0 ? '▼ −' : '• '}${dec(Math.abs(v), 2)}%</span>`;
const vars = (a, neutro) => [a.dia, a.mes, a.ano, a.m12].map(v => varia(v, neutro));
const link = (k, rotulo) => `<a href="#ativos" data-a="${esc(k)}">${esc(rotulo || nome(k))}</a>`;

function preco(k, a) {
  if (k.startsWith('US10Y')) return fmt(a.valor) + '%';
  if (a.grupo === 'indice_br' || (a.grupo !== 'commodities' && a.simbolo.startsWith('^')) || k === 'DXY') return fmt(a.valor) + ' pts';
  return (a.moeda === 'BRL' ? 'R$ ' : a.moeda === 'USD' ? 'US$ ' : '') + fmt(a.valor);
}

// linhas: {v: valores para ordenar, h: células}
function ordenavel(cab, linhas) {
  const [c, d] = ordem;
  linhas.sort((a, b) => a.v[c] == null ? 1 : b.v[c] == null ? -1 : (a.v[c] > b.v[c] ? 1 : a.v[c] < b.v[c] ? -1 : 0) * d);
  return `<div class="t">${tabela(cab.map((t, i) => `<a href="#ativos" data-o="${i}">${t}${i === c ? (d > 0 ? ' ↑' : ' ↓') : ''}</a>`), linhas.map(l => l.h))}</div>`;
}

const simples = (chaves, neutro) => `<div class="t">${tabela(['Ativo', 'Último', 'Dia', 'Mês', 'Ano', '12m', 'Ref.'],
  chaves.filter(k => C.ativos[k]).map(k => { const a = C.ativos[k]; return [link(k), preco(k, a), ...vars(a, neutro || k === 'VIX' || k === 'DXY'), br(a.ref)]; }))}</div>`;
const grupo = g => Object.keys(C.ativos).filter(k => C.ativos[k].grupo === g);

function listaAtivos(fundos) {
  const base = fundos ? F.fundos : F.acoes;
  const tipos = fundos ? ['FII', 'Fiagro'] : Object.keys(SETORES);
  const chaves = fundos ? [...grupo('fiis'), ...grupo('fiagros')] : grupo('acoes');
  const linhas = chaves.map(k => {
    const a = C.ativos[k], f = base[k] || {};
    const tipo = fundos ? (a.grupo === 'fiagros' ? 'Fiagro' : 'FII') : setor(k);
    const celulas = [link(k, k + (f.base === 'ind' ? ' *' : '')), tipo, 'R$ ' + fmt(a.valor)];
    const vp = f.vp_cota != null ? f.vp_cota : f.pvp ? a.valor / f.pvp : null;
    const inf = f.informe ? br(f.informe).replace('-', '/') : '—';
    const bal = f.balanco ? `${Math.ceil(+f.balanco.slice(5, 7) / 3)}T${f.balanco.slice(2, 4)}` : '—';
    return fundos
      ? {v: [k, tipo, a.valor, vp, f.pvp, f.dy12m, f.p_proventos, a.dia, a.mes, a.ano, a.m12, f.cotistas, f.informe], h: [...celulas, vp == null ? '—' : 'R$ ' + fmt(vp), fmt(f.pvp), f.dy12m == null ? '—' : fmt(f.dy12m) + '%', fmt(f.p_proventos), ...vars(a), fmt(f.cotistas, 0), inf]}
      : {v: [k, tipo, a.valor, a.dia, a.mes, a.ano, a.m12, f.pvp, f.balanco], h: [...celulas, ...vars(a), fmt(f.pvp) + (f.ajuste_acoes_x1000 ? ' †' : ''), bal]};
  }).filter(l => (!filtro || l.v[1] === filtro) && l.v[0].toLowerCase().indexOf(busca.toLowerCase()) >= 0);
  const nota = fundos ? `P/Proventos 12m = 1 / DY 12m e substitui o P/L contábil. ${((F.notas || {}).dy12m || '').replace(/^p/, 'P').replace(/\.?$/, '.')}`
    : '* balanço individual. † ações ajustadas ×1.000. P/VP informa menos em empresas com poucos ativos físicos. Units: BPAC11 = 3, KLBN11 = 5, TAEE11 = 3 ações.';
  const quando = fundos ? `FIIs ${datas(grupo('fiis'))} · Fiagros ${datas(grupo('fiagros'))}` : datas(chaves);
  return `${cabData(quando)}<p><select id="filtro"><option value="">Todos</option>${tipos.map(t => `<option${t === filtro ? ' selected' : ''}>${t}</option>`).join('')}</select>
  <input id="busca" placeholder="Buscar ticker" value="${esc(busca)}"></p><small>${esc(nota)} Toque no título da coluna para ordenar.</small>
  <div id="lista">${ordenavel(['Ticker', fundos ? 'Tipo' : 'Setor', 'Preço', ...(fundos ? ['VP/cota', 'P/VP', 'DY 12m', 'P/Prov.', 'Dia', 'Mês', 'Ano', '12m', 'Cotistas', 'Informe'] : ['Dia', 'Mês', 'Ano', '12m', 'P/VP', 'Balanço'])], linhas)}</div>`;
}

let J = null, X = null, IB = null, tipoF = 'diario', catF = 'estrangeiro';
const CATS = [['estrangeiro', 'Estrangeiro'], ['institucional', 'Institucional'], ['pf', 'Pessoa física'], ['inst_fin', 'Inst. Financeira'], ['outros', 'Outros']];
const sinal = (v, suf = '') => v == null ? '—' : `<span class="${v > 0 ? 'bom' : v < 0 ? 'ruim' : 'n'}">${v > 0 ? '+' : v < 0 ? '−' : ''}${fmt(Math.abs(v))}${suf}</span>`;
const jurosOk = k => Boolean(J && J.series && J.series[k] && J.series[k].hist && J.series[k].hist.length);

function svg(vals, rotulos, barras) {
  if (vals.length < 2) return '<small class="av">histórico em formação</small>';
  const max = Math.max(0, ...vals), min = Math.min(0, ...vals), amp = max - min || 1, w = 340 / vals.length;
  const y = v => 140 - (v - min) / amp * 130;
  const corpo = barras
    ? vals.map((v, i) => `<rect x="${55 + i * w}" y="${Math.min(y(v), y(0))}" width="${Math.max(1, w * .8)}" height="${Math.abs(y(v) - y(0))}" fill="${v >= 0 ? '#3B9A78' : '#C75C62'}"><title>${rotulos[i]}: ${fmt(v)}</title></rect>`).join('')
    : `<polyline fill="none" stroke="#4A80C4" stroke-width="1.8" points="${vals.map((v, i) => `${55 + i * w},${y(v)}`).join(' ')}"/>`;
  return `<svg class="q" viewBox="0 0 400 160"><path d="M55 ${y(0)}H395" stroke="#8EA0B8" opacity=".4"/>${[max, min].map(v => `<text x="50" y="${y(v) + 4}" text-anchor="end">${fmt(v, 0)}</text>`).join('')}${corpo}
<text x="55" y="156">${rotulos[0]}</text><text x="395" y="156" text-anchor="end">${rotulos[rotulos.length - 1]}</text></svg>`;
}

function fluxo() {
  if (!X || !X.diario || !X.diario.length) return '<p class="av">data/fluxo_b3.json indisponível.</p>';
  const rot = x => tipoF === 'diario' ? br(x.data) : tipoF === 'semanal' ? br(x.inicio) : tipoF === 'mensal' ? x.periodo.slice(5) + '/' + x.periodo.slice(0, 4) : x.periodo;
  const todos = X[tipoF] || [], l = todos.slice(-({diario: 60, semanal: 52, mensal: 24, anual: 10}[tipoF]));
  const marca = x => (x.parcial ? ' ◐ parcial' : '') + (x.inicio_incompleto ? ' ⚠ início incompleto' : '');
  const cab = CATS.map(c => c[1]);
  const res = Object.entries(X.resumos_pagina || {}).map(([k, v]) => [esc(k), ...v.map(n => sinal(n))]);
  let soma = 0;
  const acum = l.map(x => soma += x[catF] || 0);
  const nomeCat = CATS.find(c => c[0] === catF)[1];
  return `<small>Fonte: ${esc(X.fonte || 'Dados de Mercado (a partir da B3)')} · R$ milhões · defasagem D+2 · último pregão ${br(X.diario[X.diario.length - 1].data)}</small>
  ${res.length ? `<h2>Resumos publicados na página</h2><div class="t">${tabela(['Período', ...cab], res)}</div>` : ''}
  <p>${[['diario', 'Diário'], ['semanal', 'Semanal'], ['mensal', 'Mensal'], ['anual', 'Ano']].map(t => `<button data-ft="${t[0]}" class="${t[0] === tipoF ? 'on' : ''}">${t[1]}</button>`).join(' ')}
  <select id="cat">${CATS.map(c => `<option value="${c[0]}"${c[0] === catF ? ' selected' : ''}>${c[1]}</option>`).join('')}</select></p>
  <h2>Saldo líquido · ${nomeCat}</h2>${svg(l.map(x => x[catF]), l.map(rot), true)}
  ${tipoF === 'diario' || tipoF === 'mensal' ? `<small>Acumulado na janela exibida</small>${svg(acum, l.map(rot), false)}` : ''}
  <div class="t">${tabela(['Período', ...cab], l.slice().reverse().map(x => [rot(x) + marca(x), ...CATS.map(c => sinal(x[c[0]]))]))}</div>`;
}

function linhasJuros() {
  return ['US02Y', 'TIPS 10Y'].filter(jurosOk).map(k => {
    const h = J.series[k].hist, [ref, v] = h[h.length - 1], d = new Date(ref + 'T00:00:00Z');
    const ano1 = +h[0][0].slice(0, 4);
    const pp = corte => { const b = h.slice(0, -1).filter(p => p[0] <= corte).pop(); return b ? sinal(v - b[1], ' p.p.') : `<span title="CSV anual de ${ano1} sem base de 31/12/${ano1 - 1}">—</span>`; };
    const iso = (a, m, dia) => new Date(Date.UTC(a, m, dia)).toISOString().slice(0, 10);
    const a = d.getUTCFullYear(), m = d.getUTCMonth(), dia = d.getUTCDate();
    return [`<a href="#ativos" data-j="${k}">${k}</a>`, fmt(v) + '%', pp(iso(a, m, dia - 1)), pp(iso(a, m, 0)), pp(iso(a - 1, 11, 31)), pp(iso(a - 1, m, dia)), br(ref)];
  });
}

function razoes() {
  const base = C.ativos.IBOV;
  const linhas = ['SMLL', 'IFNC', 'IMAT'].map(k => {
    const a = C.ativos[k];
    if (!a || !base) return [k + '/IBOV', '—', 'sem dados'];
    const b = base.hist || {}, pts = Object.keys(a.hist || {}).filter(d => b[d]).sort().map(d => [d, a.hist[d] / b[d]]);
    if (pts.length < 2) return [k + '/IBOV', fmt(a.valor / base.valor, 4), 'histórico em formação'];
    const ult = pts[pts.length - 1];
    return [`<a href="#ativos" data-r="${k}">${k}/IBOV</a>`, fmt(ult[1], 4), `${sinal((ult[1] / pts[0][1] - 1) * 100, '%')} desde ${br(pts[0][0])}`];
  });
  return `<h2>Razões setoriais</h2><div class="t">${tabela(['Razão', 'Atual', 'Variação'], linhas)}</div>`;
}

function grafico(chave, titulo, un, pontos) {
  REG[chave] = {nome: titulo, s: {id: chave, un, pontos, diaria: true, atraso: 7, bom: 'n'}};
  abrirDetalhe(chave);
}

function render() {
  if (!C) return;
  const abas = [['indices', 'Índices e global'], ['comm', 'Commodities e cripto'], ['acoes', 'Ações'], ['fundos', 'Fundos'], ['fluxo', 'Fluxo B3']];
  let h = `<p>${abas.map(a => `<button data-s="${a[0]}" class="${a[0] === aba ? 'on' : ''}">${a[1]}</button>`).join(' ')}</p>`;
  if (aba === 'indices') {
    const g = [...grupo('global')].filter(k => !k.startsWith('US10Y') && !k.startsWith('T-Note'));
    h += `<h2>Brasil</h2>${simples([...grupo('indice_br'), ...grupo('refs_br')])}<small>"—": histórico ainda em formação. Pendentes: IEE, IAGRO, IGMI-C.</small>${razoes()}
    <h2>Global</h2>${simples(g.filter(k => k !== 'EWZ'))}<h2>Juros dos EUA</h2>${simples(grupo('global').filter(k => k.startsWith('US10Y') || k.startsWith('T-Note')), true)}
    <small>US10Y é o yield em %; a variação é relativa ao yield, não em bps ou p.p. T-Note 10Y é preço futuro.</small>${linhasJuros().length ? `<h2>Curva oficial (U.S. Treasury), variação em p.p.</h2><div class="t">${tabela(['Taxa', 'Último', 'Dia', 'Mês', 'Ano', '12m', 'Ref.'], linhasJuros())}</div>` : ''}${['US02Y', 'TIPS 10Y'].filter(k => !jurosOk(k)).map(k => `<small>${k}: pendente. </small>`).join('')}`;
  } else if (aba === 'comm') {
    const cg = (C.cripto || {}).precos || {}, ids = {BTC: 'bitcoin', ETH: 'ethereum', XRP: 'ripple', SOL: 'solana'};
    h += `<h2>Commodities (US$)</h2>${cabData(datas(grupo('commodities')))}<div class="t">${tabela(['Ativo', 'US$', 'Por', 'Dia', 'Mês', 'Ano', '12m'], grupo('commodities').map(k => {
      const a = C.ativos[k], u = Object.keys(UNID).find(x => k.startsWith(x)); return [link(k), fmt(a.valor), UNID[u] || '—', ...vars(a)]; }))}</div>
    <h2>Cripto</h2>${cabData(datas(grupo('cripto')))}<div class="t">${tabela(['Ativo', 'US$', 'R$', 'Dia', 'Mês', 'Ano', '12m'], grupo('cripto').map(k => {
      const a = C.ativos[k], p = cg[ids[k]] || {}; return [link(k), fmt(p.usd != null ? p.usd : a.valor), fmt(p.brl), ...vars(a)]; }))}</div>
    <small>Dominância do BTC: ${(C.cripto || {}).dominancia_btc != null ? Number(C.cripto.dominancia_btc).toFixed(2).replace('.', ',') + '%' : '—'}</small>`;
  } else if (aba === 'fluxo') h += fluxo();
  else h += listaAtivos(aba === 'fundos');
  h += `<p><button id="fita">Mostrar/ocultar fita TradingView</button></p>`;
  el('painel').innerHTML = h;
  const f = el('filtro'), b = el('busca'), cat = el('cat');
  if (cat) cat.onchange = () => { catF = cat.value; render(); };
  if (f) f.onchange = () => { filtro = f.value; render(); };
  if (b) b.onchange = () => { busca = b.value; render(); };
}

function detalhe(k) {
  const a = C.ativos[k];
  if (!a) return;
  const pts = Object.entries(a.hist || {}).sort();
  if (pts.length >= 2) {
    const un = preco(k, a).startsWith('R$') ? 'R$' : preco(k, a).startsWith('US$') ? 'US$' : k.startsWith('US10Y') ? '%' : 'pts';
    REG['ativo:' + k] = {nome: nome(k), s: {id: k, un, pontos: pts, diaria: true, atraso: 7, bom: 'n'}};
    return abrirDetalhe('ativo:' + k);
  }
  el('dlg').innerHTML = `<button class="x">Fechar</button><h2>${esc(nome(k))}</h2><p>${preco(k, a)} · ${br(a.ref)}</p><p><small>${esc(a.simbolo)} (Yahoo Finance)</small></p><p class="av">Histórico diário ainda não salvo para este ativo.</p>`;
  el('dlg').showModal();
}

function fita() {
  const box = el('tv');
  if (box.innerHTML) { box.innerHTML = ''; return; }
  const s = document.createElement('script');
  s.src = 'https://s3.tradingview.com/external-embedding/embed-widget-ticker-tape.js';
  s.textContent = JSON.stringify({colorTheme: 'dark', isTransparent: true, locale: 'br', symbols: [['FOREXCOM:SPXUSD', 'S&P 500'], ['TVC:DXY', 'DXY'], ['TVC:UKOIL', 'Brent'], ['TVC:GOLD', 'Ouro'], ['BITSTAMP:BTCUSD', 'BTC']].map(x => ({proName: x[0], title: x[1]}))});
  box.appendChild(s);
}

el('ativos').addEventListener('click', e => {
  const t = e.target.closest('[data-a],[data-o],[data-s],[data-ft],[data-j],[data-r],#fita');
  if (!t) return;
  e.preventDefault();
  if (t.id === 'fita') return fita();
  if (t.dataset.a) return detalhe(t.dataset.a);
  if (t.dataset.j) return grafico('juros:' + t.dataset.j, t.dataset.j, '%', J.series[t.dataset.j].hist);
  if (t.dataset.r) { const a = C.ativos[t.dataset.r].hist, b = C.ativos.IBOV.hist; return grafico('razao:' + t.dataset.r, t.dataset.r + '/IBOV (base 100)', 'índice', Object.keys(a).filter(d => b[d]).sort().map((d, i, l) => [d, a[d] / b[d] / (a[l[0]] / b[l[0]]) * 100])); }
  if (t.dataset.ft) tipoF = t.dataset.ft;
  if (t.dataset.o) { const i = +t.dataset.o; ordem = [i, ordem[0] === i ? -ordem[1] : 1]; }
  if (t.dataset.s) { aba = t.dataset.s; filtro = busca = ''; ordem = [0, 1]; }
  render();
});

function saude() {
  const linhas = [];
  for (const [fonte, D] of [['Cotações', C], ['Fundamentos', F]]) {
    const s = (D && D.saude) || {}, erros = Object.entries(s).filter(x => x[1]);
    linhas.push([fonte, D && D.gerado_em ? new Date(D.gerado_em).toLocaleString('pt-BR') : 'sem arquivo',
      `${Object.keys(s).length - erros.length} ok, ${erros.length} com aviso`]);
    erros.forEach(x => linhas.push([esc(x[0]), fonte, `<span class="av">${esc(x[1])}</span>`]));
  }
  Object.entries((C && C.pendentes) || {}).filter(x => !jurosOk(x[0])).forEach(x => linhas.push([esc(x[0]), 'Pendente', esc(x[1])]));
  Object.entries(F.acoes || {}).filter(x => x[1].ajuste_acoes_x1000).forEach(x => linhas.push([x[0], 'Ajuste ×1.000', esc(x[1].motivo_ajuste || '')]));
  const extra = (nome, D, ref, falhas) => {
    linhas.push([nome, !ref ? '—' : nome === 'Atividade IBGE' ? br(ref).slice(3) : br(ref), !D ? '<span class="av">sem arquivo</span>' : falhas.length ? `<span class="av">${esc(falhas.join('; '))}</span>` : '<span class="bom">ok</span>']);
  };
  const ruins = D => Object.entries((D && D.saude) || {}).filter(x => x[1]).map(x => x[0] + ': ' + x[1]);
  const refsIB = Object.values((IB && IB.series) || {}).map(s => s.ref).sort();
  extra('Atividade IBGE', IB, refsIB.length ? refsIB[0] + '-01' : null, ruins(IB));
  extra('Fluxo B3', X, X && X.diario && X.diario.length ? X.diario[X.diario.length - 1].data : null, X && X.erro ? [X.erro] : []);
  extra('Juros EUA', J, ['US02Y', 'TIPS 10Y'].filter(jurosOk).map(k => J.series[k].ref).sort()[0], ruins(J));
  el('saudeativos').innerHTML = `<h2>Watchlist</h2><div class="t">${tabela(['Item', 'Referência', 'Situação'], linhas)}</div>`;
}

const ler = u => fetch(u, {cache: 'no-cache'}).then(r => r.ok ? r.json() : null).catch(() => null);
const cotacoes = () => fetch('https://raw.githubusercontent.com/peguapyassu/painel-macro-br/main/data/cotacoes.json', {cache: 'no-cache'}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => ler('data/cotacoes.json'));
Promise.all([cotacoes(), ...['fundamentos', 'juros_eua', 'fluxo_b3', 'atividade_ibge'].map(n => ler(`data/${n}.json`))]).then(([c, f, j, x, ib]) => {
  J = j; X = x; IB = ib;
  if (f) F = f;
  if (!c || !c.ativos) { el('painel').innerHTML = '<small class="av">data/cotacoes.json ainda não publicado.</small>'; return; }
  C = c; render(); saude();
});
})();
