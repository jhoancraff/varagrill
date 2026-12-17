import { useEffect, useId, useRef, useState } from 'react';
import useMobileBackHandler from '../hooks/useMobileBackHandler';
import './Dashboard.css';

const periods = { hoy: 'Hoy', ayer: 'Ayer', '7d': 'Últimos 7 días', '30d': 'Últimos 30 días', mes: 'Este mes' };
const timezone = 'America/Caracas';
const money = new Intl.NumberFormat('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const quantity = new Intl.NumberFormat('es-VE', { maximumFractionDigits: 6 });
const usd = n => '$' + money.format(n);
const compact = n => Number(n).toLocaleString('es-VE', { notation: 'compact', maximumFractionDigits: 1 });
const colors = ['var(--hot)', 'var(--teal)', '#df9a35', '#9282de', '#5499da', '#989397'];
const icons = {
  ventas: 'M3 6h18v13H3z M3 10h18 M7 15h4',
  pedidos: 'M6 3h12v18l-3-2-3 2-3-2-3 2z M9 8h6 M9 12h4',
  promedio: 'M3 7h18v3a2 2 0 0 0 0 4v3H3v-3a2 2 0 0 0 0-4z M15 8v2m0 4v2',
  mesas: 'M4 5h16l2 7H2z M6 12l-1 8m13-8 1 8 M6 16h12',
  compra: 'M2 3h3l3 13h11l3-9H6 M10 20h.1M18 20h.1 M13 3v8m-3-3 3 3 3-3',
  gasto: 'M4 4h16v16H4z M8 8l8 8m0-6v6h-6',
  inventario: 'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5m-9 5v10 M8 4l9 5',
  banco: 'M2 9h20L12 3z M5 12v6m7-6v6m7-6v6M2 21h20',
  nuevo: 'M12 5v14M5 12h14',
  alerta: 'M12 3L2 21h20z M12 10v4m0 3v.1',
  reloj: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
};
function Icon({ name }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

function useResumen(periodo) {
  const [result, setResult] = useState({});
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    let request;
    async function refresh() {
      request?.abort();
      request = new AbortController();
      const { signal } = request;
      try {
        const response = await fetch('/api/admin/dashboard/?periodo=' + periodo, {
          credentials: 'include', cache: 'no-store', signal,
        });
        if (signal.aborted) return;
        if ([401, 403].includes(response.status)) {
          setResult({ periodo, error: 'Ya no tienes acceso a este resumen.' });
          return;
        }
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error();
        if (!signal.aborted) setResult({ periodo, data });
      } catch {
        if (!signal.aborted) setResult({ periodo, error: 'No se pudo actualizar el resumen.' });
      }
    }
    const visible = () => { if (!document.hidden) refresh(); };
    refresh();
    const timer = setInterval(visible, 60000);
    document.addEventListener('visibilitychange', visible);
    return () => {
      request?.abort();
      clearInterval(timer);
      document.removeEventListener('visibilitychange', visible);
    };
  }, [periodo, retry]);
  return { ...(result.periodo === periodo ? result : {}), reload() { setResult({}); setRetry(n => n + 1); } };
}

function path(values, width, height, max, count) {
  return values.map((n, i) => (i ? 'L' : 'M') + (i * width / Math.max(count - 1, 1)) + ' ' + (height - n / max * height)).join(' ');
}

function Amount({ value }) {
  const full = usd(value);
  if (full.length <= 10) return full;
  return <span title={full} aria-label={full}>{'$' + compact(value)}</span>;
}

function Trend({ data, field, title }) {
  const values = data.actual.serie.map(p => Number(p[field]));
  const before = Number(data.anterior[field]);
  const value = Number(data.actual[field]);
  const diff = before > 0 ? (value / before - 1) * 100 : null;
  return <>
    <div className="db-title"><Icon name={field}/>{title}</div>
    <strong>{field === 'pedidos' ? quantity.format(value) : <Amount value={value}/>}</strong>
    <div className="db-between">
      <span className={diff === null ? '' : diff < 0 ? 'db-red' : 'db-green'}>
        {diff === null ? 'Sin base' : diff.toLocaleString('es-VE', { signDisplay: 'exceptZero', maximumFractionDigits: 1, notation: Math.abs(diff) >= 1000 ? 'compact' : 'standard' }) + ' %'}
      </span>
      <svg width="76" height="28" viewBox="0 -2 76 28" aria-hidden="true">
        <path d={path(values, 76, 23, Math.max(...values, 1), values.length)} fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinejoin="round"/>
      </svg>
    </div>
  </>;
}

