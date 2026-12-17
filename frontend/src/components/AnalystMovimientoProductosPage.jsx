import { useCallback, useEffect, useMemo, useState } from 'react';
import { RangoFechas } from './FiltroFechas';

function toIso(date) {
  const offset = date.getTimezoneOffset();
  const local = new Date(date.getTime() - offset * 60000);
  return local.toISOString().slice(0, 10);
}

function todayIso() {
  return toIso(new Date());
}

function formatMonto(value) {
  const number = Number(value || 0);
  return number.toLocaleString('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatHora(isoString) {
  if (!isoString) return '';
  const fecha = new Date(isoString);
  return fecha.toLocaleString('es-VE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function formatCantidadFila(fila) {
  if (fila.unidad === 'kg' && fila.peso_gramos != null) {
    return `${formatMonto(fila.peso_gramos)} g`;
  }
  return `${fila.cantidad} u.`;
}

function AnalystMovimientoProductosPage({ desdeInicio, rangoInicial, isMobile, onBack }) {
  // Por defecto se ve solo el día de hoy — el analista elige el rango si
  // quiere ver más (antes arrancaba en "este mes", lo que hacía el reporte
  // detallado enorme por default).
  const [desde, setDesde] = useState(rangoInicial?.desde || todayIso());
  const [hasta, setHasta] = useState(rangoInicial?.hasta || todayIso());
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busqueda, setBusqueda] = useState('');
  const [isBusquedaFocused, setIsBusquedaFocused] = useState(false);
  const [productoSeleccionado, setProductoSeleccionado] = useState(null);

  const loadReport = useCallback(async (desdeConsultado, hastaConsultado) => {
    setLoading(true);
    setError('');
    try {
      const response = await fetch(
        `/api/admin/reportes/movimiento-productos/?desde=${desdeConsultado}&hasta=${hastaConsultado}`,
        { credentials: 'include', cache: 'no-store' },
      );
      const json = await response.json();
      if (!response.ok || !json.ok) {
        throw new Error(json.message || 'No se pudo cargar el reporte de movimiento de productos.');
      }
      setData(json);
    } catch (requestError) {
      setError(requestError.message || 'No se pudo cargar el reporte de movimiento de productos.');
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReport(desde, hasta);
  }, [desde, hasta, loadReport]);

  useEffect(() => {
    setBusqueda('');
    setProductoSeleccionado(null);
  }, [desde, hasta]);

  const secciones = data?.secciones || [];

  const query = busqueda.trim().toLowerCase();

  // Hasta 5 coincidencias para el desplegable, mientras se escribe y todavía
  // no se ha seleccionado un plato puntual.
  const coincidencias = useMemo(() => {
    if (!query) return [];
    return secciones.filter((seccion) => seccion.nombre.toLowerCase().includes(query)).slice(0, 5);
  }, [secciones, query]);

  const handleBusquedaChange = (value) => {
    // Escribir invalida la selección anterior — el filtro solo aplica
    // cuando se elige un plato puntual del desplegable, no con el texto libre.
    setBusqueda(value);
    setProductoSeleccionado(null);
  };

  const handleSelectProducto = (seccion) => {
    setProductoSeleccionado({ producto_id: seccion.producto_id, nombre: seccion.nombre });
    setBusqueda(seccion.nombre);
    setIsBusquedaFocused(false);
  };

  const handleQuitarFiltro = () => {
    setProductoSeleccionado(null);
    setBusqueda('');
  };

  // Una sección = un producto (con todas sus ventas individuales) — si hay un
  // plato seleccionado del desplegable, solo se muestra esa sección; si no,
  // se muestran todas (el texto libre por si solo no filtra, solo alimenta
  // el desplegable de coincidencias).
  const seccionesFiltradas = useMemo(() => {
    if (!productoSeleccionado) return secciones;
    return secciones.filter((seccion) => seccion.producto_id === productoSeleccionado.producto_id);
  }, [secciones, productoSeleccionado]);

  const totalesGenerales = useMemo(() => {
    let unidades = 0;
    let kg = 0;
    let lineas = 0;
    seccionesFiltradas.forEach((seccion) => {
      unidades += Number(seccion.total_unidades || 0);
      kg += Number(seccion.total_kg || 0);
      lineas += seccion.total_lineas || 0;
    });
    return { unidades, kg, lineas };
  }, [seccionesFiltradas]);

  return (
    <section style={containerStyle(isMobile)}>
      <div className="no-print" style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}>
        <button type="button" onClick={onBack} style={backButtonStyle}>
          ← {desdeInicio ? 'Volver a Inicio' : 'Volver a Contabilidad'}
        </button>
        <button type="button" onClick={() => window.print()} style={printButtonStyle}>
          Imprimir / Guardar PDF
        </button>
      </div>

      <div>
        <h2 style={titleStyle(isMobile)}>Movimiento de productos</h2>
      </div>

      <RangoFechas
        desde={desde}
        hasta={hasta}
        onChange={(rango) => {
          setDesde(rango.desde);
          setHasta(rango.hasta);
        }}
      />

      {loading ? <div style={emptyStyle}>Cargando reporte...</div> : null}
      {!loading && error ? <div style={noticeStyle}>{error}</div> : null}

      {!loading && !error && data ? (
        <section style={panelStyle}>
          <div style={sectionTitleStyle}>
            {desde === hasta ? `Movimiento del ${desde}` : `Movimiento del ${desde} al ${hasta}`}
          </div>

          <div className="no-print" style={{ ...searchWrapStyle, position: 'relative' }}>
            <input
              type="text"
              value={busqueda}
              onChange={(event) => handleBusquedaChange(event.target.value)}
              onFocus={() => setIsBusquedaFocused(true)}
              onBlur={() => setTimeout(() => setIsBusquedaFocused(false), 150)}
              placeholder="Buscar plato por nombre..."
              style={searchInputStyle}
              autoComplete="off"
            />
            {isBusquedaFocused && query && coincidencias.length > 0 ? (
              <div style={suggestionsPanelStyle}>
                {coincidencias.map((seccion) => (
                  <button
                    key={seccion.producto_id}
                    type="button"
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => handleSelectProducto(seccion)}
                    style={suggestionRowStyle}
                  >
                    <span style={{ color: 'var(--vg-text-strong)', fontWeight: 600 }}>{seccion.nombre}</span>
                    <span style={{ color: 'var(--vg-f-e8bcbc)', fontSize: 12 }}>{seccion.categoria}</span>
                  </button>
                ))}
              </div>
            ) : null}
            {productoSeleccionado ? (
              <button type="button" onClick={handleQuitarFiltro} style={quitarFiltroButtonStyle} className="no-print">
                Quitar filtro ×
              </button>
            ) : null}
          </div>

          {seccionesFiltradas.length === 0 ? (
            <div style={emptyStyle}>No hay ventas para este filtro.</div>
          ) : (
            <div style={{ display: 'grid', gap: 22 }}>
              {seccionesFiltradas.map((seccion) => (
                <div key={seccion.producto_id} style={seccionBlockStyle}>
                  <div style={seccionTituloStyle}>
                    {seccion.nombre}
                    <span style={seccionCategoriaStyle}>{seccion.categoria}</span>
                  </div>
                  <div style={tableWrapStyle}>
                    <div style={tableStyle}>
                      <div style={headStyle}>Cantidad</div>
                      <div style={headStyle}>Fecha / hora</div>
                      <div style={headStyle}>Pedido</div>
                      <div style={headStyle}>Nota de entrega</div>
                      {seccion.filas.map((fila) => (
                        <div key={fila.detalle_id} style={rowFragmentStyle}>
                          <div style={{ ...cellStyle, fontWeight: 700, color: 'var(--vg-f-8fffb0)' }}>{formatCantidadFila(fila)}</div>
                          <div style={cellStyle}>{formatHora(fila.fecha_hora)}</div>
                          <div style={cellStyle}>#{fila.pedido_id}</div>
                          <div style={cellStyle}>{fila.nota_entrega_codigo || '—'}</div>
                        </div>
                      ))}
                      <div style={{ ...cellStyle, ...totalCellStyle, fontWeight: 800, color: 'var(--vg-f-8fffb0)' }}>
                        {Number(seccion.total_unidades) > 0 ? `${formatMonto(seccion.total_unidades)} u.` : ''}
                        {Number(seccion.total_unidades) > 0 && Number(seccion.total_kg) > 0 ? ' + ' : ''}
                        {Number(seccion.total_kg) > 0 ? `${formatMonto(seccion.total_kg)} kg` : ''}
                      </div>
                      <div style={{ ...cellStyle, ...totalCellStyle, fontWeight: 800 }}>Total: {seccion.total_lineas} línea(s)</div>
                      <div style={{ ...cellStyle, ...totalCellStyle }} />
                      <div style={{ ...cellStyle, ...totalCellStyle }} />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          <div style={summaryStyle}>
            {totalesGenerales.lineas} venta(s) en el período
            {totalesGenerales.unidades > 0 ? ` · ${formatMonto(totalesGenerales.unidades)} unidades` : ''}
            {totalesGenerales.kg > 0 ? ` · ${formatMonto(totalesGenerales.kg)} kg` : ''}
          </div>
        </section>
      ) : null}
    </section>
  );
}

const containerStyle = (isMobile) => ({ display: 'grid', gap: 16, padding: isMobile ? 6 : 10 });
const titleStyle = (isMobile) => ({ margin: 0, color: 'var(--vg-text-strong)', fontSize: isMobile ? 28 : 34 });
const subtitleStyle = { margin: '8px 0 0', color: 'var(--vg-f-d2c3c3)', maxWidth: 640, lineHeight: 1.6 };
const panelStyle = { display: 'grid', gap: 14, padding: 18, borderRadius: 20, border: '1px solid rgba(var(--vg-ink), 0.1)', background: 'linear-gradient(180deg, var(--vg-bg-card) 0%, var(--vg-s-080808-a980) 100%)' };
const sectionTitleStyle = { color: 'var(--vg-text-strong)', fontSize: 19, fontWeight: 700 };
const seccionBlockStyle = { display: 'grid', gap: 8 };
const seccionTituloStyle = { display: 'flex', alignItems: 'baseline', gap: 10, color: 'var(--vg-f-ff9d9d)', fontSize: 15, fontWeight: 800 };
const seccionCategoriaStyle = { color: 'var(--vg-f-c8bbbb)', fontSize: 11.5, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em' };
const emptyStyle = { minHeight: 80, display: 'grid', placeItems: 'center', borderRadius: 14, border: '1px dashed rgba(var(--vg-ink), 0.12)', color: 'var(--vg-f-c8bbbb)' };
const tableWrapStyle = { overflowX: 'auto' };
const tableStyle = { display: 'grid', gridTemplateColumns: 'minmax(120px,0.7fr) minmax(150px,0.9fr) minmax(90px,0.6fr) minmax(150px,0.9fr)', minWidth: 640, border: '1px solid rgba(var(--vg-ink), 0.08)', borderRadius: 14, overflow: 'hidden' };
const headStyle = { padding: '12px 14px', background: 'rgba(var(--vg-ink), 0.06)', color: 'var(--vg-f-ffb0b0)', fontSize: 12, letterSpacing: '0.1em', textTransform: 'uppercase', fontWeight: 800 };
const cellStyle = { padding: '14px', borderTop: '1px solid rgba(var(--vg-ink), 0.08)', color: 'var(--vg-f-f2e6e6)', display: 'grid', alignContent: 'center' };
const totalCellStyle = { background: 'rgba(var(--vg-ink), 0.04)' };
const rowFragmentStyle = { display: 'contents' };
const noticeStyle = { padding: '12px 14px', borderRadius: 12, border: '1px solid var(--vg-f-ff9191-a220)', background: 'rgba(255,98,98,0.12)', color: 'var(--vg-f-ffd8d8)' };
const printButtonStyle = { border: '1px solid rgba(var(--vg-ink), 0.14)', borderRadius: 999, padding: '10px 16px', background: 'rgba(var(--vg-ink), 0.04)', color: 'var(--vg-text-strong)', fontWeight: 700, cursor: 'pointer' };
const backButtonStyle = { display: 'inline-flex', alignItems: 'center', gap: 6, width: 'fit-content', border: 'none', borderRadius: 999, padding: '11px 18px', background: 'linear-gradient(90deg, #1d4ed8 0%, #3b82f6 100%)', color: '#fff', fontWeight: 700, cursor: 'pointer', boxShadow: '0 8px 20px rgba(37, 99, 235, 0.35)' };
const searchInputStyle = { width: '100%', boxSizing: 'border-box', borderRadius: 12, border: '1px solid rgba(var(--vg-ink), 0.14)', background: 'var(--vg-s-161010)', padding: '10px 12px', color: 'var(--vg-text-strong)', fontSize: 14 };
const searchWrapStyle = { maxWidth: 420 };
const summaryStyle = { color: 'var(--vg-f-c8bbbb)', fontSize: 13 };
const suggestionsPanelStyle = { position: 'absolute', top: '100%', left: 0, right: 0, marginTop: 6, zIndex: 5, borderRadius: 12, border: '1px solid rgba(var(--vg-ink), 0.14)', background: 'var(--vg-s-0a0808-a980)', boxShadow: '0 12px 30px rgba(0, 0, 0, calc(0.4 * var(--vg-shadow-k)))', padding: 8, display: 'grid', gap: 4, maxHeight: 260, overflowY: 'auto' };
const suggestionRowStyle = { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, border: '1px solid rgba(var(--vg-ink), 0.08)', borderRadius: 10, padding: '8px 10px', background: 'rgba(var(--vg-ink), 0.04)', cursor: 'pointer', textAlign: 'left' };
const quitarFiltroButtonStyle = { marginTop: 8, border: '1px solid var(--vg-f-ff9d9d-a350)', borderRadius: 999, padding: '6px 12px', background: 'rgba(145,33,33,0.2)', color: 'var(--vg-f-ff9d9d)', fontWeight: 700, fontSize: 12, cursor: 'pointer' };

export default AnalystMovimientoProductosPage;
