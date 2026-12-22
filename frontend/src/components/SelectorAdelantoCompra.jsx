import { useEffect, useState } from 'react';
import { formatearFecha } from '../utils/fechas';

export const URL_ADELANTOS = '/api/admin/compras/adelantos/';
export const nuevaSeleccionAdelanto = () => ({ opcion: 'no', proveedor: null, registro: null, tasa: '' });
const formato = new Intl.NumberFormat('es-VE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const montoAdelanto = (importe, moneda) => (moneda === 'VES' ? 'Bs ' : '$ ') + formato.format(Number(importe));

function unidades(valor, decimales) {
  const texto = String(valor ?? '').trim().replace(',', '.');
  if (!/^(\d+(\.\d*)?|\.\d+)$/.test(texto)) return null;
  const [entero, fraccion = ''] = texto.split('.');
  if (fraccion.length > decimales) return null;
  return BigInt(entero + fraccion.padEnd(decimales, '0'));
}

export function evaluarAdelanto(seleccion, moneda, total) {
  const { opcion, registro, tasa } = seleccion;
  if (!opcion) return { error: 'Indica si la compra tiene un adelanto del proveedor.' };
  if (opcion === 'no') return { payload: { tiene_adelanto: false } };
  if (!seleccion.proveedor) return { error: 'Selecciona un proveedor con adelantos pendientes.' };
  if (!registro) return { error: 'Selecciona un adelanto pendiente del proveedor.' };
  const cruzada = registro.moneda !== moneda;
  const tasaEntera = cruzada ? unidades(tasa, 4) : null;
  if (cruzada && (!tasaEntera || tasaEntera >= 1000000000000n)) {
    return { error: 'Indica la tasa pactada en Bs por dólar (hasta 4 decimales).', cruzada };
  }
  let aplicado = unidades(registro.importe, 2);
  const bruto = unidades(total, 2);
  if (bruto === null) return { error: 'Indica el total de la factura para calcular el saldo.', cruzada };
  if (cruzada) {
    aplicado = moneda === 'VES' ? (aplicado * tasaEntera + 5000n) / 10000n
      : (aplicado * 10000n + tasaEntera / 2n) / tasaEntera;
  }
  if (aplicado <= 0n || aplicado > bruto) {
    return { error: 'El adelanto debe ser mayor a cero y no puede exceder el total de la factura.', cruzada };
  }
  return {
    cruzada, aplicado: montoAdelanto(Number(aplicado) / 100, moneda),
    saldo: montoAdelanto(Number(bruto - aplicado) / 100, moneda),
    payload: { tiene_adelanto: true, adelanto_id: registro.id, ...(cruzada && { tasa_adelanto: tasa.replace(',', '.') }) },
  };
}

export default function SelectorAdelantoCompra({ seleccion, onChange, moneda, total, inputStyle }) {
  const [respuesta, setRespuesta] = useState(null);
  const { opcion, proveedor, registro, tasa } = seleccion;
  const activo = opcion === 'si';
  useEffect(() => {
    if (!activo) return undefined;
    const controller = new AbortController();
    fetch(URL_ADELANTOS + '?pendientes=1', { credentials: 'include', signal: controller.signal })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok || !data.ok) throw new Error(data.message);
        if (!controller.signal.aborted) setRespuesta({ adelantos: data.adelantos });
      }).catch(() => {
        if (!controller.signal.aborted) setRespuesta({ error: 'No se pudieron cargar los adelantos.' });
      });
    return () => controller.abort();
  }, [activo]);

  const porProveedor = new Map();
  for (const adelanto of respuesta?.adelantos || []) {
    const { proveedor_clave: clave, proveedor_nombre: nombre } = adelanto;
    if (!porProveedor.has(clave)) porProveedor.set(clave, { clave, nombre, adelantos: [] });
    porProveedor.get(clave).adelantos.push(adelanto);
  }
  const proveedores = [...porProveedor.values()].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'));
  const opciones = porProveedor.get(proveedor?.clave)?.adelantos || [];
  const estimacion = evaluarAdelanto(seleccion, moneda, total);
  const controlStyle = { ...inputStyle, fontFamily: 'inherit', fontWeight: 400 };

  const elegirProveedor = (clave) => {
    const grupo = porProveedor.get(clave);
    onChange({
      opcion, proveedor: grupo ? { clave: grupo.clave, nombre: grupo.nombre } : null,
      registro: grupo?.adelantos.length === 1 ? grupo.adelantos[0] : null,
      tasa: '',
    });
  };

  return (
    <fieldset style={fieldset}>
      <legend style={titulo}>Adelanto del proveedor</legend>
      <label style={campo}>
        ¿Hay un adelanto para esta compra?
        <select value={opcion} style={controlStyle} onChange={(e) => {
          setRespuesta(null);
          onChange({ ...nuevaSeleccionAdelanto(), opcion: e.target.value });
        }}>
          <option value="no">Sin adelanto</option>
          <option value="si">Con adelanto</option>
        </select>
      </label>
      {activo && (
        <>
          <label style={campo}>
            Proveedor con adelantos pendientes
            <select value={proveedor?.clave || ''} disabled={!proveedores.length} style={controlStyle}
              onChange={(e) => elegirProveedor(e.target.value)}>
              <option value="">
                {!respuesta ? 'Cargando proveedores…' : respuesta.error || (
                  proveedores.length ? 'Selecciona un proveedor' : 'No hay proveedores con adelantos pendientes'
                )}
              </option>
              {proveedores.map(({ clave, nombre, adelantos }) => (
                <option key={clave} value={clave}>{nombre} ({adelantos.length})</option>
              ))}
            </select>
          </label>
          {opciones.length > 0 && (
            <label style={campo}>Adelanto pendiente
              <select value={registro?.id || ''} style={controlStyle} disabled={opciones.length === 1}
                onChange={(e) => onChange({
                  ...seleccion, registro: opciones.find((a) => String(a.id) === e.target.value) || null, tasa: '',
                })}>
                {opciones.length > 1 && <option value="">Selecciona un adelanto</option>}
                {opciones.map((a) => (
                  <option key={a.id} value={a.id}>
                    #{a.id} · {montoAdelanto(a.importe, a.moneda)} · {formatearFecha(a.fecha_pago)}
                    {a.referencia && ' · Ref. ' + a.referencia}
                  </option>
                ))}
              </select>
            </label>
          )}
          {estimacion.cruzada && (
            <label style={campo}>Tasa pactada con el proveedor (Bs por dólar)
              <input type="number" step="0.0001" min="0.0001" value={tasa} style={controlStyle}
                onChange={(e) => onChange({ ...seleccion, tasa: e.target.value })} />
            </label>
          )}
          {estimacion.saldo && <strong>Adelanto aplicado {estimacion.aplicado} · Saldo pendiente {estimacion.saldo}</strong>}
          {registro && estimacion.error && <span role="status">{estimacion.error}</span>}
        </>
      )}
    </fieldset>
  );
}

const titulo = { color: 'var(--vg-text-strong)', fontSize: 17, fontWeight: 700 };
const campo = {
  display: 'grid', gap: 6, minWidth: 0,
  color: 'var(--vg-f-f0b4b4)', fontSize: 12.5, fontWeight: 700,
};
const fieldset = { display: 'grid', gap: 10, minWidth: 0, border: '1px solid rgba(var(--vg-ink), 0.16)',
  borderRadius: 12, margin: '12px 0', padding: 12, color: 'var(--vg-text-strong)', fontSize: 13 };