function SalesChart({ data }) {
  const id = useId();
  const [index, setIndex] = useState(null);
  const actual = data.actual.serie;
  const previous = data.anterior.serie;
  const compare = data.anterior.tickets > 0;
  const count = previous.length;
  const peak = Math.max(1, ...actual.map(p => +p.ventas), ...previous.map(p => +p.ventas));
  const step = 10 ** Math.floor(Math.log10(peak / 4));
  const max = Math.ceil(peak / (4 * step)) * 4 * step;
  const line = path(actual.map(p => +p.ventas), 500, 160, max, count);
  const last = (actual.length - 1) * 500 / Math.max(1, count - 1);
  const inspect = e => {
    const rect = e.currentTarget.getBoundingClientRect();
    setIndex(Math.min(count - 1, Math.max(0, Math.round((e.clientX - rect.left) / rect.width * (count - 1)))));
  };
  const tick = Math.ceil(count / 5);
  return <section className="db-panel db-chart">
    <h2>Ventas por {data.horas ? 'hora' : 'día'}</h2>
    <div className="db-legend"><span>Período seleccionado</span><span>{compare ? 'Comparación' : 'Sin base de comparación'}</span></div>
    <div className="db-plot" onPointerMove={inspect} onPointerDown={inspect} onPointerLeave={e => { if (e.pointerType === 'mouse') setIndex(null); }}>
      {[0, 1, 2, 3, 4].map(i => <div key={i} className="db-gridline" style={{ top: i * 25 + '%' }}><span>${compact(max * (4 - i) / 4)}</span></div>)}
      <svg viewBox="0 0 500 160" preserveAspectRatio="none" aria-label="Ventas en dólares">
        <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop stopColor="currentColor" stopOpacity=".34"/><stop offset="100%" stopColor="currentColor" stopOpacity=".02"/></linearGradient></defs>
        <path d={line + ' L' + last + ' 160 L0 160Z'} fill={`url(#${id})`}/>
        {compare && <path d={path(previous.map(p => +p.ventas), 500, 160, max, count)} fill="none" stroke="var(--vg-text-secondary)" strokeWidth="1.6" strokeDasharray="5 5" vectorEffect="non-scaling-stroke"/>}
        {actual.length === 1 && <circle cx="0" cy={160 - 160 * actual[0].ventas / max} r="4" fill="currentColor"/>}
        <path d={line} stroke="currentColor" fill="none" strokeWidth="2.6" strokeLinejoin="round" vectorEffect="non-scaling-stroke"/>
      </svg>
      {previous.map((p, i) => i % tick === 0 && <span className="db-tick" key={i} style={{ left: i / Math.max(1, count - 1) * 100 + '%' }}>{actual[i]?.etiqueta || p.etiqueta}</span>)}
      {index !== null && previous[index] && <div className="db-tip" style={{ left: index < count / 2 ? '5%' : 'auto', right: index >= count / 2 ? '5%' : 'auto' }}>
        {actual[index] ? actual[index].etiqueta + ' · ' + usd(actual[index].ventas) : 'Hora futura'}
        {compare && <div>Anterior · {previous[index].etiqueta} · {usd(previous[index].ventas)}</div>}
      </div>}
    </div>
    {!data.actual.tickets && <small>Sin ventas emitidas en el período.</small>}
  </section>;
}

// Distribuir las centésimas sobrantes por mayor residuo para sumar exactamente 100 %.
export function porcentajes(montos) {
  const total = montos.reduce((a, b) => a + b, 0);
  if (!total) return montos.map(() => 0);
  const exactos = montos.map(m => m * 10000 / total);
  const enteros = exactos.map(Math.floor);
  const faltan = 10000 - enteros.reduce((a, b) => a + b, 0);
  exactos.map((m, i) => ({ i, resto: m - enteros[i] })).sort((a, b) => b.resto - a.resto)
    .slice(0, faltan).forEach(({ i }) => { enteros[i]++; });
  return enteros.map(n => n / 100);
}

