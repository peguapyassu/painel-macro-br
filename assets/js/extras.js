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
    svg += `<path d="M52 ${y(v)}H392" stroke="#24344f"/><text x="48" y="${y(v) + 4}" text-anchor="end">${fmt(s, v)}</text>`;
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

// ---------- Atividade IBGE e base 100 das moedas (anexados sem alterar o index.html) ----------
window.addEventListener('DOMContentLoaded', () => {
  const ler = u => fetch(u, {cache: 'no-cache'}).then(r => r.ok ? r.json() : null).catch(() => null);
  const anexar = id => { const d = document.createElement('div'); document.getElementById(id).appendChild(d); return d; };
  const pc = v => v == null ? '—' : num(v) + '%';

  ler('data/atividade_ibge.json').then(D => {
    if (!D || !D.series) return;
    const cards = Object.entries(D.series).filter(([, s]) => s.nivel && s.nivel.length).map(([k, s]) => {
      const pontos = s.nivel.map(p => [p[0] + '-01', p[1]]), u = pontos[pontos.length - 1], chave = 'ibge_' + k;
      REG[chave] = {nome: s.nome, s: {id: chave, un: 'índice', pontos, atraso: 110, bom: 'up'}};
      return `<div class="c" data-k="${chave}"><small>${s.nome}</small><b>${num(u[1])}</b>
<span class="${cor('up', s.mm)}">M/M-1 dessaz. ${pc(s.mm)}</span><br><small>${[['M/M-12', s.mm12], ['ano', s.ano], ['12m', s.m12]].map(([r, v]) => `<span style="white-space:nowrap">${r} ${pc(v)}</span>`).join(' &nbsp;·&nbsp; ')}<br>Ref.: ${br(u[0]).slice(3)} · toque para o gráfico</small></div>`;
    });
    anexar('atividade').innerHTML = `<h2>IBGE: indústria, varejo e serviços</h2><small>Índice 2022 = 100, com ajuste sazonal (SIDRA).</small><div class="g">${cards.join('')}</div>`;
  });

  ler('data/mercados.json').then(M => {
    if (!M || !M.hist) return;
    const box = anexar('mercados'), CORES = ['#4A80C4', '#C99A4E', '#3B9A78', '#C75C62', '#f1f5f9', '#8EA0B8', '#9B7BD4'];
    let grupo = 'g10', dias = 365;
    const desenhar = () => {
      const moedas = grupo === 'g10' ? ['USD', 'EUR', 'GBP', 'JPY', 'CHF', 'CAD', 'AUD'] : ['MXN', 'CLP', 'COP', 'ZAR', 'CNY'];
      const janelas = grupo === 'g10' ? [[30, '1m'], [91, '3m'], [182, '6m'], [365, '1a'], [1095, '3a']] : [[30, '1m'], [45, '45d']];
      const datas = moedas.flatMap(m => Object.keys(M.hist[m] || {})).sort();
      if (!datas.length) { box.innerHTML = ''; return; }
      const fim = Date.parse(datas[datas.length - 1]), ini = fim - dias * 864e5;
      const linhas = moedas.map(m => {
        const p = Object.entries(M.hist[m] || {}).filter(([d, v]) => v > 0 && Date.parse(d) >= ini).sort();
        return p.length > 1 ? {m, p: p.map(([d, v]) => [Date.parse(d), v / p[0][1] * 100])} : null;
      }).filter(Boolean);
      const vals = linhas.flatMap(l => l.p.map(x => x[1]));
      let svg = '<small class="av">histórico insuficiente</small>';
      if (vals.length) {
        const min = Math.min(100, ...vals), max = Math.max(100, ...vals), t0 = Math.min(...linhas.map(l => l.p[0][0]));
        const x = t => 45 + (t - t0) / (fim - t0 || 1) * 345, y = v => 190 - (v - min) / (max - min || 1) * 180;
        svg = `<svg class="q" viewBox="0 0 400 210">${[min, 100, max].map(v => `<path d="M45 ${y(v)}H390" stroke="#24344f"/><text x="40" y="${y(v) + 4}" text-anchor="end">${num(v)}</text>`).join('')}
${linhas.map((l, i) => `<polyline fill="none" stroke="${CORES[i]}" stroke-width="1.4" points="${l.p.map(p => x(p[0]) + ',' + y(p[1])).join(' ')}"/>`).join('')}
<text x="45" y="206">${br(new Date(t0).toISOString().slice(0, 10))}</text><text x="390" y="206" text-anchor="end">${br(new Date(fim).toISOString().slice(0, 10))}</text></svg>
<small>${linhas.map((l, i) => `<span style="color:${CORES[i]}">● ${l.m} ${num(l.p[l.p.length - 1][1])}</span>`).join(' · ')}</small>`;
      }
      box.innerHTML = `<h2>Base 100 · R$ por unidade de moeda</h2><small>Linha subindo = real mais fraco.${grupo === 'em' ? ' Emergentes: só cerca de 45 dias de histórico contínuo. ARS fora para não distorcer a escala.' : ''}</small>
<p>${[['g10', 'Principais'], ['em', 'Emergentes']].map(g => `<button data-g="${g[0]}" class="${g[0] === grupo ? 'on' : ''}">${g[1]}</button>`).join(' ')} · ${janelas.map(j => `<button data-d="${j[0]}" class="${j[0] === dias ? 'on' : ''}">${j[1]}</button>`).join(' ')}</p>${svg}`;
      box.querySelectorAll('[data-g]').forEach(b => b.onclick = () => { grupo = b.dataset.g; dias = grupo === 'em' ? 45 : 365; desenhar(); });
      box.querySelectorAll('[data-d]').forEach(b => b.onclick = () => { dias = +b.dataset.d; desenhar(); });
    };
    desenhar();
  });
});

