// Usa num, br, ref, cor, seta e meta, definidos no index.html.
const REG = {}; // cartão -> série exibida
let METAS = null;

const dlg = () => document.getElementById('dlg');
const DESSAZ = ['ibcbr', 'pib', 'consumo', 'fbcf'];

function info(s) {
  const fonte = s.sgs ? 'Banco Central (SGS)' : s.ipea ? 'Ipeadata' : 'Cálculo próprio a partir de séries do painel';
  const sinal = s.bom === 'up' ? 'alta = melhora (verde)' : s.bom === 'down' ? 'alta = pressão (vermelho)' : 'neutro (azul)';
  return [['Fonte', fonte], ['Código', s.sgs || s.ipea || '—'], ['Unidade', s.un],
    ['Ajuste sazonal', DESSAZ.includes(s.id) ? 'dessazonalizada' : ['compr', 'nuci', 'massa'].includes(s.id) ? 'não confirmado' : 'sem indicação de ajuste'],
    ['Defasagem tolerada', `${s.atraso} dias desde a data de referência`],
    ['Sinal', sinal + (s.inverter ? '; + = superávit (sinal do BCB invertido)' : '')]];
}

function abrirInfo(k) {
  const {nome, s} = REG[k];
  dlg().innerHTML = `<button class="x">Fechar</button><h2>${nome}</h2>${info(s).map(l => `<p><small>${l[0]}</small><br>${l[1]}</p>`).join('')}`;
  dlg().showModal();
}

const fmt = (s, v) => s.casas === 0 ? Math.round(v).toLocaleString('pt-BR') : num(v);

function abrirDetalhe(k, meses = 24) {
  const {nome, s} = REG[k];
  const corte = new Date(s.pontos.at(-1)[0] + 'T00:00:00Z');
  corte.setUTCMonth(corte.getUTCMonth() - meses);
  const p = meses ? s.pontos.filter(x => Date.parse(x[0]) >= corte) : s.pontos;
  const banda = (s.id === 'ipca12' || k.startsWith('Núcleos')) && METAS ? p.map(x => {
    const a = x[0].slice(0, 4), m = METAS.pontos.filter(v => v[0].slice(0, 4) <= a).at(-1);
    return m ? [m[1] - (a >= '2017' ? 1.5 : 2), m[1] + (a >= '2017' ? 1.5 : 2)] : null;
  }) : [];
  const todos = [...p.map(x => x[1]), ...banda.flatMap(b => b || [])];
  const min = Math.min(...todos), max = Math.max(...todos), amp = max - min || 1;
  const t0 = Date.parse(p[0][0]), dt = Date.parse(p.at(-1)[0]) - t0 || 1;
  const x = d => 52 + (Date.parse(d) - t0) / dt * 340, y = v => 200 - (v - min) / amp * 185;
  let svg = '';
  for (let i = 0; i <= 4; i++) {
    const v = min + amp * i / 4;
    svg += `<path d="M52 ${y(v)}H392" stroke="#21324D"/><text x="48" y="${y(v) + 4}" text-anchor="end">${fmt(s, v)}</text>`;
  }
  const faixa = banda.map((b, i) => b && `${x(p[i][0])},${y(b[1])}`).filter(Boolean)
    .concat(banda.map((b, i) => b && `${x(p[i][0])},${y(b[0])}`).filter(Boolean).reverse());
  if (faixa.length) svg += `<polygon points="${faixa.join(' ')}" fill="#4A80C4" opacity=".14"/>`;
  svg += `<polyline fill="none" stroke="#4A80C4" stroke-width="1.8" points="${p.map(v => x(v[0]) + ',' + y(v[1])).join(' ')}"/>
<text x="52" y="220">${ref(s, p[0][0])}</text><text x="392" y="220" text-anchor="end">${ref(s, p.at(-1)[0])}</text>`;
  const janelas = [[6, '6m'], [12, '1a'], [24, '2a'], [60, '5a'], [120, '10a'], [0, 'máx']];
  dlg().innerHTML = `<button class="x">Fechar</button><h2>${nome} (${s.un})</h2>
<p>${janelas.map(j => `<button data-j="${j[0]}" class="${j[0] === meses ? 'on' : ''}">${j[1]}</button>`).join(' ')}</p>
<svg class="q" viewBox="0 0 400 226">${svg}</svg><p id="leitura">${ref(s, p.at(-1)[0])}: ${fmt(s, p.at(-1)[1])}</p>
${faixa.length ? '<small>Faixa azul: banda da meta.</small><br>' : ''}<button id="csv">Exportar CSV (janela exibida)</button>`;
  const g = dlg().querySelector('svg');
  g.onpointermove = g.onpointerdown = e => {
    const r = g.getBoundingClientRect(), alvo = t0 + ((e.clientX - r.left) / r.width * 400 - 52) / 340 * dt;
    const v = p.reduce((a, b) => Math.abs(Date.parse(b[0]) - alvo) < Math.abs(Date.parse(a[0]) - alvo) ? b : a);
    document.getElementById('leitura').textContent = `${ref(s, v[0])}: ${fmt(s, v[1])}`;
  };
  dlg().querySelectorAll('[data-j]').forEach(b => b.onclick = () => abrirDetalhe(k, +b.dataset.j));
  document.getElementById('csv').onclick = () => {
    const txt = '\uFEFFdata;valor (' + s.un + ')\n' + p.map(v => v[0] + ';' + String(v[1]).replace('.', ',')).join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([txt], {type: 'text/csv;charset=utf-8'}));
    a.download = (s.id || 'serie') + '.csv';
    a.click();
    URL.revokeObjectURL(a.href);
  };
  if (!dlg().open) dlg().showModal();
}

document.addEventListener('click', e => {
  if (e.target.closest('.x')) return dlg().close();
  const i = e.target.closest('[data-i]');
  if (i) return abrirInfo(i.dataset.i);
  const c = e.target.closest('[data-k]');
  if (c) abrirDetalhe(c.dataset.k);
});

function mudou(D) {
  const S = D.series, F = D.derivados.surpresa || {};
  const l = ['ipca', 'ipca15', 'igpm', 'ibcbr', 'desoc', 'inad', 'dbgg', 'caged']
    .map(id => S[id]).filter(s => s && s.pontos.length > 1)
    .sort((a, b) => b.pontos.at(-1)[0].localeCompare(a.pontos.at(-1)[0])).slice(0, 6);
  return l.map(s => {
    const u = s.pontos.at(-1), d = Math.round((u[1] - s.pontos.at(-2)[1]) * 100) / 100, f = F[s.id];
    const vs = f && f.ref === u[0].slice(0, 7)
      ? ` · Focus ${num(f.mediana)}: ${u[1] > f.mediana ? 'veio acima' : u[1] < f.mediana ? 'veio abaixo' : 'em linha'}` : '';
    return `<div><small>${ref(s, u[0])}</small> ${s.nome}: ${fmt(s, u[1])} <span class="${cor(s.bom, d)}">${seta(d)}</span><small>${vs}</small></div>`;
  }).join('');
}