function Payments({ pagos }) {
  const [open, setOpen] = useState(false);
  const dialog = useRef(null);
  useMobileBackHandler(open, () => setOpen(false));
  useEffect(() => {
    if (open) dialog.current.showModal();
    else if (dialog.current.open) dialog.current.close();
  }, [open]);
  const rows = pagos.recibidos.filter(item => +item.monto > 0);
  const sum = list => list.reduce((acc, item) => acc + Number(item.monto), 0);
  const total = sum(rows);
  const groups = rows.length > 6 ? [...rows.slice(0, 5), { nombre: 'Otros', monto: sum(rows.slice(5)) }] : rows;
  const pct = porcentajes(groups.map(m => +m.monto));
  let end = 0;
  const gradient = pct.map((n, i) => {
    const start = end;
    end += n;
    return colors[i] + ' ' + start + '% ' + end + '%';
  }).join(',');
  return <section className="db-panel">
    <div className="db-between"><h2>Métodos de pago</h2><button onClick={() => setOpen(true)}>Desglose ↗</button></div>
    {total ? <button className="db-methods" onClick={() => setOpen(true)} aria-label="Ver importes por método de pago">
      <span className="db-ring" style={{ background: 'conic-gradient(' + gradient + ')' }}>
        <span><small>Cobrado</small><b><Amount value={total}/></b></span>
      </span>
      <span className="db-list">{groups.map((m, i) => <span className="db-method" key={i}>
        <i style={{ background: colors[i] }}/><span title={m.nombre}>{m.nombre}</span><b>{quantity.format(pct[i])} %</b>
      </span>)}</span>
    </button> : <p>Sin cobros registrados.</p>}
    {!!pagos.financiados.length && <small>Financiado aparte · {usd(sum(pagos.financiados))}</small>}
    <dialog ref={dialog} aria-label="Desglose de cobros" onCancel={e => { e.preventDefault(); setOpen(false); }}>
      <div className="db-between"><h2>Cobros recibidos</h2><button onClick={() => setOpen(false)}>Cerrar ×</button></div>
      <p>Pagos completados y abonos recibidos en estas fechas, incluso de ventas anteriores. Importes registrados en USD, sin propinas, extras, pagos anulados ni financiamiento.</p>
      {rows.map(m => <div className="db-between db-row" key={m.metodo_pago_id}><span>{m.nombre}</span><b>{usd(m.monto)}</b></div>)}
      <div className="db-between db-row"><b>Total recibido</b><b>{usd(total)}</b></div>
      {!!pagos.financiados.length && <><h3>Financiamiento registrado aparte</h3>
        {pagos.financiados.map(m => <div className="db-between db-row" key={m.metodo_pago_id}><span>{m.nombre}</span><b>{usd(m.monto)}</b></div>)}</>}
    </dialog>
  </section>;
}

function stock(value, unit) {
  const convert = Math.abs(value) >= 1000 && ['g', 'ml'].includes(unit);
  return quantity.format(convert ? value / 1000 : value) + ' ' + (convert ? (unit === 'g' ? 'kg' : 'l') : unit);
}

const actions = [
  ['nuevo', 'Nuevo pedido', 'orders'], ['compra', 'Cargar compra', 'admin-ingredients-compras-borrador'],
  ['gasto', 'Registrar gasto', 'gastos-operativos'], ['inventario', 'Inventario', 'admin-ingredients'],
  ['ventas', 'Cuadre de caja', 'contabilidad-cuadre-caja'], ['banco', 'Flujo bancario', 'flujo-bancario'],
];