// ---------- Cabeçalho de terminal: relógios, Modo Monitor e Pulse Strip ----------
window.addEventListener('DOMContentLoaded', () => {
  const $id = i => document.getElementById(i);
  const fusos = [['BRT', 'America/Sao_Paulo'], ['UTC', 'UTC'], ['NY', 'America/New_York']]
    .map(([r, z]) => [r, new Intl.DateTimeFormat('pt-BR', {timeZone: z, hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23'})]);
  const tique = () => { $id('relogios').textContent = fusos.map(([r, f]) => `${r} ${f.format(new Date())}`).join('  ·  '); };
  tique(); setInterval(tique, 1000);

  const botao = $id('monitor'), cheia = $id('cheia');
  const modo = on => {
    document.body.classList.toggle('monitor', on);
    botao.classList.toggle('on', on);
    botao.setAttribute('aria-pressed', String(on));
    cheia.hidden = !(on && document.documentElement.requestFullscreen);
  };
  let salvo = false;
  try { salvo = localStorage.getItem('modoMonitor') === '1'; } catch (e) { /* sem armazenamento */ }
  modo(salvo);
  botao.onclick = () => {
    const on = !document.body.classList.contains('monitor');
    modo(on);
    try { localStorage.setItem('modoMonitor', on ? '1' : '0'); } catch (e) { /* preferência só nesta visita */ }
  };
  cheia.onclick = () => {
    const p = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
    if (p && p.catch) p.catch(() => {});
  };

  const ler = n => fetch(`data/${n}.json`, {cache: 'no-cache'}).then(r => r.ok ? r.json() : null).catch(() => null);
  const cotacoes = () => fetch('https://raw.githubusercontent.com/peguapyassu/painel-macro-br/main/data/cotacoes.json', {cache: 'no-cache'}).then(r => r.ok ? r.json() : Promise.reject()).catch(() => ler('cotacoes'));
  Promise.all([cotacoes(), ler('mercados'), ler('juros_eua')]).then(([C, M, J]) => {
    const itens = [];
    const add = (rotulo, aba, valor, var_, ref, neutro, suf = '%') => {
      if (valor == null) return;
      const v = var_ == null ? null : Math.round(var_ * 100) / 100;
      const d = v == null ? '<i class="n">—</i>' : `<i class="${neutro || !v ? 'n' : v > 0 ? 'bom' : 'ruim'}">${v > 0 ? '▲ +' : v < 0 ? '▼ −' : '• '}${num(Math.abs(v))}${suf}</i>`;
      itens.push(`<a href="#${aba}" title="Ref.: ${ref ? br(ref) : '—'}"><small>${rotulo}</small><b>${valor}</b>${d}</a>`);
    };
    const ativo = (k, rotulo, neutro, suf = '') => {
      const a = C && C.ativos && C.ativos[k];
      if (!a) return;
      // BTC: mesmo preço da tabela Cripto (CoinGecko); sem ele, cai no fechamento do Yahoo
      const p = k === 'BTC' && C.cripto && C.cripto.precos && C.cripto.precos.bitcoin;
      const valor = p && p.usd != null ? p.usd : a.valor;
      add(rotulo || k, 'ativos', num(valor) + suf, a.dia, a.ref, neutro);
    };
    const moeda = k => {
      const m = M && M.g10 && M.g10.find(x => x.moeda === k);
      if (m) add(k + '/BRL', 'mercados', num(m.valor), m.dia, m.ref, true);
    };
    ativo('IBOV'); moeda('USD'); moeda('EUR'); ativo('S&P 500'); ativo('VIX', '', true); ativo('DXY', '', true);
    ativo('US10Y yield %', 'US10Y', true, '%');
    const h = J && J.series && J.series.US02Y && J.series.US02Y.hist;
    if (h && h.length > 1) {
      const u = h[h.length - 1];
      add('US02Y', 'ativos', num(u[1]) + '%', u[1] - h[h.length - 2][1], u[0], true, ' p.p.');
    }
    ativo('Brent'); ativo('Ouro'); ativo('Minério de ferro', 'Minério'); ativo('BTC');
    $id('pulse').innerHTML = itens.join('');
  });
});

// ---------- Aba Feed (data/noticias.json), sem alterar o index.html ----------
window.addEventListener('DOMContentLoaded', () => {
  // o JSON novo não passa pelo deploy do Pages: lê direto do repositório, com a cópia publicada de reserva
  const FONTES = ['https://raw.githubusercontent.com/peguapyassu/painel-macro-br/main/data/noticias.json', 'data/noticias.json'];
  const TICKERS = {petr4: 'petrobras', petr3: 'petrobras', vale3: 'vale', itub4: 'itau', bbas3: 'banco do brasil', bbdc4: 'bradesco', wege3: 'weg', abev3: 'ambev'};
  const ATALHOS = [['InfoMoney Mercados', 'https://www.infomoney.com.br/mercados/'], ['Investing.com BR', 'https://br.investing.com/'],
    ['Calendário Econômico', 'https://br.investing.com/economic-calendar/'], ['Valor', 'https://valor.globo.com/']];
  const limpo = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const plano = s => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');

  const saudeAba = document.getElementById('saudeaba');
  const sec = document.createElement('section');
  sec.id = 'feed';
  sec.innerHTML = `<h2>Feed · economia e mercado</h2><p>${ATALHOS.map(a => `<a class="n" href="${a[1]}" target="_blank" rel="noopener noreferrer">${a[0]} ↗</a>`).join(' · ')}</p>
<p id="pilulas"></p><input id="feedbusca" placeholder="Ticker ou palavra-chave" aria-label="Buscar no feed"><small id="feedinfo"> Carregando…</small><div id="wire"></div>`;
  saudeAba.parentNode.insertBefore(sec, saudeAba);
  const linhaSaude = document.createElement('div');
  saudeAba.appendChild(linhaSaude);
  ABAS.splice(ABAS.length - 1, 0, ['feed', 'Feed']);
  abrir();

  let D = null, filtro = 'Todas';
  const desenhar = () => {
    if (!D) return;
    const q = plano(document.getElementById('feedbusca').value.trim());
    const termos = q ? [q, TICKERS[q]].filter(Boolean) : [];
    const itens = D.itens.filter(i => (filtro === 'Todas' || i.c === filtro) &&
      (!termos.length || termos.some(t => plano(i.m + ' ' + i.f).indexOf(t) >= 0))).slice(0, 150);
    document.getElementById('pilulas').innerHTML = ['Todas', 'Brasil', 'Macro/BC', 'Global', 'Commodities/Cripto']
      .map(c => `<button data-cat="${c}" class="${c === filtro ? 'on' : ''}">${c}</button>`).join(' ');
    let dia = '';
    document.getElementById('wire').innerHTML = itens.map(i => {
      const d = i.t.slice(8, 10) + '/' + i.t.slice(5, 7), cab = d !== dia ? `<h2>${d}</h2>` : '';
      dia = d;
      const url = /^https?:\/\//.test(i.u) ? limpo(i.u) : '#';
      return `${cab}<a class="nota" href="${url}" target="_blank" rel="noopener noreferrer"><time>${i.t.slice(11, 16)}</time> · <small>${limpo(i.f)}</small> · ${limpo(i.m)}</a>`;
    }).join('') || '<p class="av">Nenhuma manchete para este filtro.</p>';
  };
  sec.addEventListener('click', e => { const b = e.target.closest('[data-cat]'); if (b) { filtro = b.dataset.cat; desenhar(); } });
  document.getElementById('feedbusca').addEventListener('input', desenhar);
  document.head.insertAdjacentHTML('beforeend', '<style>.nota{display:block;padding:5px 0;border-bottom:1px solid #24344f;color:#f1f5f9;text-decoration:none;line-height:1.35}.nota:hover{background:#1a2942}.nota time{font-family:var(--mono);color:#7cc0ff}</style>');

  const ler = async () => {
    let melhor = null;
    for (const u of FONTES) {
      try {
        const r = await fetch(u, {cache: 'no-cache'});
        if (r.ok) { melhor = await r.json(); break; }
      } catch (e) { /* tenta a próxima fonte */ }
    }
    if (!melhor || !Array.isArray(melhor.itens)) {
      if (!D) document.getElementById('feedinfo').textContent = ' data/noticias.json ainda não disponível.';
      linhaSaude.innerHTML = '<small class="av">Notícias (noticias.json): sem arquivo</small>';
      return;
    }
    D = melhor;
    const ult = D.itens.length ? D.itens[0].t : null;
    const ref = ult ? `${ult.slice(8, 10)}/${ult.slice(5, 7)} ${ult.slice(11, 16)}` : '—';
    const falhas = Object.entries(D.saude || {}).filter(x => x[1]).map(x => x[0]);
    document.getElementById('feedinfo').textContent = ` Última manchete: ${ref} (BRT)`;
    linhaSaude.innerHTML = `<small>Notícias (noticias.json): última manchete ${ref} · <span class="${falhas.length ? 'av' : 'bom'}">${falhas.length ? 'com falha: ' + limpo(falhas.join(', ')) : 'ok'}</span></small>`;
    desenhar();
  };
  ler();
  setInterval(ler, 10 * 60 * 1000);
});

// ---------- Aba Calendário (data/calendario.json), sem alterar o index.html ----------
window.addEventListener('DOMContentLoaded', () => {
  const saudeAba = document.getElementById('saudeaba');
  const sec = document.createElement('section');
  sec.id = 'calendario';
  sec.innerHTML = '<h2>Calendário econômico · horários de Brasília</h2><p id="calfiltros"></p><div id="calres"><small>Carregando…</small></div><small>Internacional: só a semana corrente, sem valor divulgado (feed gratuito). "Atual" fica em branco. Confira datas importantes na fonte oficial.</small>';
  saudeAba.parentNode.insertBefore(sec, saudeAba);
  const linha = document.createElement('div');
  saudeAba.appendChild(linha);
  ABAS.splice(ABAS.length - 1, 0, ['calendario', 'Calendário']);
  abrir();

  const limpo = s => String(s == null || s === '' ? '—' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  let D = null, filtro = 'Todos';
  const desenhar = () => {
    if (!D) return;
    // "hoje" pelo relógio de Brasília
    const hoje = new Date(Date.now() - 3 * 36e5).toISOString().slice(0, 10);
    const lista = D.eventos.filter(e => e.data.slice(0, 10) >= hoje && (filtro === 'Todos' || (filtro === 'Alto impacto' ? e.impacto === 'alto' : e.pais === filtro)));
    document.getElementById('calfiltros').innerHTML = ['Todos', 'BR', 'US', 'Alto impacto']
      .map(f => `<button data-cal="${f}" class="${f === filtro ? 'on' : ''}">${f}</button>`).join(' ');
    let dia = '';
    const linhas = lista.map(e => {
      const d = e.data.slice(0, 10), cab = d !== dia ? `<tr><th colspan="7">${br(d)}${d === hoje ? ' · hoje' : ''}</th></tr>` : '';
      dia = d;
      return `${cab}<tr><td>${e.data.slice(11, 16)}</td><td>${limpo(e.pais)}</td><td style="font-family:var(--sans)">${limpo(e.evento)}</td><td class="${e.impacto === 'alto' ? 'ruim' : 'av'}" title="impacto ${limpo(e.impacto)}">${e.impacto === 'alto' ? '●●●' : '●●'}</td><td>${limpo(e.anterior)}</td><td>${limpo(e.projecao)}</td><td>${limpo(e.atual)}</td></tr>`;
    }).join('');
    document.getElementById('calres').innerHTML = linhas
      ? `<div class="t"><table style="font-variant-numeric:tabular-nums"><tr><th>Hora</th><th>País</th><th>Evento</th><th>Imp.</th><th>Anterior</th><th>Projeção</th><th>Atual</th></tr>${linhas}</table></div>`
      : '<p class="av">Nenhum evento futuro para este filtro.</p>';
  };
  sec.addEventListener('click', e => { const b = e.target.closest('[data-cal]'); if (b) { filtro = b.dataset.cal; desenhar(); } });

  const ler = async () => {
    // lê direto do repositório (sem deploy), com a cópia publicada de reserva
    for (const u of ['https://raw.githubusercontent.com/peguapyassu/painel-macro-br/main/data/calendario.json', 'data/calendario.json']) {
      try {
        const r = await fetch(u, {cache: 'no-cache'});
        if (r.ok) { D = await r.json(); break; }
      } catch (e) { /* tenta a próxima */ }
    }
    if (!D || !Array.isArray(D.eventos)) {
      document.getElementById('calres').innerHTML = '<small class="av">data/calendario.json ainda não disponível.</small>';
      linha.innerHTML = '<small class="av">Calendário (calendario.json): sem arquivo</small>';
      return;
    }
    const falhas = Object.entries(D.saude || {}).filter(x => x[1]).map(x => x[0]);
    const g = String(D.gerado_em || '');
    linha.innerHTML = `<small>Calendário (calendario.json): atualizado ${g ? br(g.slice(0, 10)) + ' ' + g.slice(11, 16) : '—'} · <span class="${falhas.length ? 'av' : 'bom'}">${falhas.length ? 'usando cache: ' + limpo(falhas.join(', ')) : 'ok'}</span></small>`;
    desenhar();
  };
  ler();
  setInterval(ler, 30 * 60 * 1000);
});

// ---------- Ao vivo: cripto (Binance) e câmbio (AwesomeAPI); sem conexão, volta o valor do JSON ----------
window.addEventListener('DOMContentLoaded', () => {
  const vivo = {};            // chave -> {v, var, em, ate, fonte}
  const mostrado = {};        // último valor exibido, para o flash
  document.head.insertAdjacentHTML('beforeend', `<style>#pulse b,#painel td{transition:background-color .4s}
.sobe{background-color:rgba(59,154,120,.45)}.cai{background-color:rgba(199,92,98,.45)}
.vivo>small::after,.vivo td:first-child::after{content:' ●';color:#7cc0ff;font-size:9px}</style>`);

  const casas = v => v.toLocaleString('pt-BR', {minimumFractionDigits: v < 10 ? 4 : 2, maximumFractionDigits: v < 10 ? 4 : 2});
  const variacao = p => {
    const r = Math.round(p * 100) / 100;
    return {cls: !r ? 'n' : r > 0 ? 'bom' : 'ruim', txt: `${r > 0 ? '▲ +' : r < 0 ? '▼ −' : '• '}${num(Math.abs(r))}%`};
  };
  const piscar = (el, antes, depois) => {
    if (antes == null || antes === depois) return;
    el.classList.remove('sobe', 'cai');
    el.classList.add(depois > antes ? 'sobe' : 'cai');
    setTimeout(() => el.classList.remove('sobe', 'cai'), 400);
  };
  // guarda o conteúdo vindo do JSON antes de sobrescrever, para poder restaurar
  const guardar = el => { if (el.dataset.json == null) { el.dataset.json = el.innerHTML; el.dataset.titulo = el.title; } };
  const restaurar = el => {
    if (el.dataset.json == null) return;
    el.innerHTML = el.dataset.json; el.title = el.dataset.titulo; el.classList.remove('vivo');
    delete el.dataset.json; delete el.dataset.titulo;
  };

  function aplicar() {
    const agora = Date.now();
    const itens = [...document.querySelectorAll('#pulse a')];
    for (const [chave, rotulo] of [['BTC', 'BTC'], ['USD', 'USD/BRL'], ['EUR', 'EUR/BRL']]) {
      const a = itens.find(x => x.querySelector('small') && x.querySelector('small').textContent === rotulo);
      if (!a) continue;
      const q = vivo[chave];
      if (!q || agora > q.ate) { restaurar(a); continue; }
      guardar(a);
      const b = a.querySelector('b'), i = a.querySelector('i');
      b.textContent = casas(q.v);
      if (i && q.var != null) { const d = variacao(q.var); i.className = d.cls; i.textContent = d.txt; }
      a.title = q.fonte;
      a.classList.add('vivo');
      piscar(b, mostrado['fita' + chave], q.v);
      mostrado['fita' + chave] = q.v;
    }
    for (const chave of ['BTC', 'ETH', 'XRP', 'SOL']) {
      const link = document.querySelector(`#painel a[data-a="${chave}"]`);
      const tr = link && link.closest('tr');
      if (!tr || tr.cells.length < 4) continue;
      const q = vivo[chave];
      if (!q || agora > q.ate) { restaurar(tr); continue; }
      guardar(tr);
      const preco = tr.cells[1], dia = tr.cells[3], d = variacao(q.var);
      preco.textContent = casas(q.v);
      // R$ = US$ ao vivo x USD/BRL ao vivo; sem câmbio, fica o R$ do JSON
      const brl = tr.cells[2], fx = vivo.USD && agora <= vivo.USD.ate ? vivo.USD.v : null;
      if (brl.dataset.json == null) brl.dataset.json = brl.textContent;
      brl.textContent = fx ? casas(q.v * fx) : brl.dataset.json;
      brl.title = fx ? 'US$ Binance x USD/BRL AwesomeAPI' : '';
      if (fx) piscar(brl, mostrado['brl' + chave], q.v * fx);
      mostrado['brl' + chave] = fx ? q.v * fx : null;
      dia.innerHTML = `<span class="${d.cls}" style="white-space:nowrap">${d.txt}</span>`;
      tr.title = q.fonte;
      tr.classList.add('vivo');
      piscar(preco, mostrado['tab' + chave], q.v);
      mostrado['tab' + chave] = q.v;
    }
  }
  setInterval(aplicar, 1000);

  // Binance: preço em USDT e variação de 24h; reconecta com espera crescente
  let espera = 2000;
  const conectar = () => {
    if (!window.WebSocket) return;
    let ws;
    try {
      ws = new WebSocket('wss://stream.binance.com:9443/stream?streams=' + ['btc', 'eth', 'xrp', 'sol'].map(s => s + 'usdt@miniTicker').join('/'));
    } catch (e) { setTimeout(conectar, espera); return; }
    let vigia = null;
    const armar = () => { clearTimeout(vigia); vigia = setTimeout(() => ws.close(), 30000); };  // conexão muda
    ws.onopen = armar;
    ws.onmessage = ev => {
      armar();
      try {
        const d = JSON.parse(ev.data).data, v = +d.c, abertura = +d.o;
        if (!d.s || !(v > 0)) return;
        espera = 2000;
        vivo[d.s.replace('USDT', '')] = {v, var: abertura > 0 ? (v / abertura - 1) * 100 : null, ate: Date.now() + 30000,
          fonte: 'Ao vivo · Binance (par USDT) · variação em 24h'};
      } catch (e) { /* mensagem inesperada */ }
    };
    ws.onclose = () => { clearTimeout(vigia); setTimeout(conectar, espera); espera = Math.min(espera * 2, 60000); };
    ws.onerror = () => ws.close();
  };
  conectar();

  const cambio = async () => {
    if (document.hidden) return;
    try {
      const r = await fetch('https://economia.awesomeapi.com.br/json/last/USD-BRL,EUR-BRL', {cache: 'no-store'});
      if (!r.ok) return;
      const j = await r.json();
      for (const m of ['USD', 'EUR']) {
        const q = j[m + 'BRL'];
        if (!q || !(+q.bid > 0)) continue;
        vivo[m] = {v: +q.bid, var: q.pctChange != null ? +q.pctChange : null, ate: Date.now() + 180000,
          fonte: `AwesomeAPI (compra) · cotação de ${q.create_date || '—'}`};
      }
    } catch (e) { /* mantém o JSON */ }
  };
  cambio();
  setInterval(cambio, 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) cambio(); });
});
