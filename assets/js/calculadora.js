// Aba Calculadora (100% no navegador). Usa ABAS, abrir, num e br do index.html.
window.addEventListener('DOMContentLoaded', () => {
const $c = id => document.getElementById(id);
const brl = v => v.toLocaleString('pt-BR', {style: 'currency', currency: 'BRL'});
const aa = v => num(v * 100) + '% a.a.';
// taxas em fração ao ano; null = indisponível
const B = {selic: null, cdi: null, ipca: null, focusIpca: null, tr: 0, spread: 0, pre: null, real: null, focusReal: null, refs: []};
let sub = 'rf';
const E = {valor: 10000, meses: 12, cdb: 100, lci: 90, pre: 12, ipcax: 6, ipca: 4.5,
  ini: 10000, aporte: 1000, taxa: 10, un: 'aa', anos: 10, idade: 30, aos: 60, renda: 8000, patr: 50000, real: 5};

const saude = $c('saudeaba');
const sec = document.createElement('section');
sec.id = 'calc';
sec.innerHTML = '<h2>Calculadora</h2><p id="csub"></p><div id="cform"></div><div id="cres"></div><small id="cbase"></small>';
saude.parentNode.insertBefore(sec, saude);
ABAS.splice(ABAS.length - 1, 0, ['calc', 'Calculadora']);
abrir();

const campo = (id, rotulo, extra = '') => `<label><small>${rotulo}</small><input type="number" step="any" min="0" data-c="${id}" value="${E[id]}" ${extra}></label>`;
const atalhos = (id, lista) => lista.map(a => `<button data-set="${id}" data-v="${a[1]}">${a[0]}</button>`).join(' ');
const tab = (cab, linhas) => `<div class="t"><table><tr>${cab.map(c => `<th>${c}</th>`).join('')}</tr>${linhas.map(l => `<tr>${l.map(c => `<td style="white-space:nowrap">${c}</td>`).join('')}</tr>`).join('')}</table></div>`;
const kpi = (r, v) => `<div class="c"><small>${r}</small><b>${v}</b></div>`;

function grafico(series, n) {
  const max = Math.max(1, ...series.flatMap(s => s.v));
  const pts = v => v.map((y, i) => `${70 + i / Math.max(1, n) * 320},${170 - y / max * 160}`).join(' ');
  return `<svg class="q" viewBox="0 0 400 190">${[0, .5, 1].map(f => `<path d="M70 ${170 - f * 160}H390" stroke="#24344f"/><text x="66" y="${174 - f * 160}" text-anchor="end">${(max * f).toLocaleString('pt-BR', {notation: 'compact'})}</text>`).join('')}
${series.map(s => `<polyline fill="none" stroke="${s.cor}" stroke-width="2" points="${pts(s.v)}"/>`).join('')}<text x="70" y="186">hoje</text><text x="390" y="186" text-anchor="end">${num(n)} anos</text></svg>
<small>${series.map(s => `<span style="color:${s.cor}">● ${s.nome}</span>`).join(' · ')}</small>`;
}

const IOF = [96,93,90,86,83,80,76,73,70,66,63,60,56,53,50,46,43,40,36,33,30,26,23,20,16,13,10,6,3];
function rendaFixa() {
  const {valor: v, meses: m} = E;
  if (!(v > 0 && m > 0) || B.cdi == null || B.selic == null) return '<p class="av">Informe valor e prazo (é preciso ter Selic/CDI carregados).</p>';
  const dias = Math.max(1, Math.round(m < 1 ? m * 30 : m * 365 / 12)), t = dias / 365;
  const cdiDia = Math.pow(1 + B.cdi, 1 / 252) - 1;
  const pctCdi = p => v * (Math.pow(1 + cdiDia * p / 100, 252 * t) - 1);
  const anual = r => v * (Math.pow(1 + r, t) - 1);
  const ir = dias <= 180 ? .225 : dias <= 360 ? .2 : dias <= 720 ? .175 : .15;
  const iof = dias < 30 ? IOF[dias - 1] / 100 : 0;
  const custodia = Math.max(0, v - 10000) * .002 * t;
  const poupMes = (1 + B.tr) * (1 + (B.selic > .085 ? .005 : Math.pow(1 + .7 * B.selic, 1 / 12) - 1)) - 1;
  const linhas = [
    [`CDB ${num(E.cdb)}% do CDI`, pctCdi(E.cdb), false],
    [`LCI/LCA ${num(E.lci)}% do CDI`, pctCdi(E.lci), true],
    ['Tesouro Selic', anual((1 + B.selic) * (1 + B.spread) - 1), false, custodia],
    [`Prefixado ${num(E.pre)}%`, anual(E.pre / 100), false],
    [`IPCA + ${num(E.ipcax)}%`, anual((1 + E.ipca / 100) * (1 + E.ipcax / 100) - 1), false],
    ['Poupança', v * (Math.pow(1 + poupMes, Math.floor(dias / 30.4)) - 1), true]
  ].map(([nome, bruto, isento, taxa = 0]) => {
    const vIof = isento ? 0 : bruto * iof, vIr = isento ? 0 : (bruto - vIof) * ir;
    const liq = v + bruto - vIof - vIr - taxa;
    return {nome, bruto, imp: vIof + vIr, taxa, liq, ta: Math.pow(liq / v, 1 / t) - 1};
  }).sort((a, b) => b.liq - a.liq);
  return `<p><small>${dias} dias corridos · IR ${num(ir * 100)}% nos tributados${iof ? ' · IOF ' + num(iof * 100) + '% do rendimento' : ''}</small></p>
${tab(['Produto', 'Bruto', 'IR + IOF', 'Custódia', 'Líquido', 'Líquido a.a.'], linhas.map(l => [l.nome, brl(l.bruto), brl(l.imp), l.taxa ? brl(l.taxa) : '—', brl(l.liq), aa(l.ta)]))}
<small>Simulação com taxas constantes. Tesouro Selic: custódia de 0,20% a.a. só sobre o que passa de R$ 10 mil; sem spread de compra e venda. Prefixado e IPCA+ sem custódia nem marcação a mercado (valem até o vencimento). Poupança rende só em aniversários completos. LCI/LCA têm carência mínima: confira se o prazo existe.</small>`;
}

function juros() {
  const i = E.un === 'am' ? E.taxa / 100 : Math.pow(1 + E.taxa / 100, 1 / 12) - 1;
  const anos = Math.min(60, Math.round(E.anos));
  if (!(anos >= 1) || !(i >= 0)) return '<p class="av">Informe prazo de ao menos 1 ano.</p>';
  let s = E.ini || 0;
  const total = [s], inv = [s], linhas = [];
  for (let a = 1; a <= anos; a++) {
    for (let k = 0; k < 12; k++) s = s * (1 + i) + (E.aporte || 0);
    const posto = (E.ini || 0) + (E.aporte || 0) * 12 * a;
    total.push(s); inv.push(posto);
    linhas.push([a, brl(posto), brl(s - posto), brl(s)]);
  }
  const posto = inv[anos];
  return `<div class="g">${kpi('Saldo final', brl(s))}${kpi('Total investido', brl(posto))}${kpi('Juros ganhos', brl(s - posto))}${kpi('Taxa equivalente', `${num(i * 100)}% a.m. · ${aa(Math.pow(1 + i, 12) - 1)}`)}</div>
${grafico([{nome: 'Saldo total', v: total, cor: '#4A80C4'}, {nome: 'Investido', v: inv, cor: '#8EA0B8'}], anos)}
${tab(['Ano', 'Investido', 'Juros', 'Saldo'], linhas)}<small>Valores nominais, sem impostos; aportes no fim de cada mês. A distância entre as linhas são os juros.</small>`;
}

function aposentadoria() {
  const anos = Math.round(E.aos - E.idade), i = Math.pow(1 + E.real / 100, 1 / 12) - 1, n = anos * 12;
  if (!(anos >= 1 && anos <= 80)) return '<p class="av">A idade de aposentadoria precisa ser maior que a atual.</p>';
  if (!(i > 0) || !(E.renda > 0)) return '<p class="av">Com rentabilidade real zero ou negativa não há como viver só dos rendimentos.</p>';
  const meta = E.renda / i, vf = (E.patr || 0) * Math.pow(1 + i, n);
  const pmt = Math.max(0, (meta - vf) * i / (Math.pow(1 + i, n) - 1));
  const serie = [E.patr || 0];
  let s = serie[0];
  for (let m = 1; m <= n; m++) { s = s * (1 + i) + pmt; if (m % 12 === 0) serie.push(s); }
  return `<div class="g">${kpi('Patrimônio necessário', brl(meta))}${kpi('O que você já tem valerá', brl(vf))}${kpi('Aporte mensal', pmt ? brl(pmt) : 'nenhum')}</div>
${grafico([{nome: 'Patrimônio projetado', v: serie, cor: '#4A80C4'}, {nome: 'Meta', v: serie.map(() => meta), cor: '#3B9A78'}], anos)}
<small>Tudo em reais de hoje: o aporte deve ser corrigido pela inflação. Vive só dos rendimentos reais, sem consumir o principal. Não considera impostos, INSS nem variação da taxa.</small>`;
}

const calcular = () => { $c('cres').innerHTML = (sub === 'rf' ? rendaFixa : sub === 'jc' ? juros : aposentadoria)(); };

function montar() {
  $c('csub').innerHTML = [['rf', 'Renda fixa'], ['jc', 'Juros compostos'], ['ap', 'Aposentadoria']].map(a => `<button data-sub="${a[0]}" class="${a[0] === sub ? 'on' : ''}">${a[1]}</button>`).join(' ');
  $c('cform').innerHTML = sub === 'rf'
    ? `<div class="cf">${campo('valor', 'Valor aplicado (R$)')}${campo('meses', 'Prazo (meses)')}${campo('cdb', 'CDB (% do CDI)')}${campo('lci', 'LCI/LCA (% do CDI)')}${campo('pre', 'Prefixado (% a.a.)')}${campo('ipcax', 'IPCA + (% a.a.)')}${campo('ipca', 'IPCA esperado (% a.a.)')}</div>
<p>${atalhos('meses', [['6 meses', 6], ['1 ano', 12], ['2 anos', 24], ['5 anos', 60]])}${B.focusIpca != null ? ' · ' + atalhos('ipca', [['IPCA do Focus', B.focusIpca]]) : ''}</p>`
    : sub === 'jc'
    ? `<div class="cf">${campo('ini', 'Valor inicial (R$)')}${campo('aporte', 'Aporte mensal (R$)')}${campo('taxa', 'Taxa (%)')}<label><small>Unidade</small><select data-c="un"><option value="aa">% a.a.</option><option value="am"${E.un === 'am' ? ' selected' : ''}>% a.m.</option></select></label>${campo('anos', 'Prazo (anos)')}</div>
<p>${atalhos('anos', [['5', 5], ['10', 10], ['20', 20], ['30', 30]])}${B.cdi != null ? ' · <button data-cdi="1">Usar CDI</button>' : ''}</p>`
    : `<div class="cf">${campo('idade', 'Idade atual')}${campo('aos', 'Aposentar aos')}${campo('renda', 'Renda mensal desejada (R$)')}${campo('patr', 'Patrimônio atual (R$)')}${campo('real', 'Rentabilidade real (% a.a.)')}</div>
<p>${[['Juro real Focus', B.focusReal], ['Juro real de hoje', B.real]].filter(x => x[1] != null).map(x => atalhos('real', [[`${x[0]}: ${num(x[1])}%`, x[1]]])).join(' ')}</p>`;
  calcular();
}

sec.addEventListener('input', e => {
  const k = e.target.dataset.c;
  if (!k) return;
  E[k] = k === 'un' ? e.target.value : parseFloat(e.target.value) || 0;
  calcular();
});
sec.addEventListener('click', e => {
  const t = e.target.closest('button');
  if (!t) return;
  if (t.dataset.sub) sub = t.dataset.sub;
  else if (t.dataset.set) E[t.dataset.set] = +t.dataset.v;
  else if (t.dataset.cdi) { E.taxa = +(B.cdi * 100).toFixed(2); E.un = 'aa'; }
  montar();
});

document.head.insertAdjacentHTML('beforeend', '<style>.cf{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}.cf input,.cf select{width:100%;box-sizing:border-box;font-family:var(--mono)}.cf small{display:block}</style>');

const ler = n => fetch(`data/${n}.json`, {cache: 'no-cache'}).then(r => r.ok ? r.json() : null).catch(() => null);
Promise.all([ler('dados'), ler('mercados')]).then(([D, M]) => {
  const S = (D && D.series) || {};
  const ult = id => { const p = S[id] && S[id].pontos; if (!p || !p.length) return null; const u = p[p.length - 1]; return {v: u[1], d: u[0]}; };
  const selic = ult('selic'), cdi = ult('cdi'), ipca = ult('ipca12'), tr = ult('tr');
  if (selic) { B.selic = selic.v / 100; B.refs.push(`Selic ${aa(B.selic)} (${br(selic.d)})`); }
  B.cdi = cdi ? Math.pow(1 + cdi.v / 100, 252) - 1 : B.selic != null ? B.selic - .001 : null;
  if (B.cdi != null) B.refs.push(`CDI ${aa(B.cdi)} (${cdi ? br(cdi.d) : 'estimado: Selic − 0,10'})`);
  if (ipca) { B.ipca = ipca.v / 100; E.ipca = ipca.v; B.refs.push(`IPCA 12m ${num(ipca.v)}% (${br(ipca.d).slice(3)})`); }
  if (tr) B.tr = tr.v / 100;
  const F = (D && D.focus) || {}, fi = F.anual || [], fs = F.anual_selic || [];
  if (fi.length) B.focusIpca = fi[0].mediana;
  const longe = fi.slice().reverse().find(x => fs.some(y => y.ref === x.ref));
  if (longe) {
    const s = fs.find(y => y.ref === longe.ref).mediana;
    B.focusReal = +(((1 + s / 100) / (1 + longe.mediana / 100) - 1) * 100).toFixed(2);
    B.refs.push(`Focus ${longe.ref}: Selic ${num(s)}%, IPCA ${num(longe.mediana)}%`);
    E.real = B.focusReal;
  }
  if (B.cdi != null && B.ipca != null) B.real = +(((1 + B.cdi) / (1 + B.ipca) - 1) * 100).toFixed(2);
  const T = (M && M.tesouro && M.tesouro.titulos) || [];
  const primeiro = tipo => T.filter(x => x.tipo === tipo && x.taxa != null).sort((a, b) => a.venc.localeCompare(b.venc))[0];
  const ts = primeiro('Tesouro Selic'), tp = primeiro('Tesouro Prefixado'), ti = primeiro('Tesouro IPCA+');
  if (ts) B.spread = ts.taxa / 100;
  if (tp) E.pre = tp.taxa;
  if (ti) E.ipcax = ti.taxa;
  if (ts || tp || ti) B.refs.push(`Tesouro Direto ${br(M.tesouro.data)} (títulos mais curtos preenchem as taxas)`);
  $c('cbase').textContent = B.refs.join(' · ') || 'Dados de mercado indisponíveis.';
  montar();
});
});