export default function Dashboard({ name, periodo, onPeriod, onNavigate, onOrder, tasa }) {
  const { data, error, reload } = useResumen(periodo);
  const now = data ? new Date(data.actualizado) : new Date();
  const format = opts => now.toLocaleString('es-VE', { timeZone: timezone, ...opts });
  const hour = Number(format({ hour: '2-digit', hourCycle: 'h23' }));
  const navigate = view => onNavigate(view, data && { desde: data.desde, hasta: data.hasta });
  const occupancy = data?.mesas.total ? Math.round(data.mesas.ocupadas * 100 / data.mesas.total) : 0;
  const shortDate = s => s.slice(5).split('-').reverse().join('/');
  return <main className="db">
    <header>
      <div><h1>{hour < 12 ? 'Buenos días' : hour < 18 ? 'Buenas tardes' : 'Buenas noches'}, {name}</h1>
        <div className="db-date">{format({ weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
          {data && <span><Icon name="reloj"/>Actualizado {format({ hour: '2-digit', minute: '2-digit' })}</span>}
          {!!tasa && <span>BCV · Bs. {money.format(tasa)}</span>}
        </div>
      </div>
      <div className="db-tools">
        <select aria-label="Período" value={periodo} onChange={e => onPeriod(e.target.value)}>
          {Object.entries(periods).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <button className="db-primary" onClick={onOrder}><Icon name="nuevo"/>Nuevo pedido</button>
      </div>
    </header>
    {error ? <div role="alert" className="db-panel db-between">{error}<button onClick={reload}>Reintentar</button></div>
      : !data ? <div className="db-panel" role="status">Cargando resumen…</div>
      : <>
        <div className="db-stats">
          <button className="db-panel" onClick={() => navigate('contabilidad-ventas-dia')} title="Ver notas emitidas">
            <Trend data={data} title="Ventas ↗" field="ventas"/>
          </button>
          <section className="db-panel"><Trend data={data} title="Pedidos" field="pedidos"/></section>
          <section className="db-panel"><Trend data={data} title="Ticket promedio" field="promedio"/></section>
          <button className="db-panel" onClick={() => navigate('mesas-atendidas')}>
            <div className="db-title"><Icon name="mesas"/>Mesas ocupadas ↗</div>
            <strong>{data.mesas.ocupadas} <small>/ {data.mesas.total}</small></strong>
            <div className="db-between"><small>Ahora</small><b>{data.mesas.total ? occupancy + ' %' : 'Sin mesas'}</b></div>
            <div className="db-track"><i style={{ width: occupancy + '%' }}/></div>
          </button>
        </div>
        <div className="db-note">Comparación con {data.horas ? 'el mismo día de la semana anterior' : 'el período anterior'} · {shortDate(data.comparacion_desde)}{!data.horas && ' – ' + shortDate(data.comparacion_hasta)} · {data.actual.tickets} notas emitidas según cuadre, incluidas anuladas.</div>
        <div className="db-pair">
          <SalesChart data={data} key={periodo}/>
          <Payments pagos={data.pagos}/>
          <section className="db-panel">
            <div className="db-between"><h2>Productos más vendidos</h2><button onClick={() => navigate('movimiento-productos')}>Ver reporte ↗</button></div>
            <small>Porciones de pedidos pagados · por fecha del pedido</small>
            {!data.productos.length && <p>Sin productos vendidos.</p>}
            {data.productos.map((p, i) => <div className="db-product" key={p.producto_id}>
              <small>{i + 1}</small>
              <div><div className="db-between"><span title={p.nombre}>{p.nombre}</span><b>{p.por_peso && quantity.format(p.gramos / 1000) + ' kg · '}{quantity.format(p.porciones)} {p.por_peso ? 'porc.' : 'ud.'}</b></div>
                <div className="db-track"><i style={{ width: p.porciones / data.productos[0].porciones * 100 + '%' }}/></div></div>
            </div>)}
          </section>
          <section className="db-panel">
            <div className="db-between"><h2>Alertas de inventario</h2><button onClick={() => navigate('admin-ingredients-stock-minimo')}>Ver todas ({data.total_alertas}) ↗</button></div>
            <small>Existencias actuales · mínimo configurado</small>
            {!data.alertas.length && <p>Sin alertas de inventario.</p>}
            {data.alertas.map(item => <button className="db-alert" key={item.id} title={item.estado === 'sin_stock' ? 'Agotado' : 'En el mínimo o por debajo'} onClick={() => navigate('admin-ingredients-edit:' + item.id)}>
              <span className={item.estado === 'sin_stock' ? 'db-red' : 'db-amber'}><Icon name="alerta"/></span>
              <span title={item.nombre}>{item.nombre}</span>
              <span><b>{stock(item.stock_actual, item.unidad)}</b><small>Mín. {stock(item.stock_minimo, item.unidad)}</small></span>
            </button>)}
          </section>
        </div>
      </>}
    <section className="db-panel"><h2>Accesos rápidos</h2>
      <div className="db-actions">{actions.map(([icon, label, view]) =>
        <button key={view} onClick={view === 'orders' ? onOrder : () => navigate(view)}><Icon name={icon}/>{label}</button>)}</div>
    </section>
  </main>;
}
