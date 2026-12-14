import { Fragment, useCallback, useEffect, useMemo, useState } from 'react';
import Toast from './Toast';
import useToast from '../hooks/useToast';
import {
  ESTADO_LOTE_ESTILO,
  formatFecha,
  formatFechaHora,
  formatMonto,
  imprimirLoteEnNavegador,
  postLotePos,
} from '../utils/lotesPos';
import { RangoFechas } from './FiltroFechas';

function todayIso() {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  const local = new Date(now.getTime() - offset * 60000);
  return local.toISOString().slice(0, 10);
}

function daysAgoIso(days) {
  const now = new Date();
  now.setDate(now.getDate() - days);
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

const ESTADOS = [
  ['', 'Todos'],
  ['abierto', 'Abiertos'],
  ['cerrado', 'Cerrados (por acreditar)'],
  ['acreditado', 'Acreditados'],
  ['anulado', 'Anulados'],
];

const MOTIVO_TITULOS = {
  reabrir: 'Reabrir lote',
  anular: 'Anular lote',
  revertir: 'Revertir acreditación',
};

const MOTIVO_AYUDA = {
  reabrir: 'El lote vuelve a estar abierto y recibirá cobros de nuevo. Solo se puede si el método no tiene otro lote abierto.',
  anular: 'El lote queda anulado; sus cobros pasan al lote abierto actual del método.',
  revertir: 'El monto se quita del saldo de la cuenta y el lote vuelve a quedar cerrado (por acreditar).',
};

// Lotes de punto de venta (POS): el dinero cobrado por punto de venta no suma al
// saldo de la cuenta hasta que se acredita. Flujo: el lote se cierra (a mano o al
// cerrar la caja); cuando el personal revisa el punto/banco y el lote cayo, toca
// "Acreditar" y el monto suma de una vez a la cuenta.
function LotesPOSPage({ isMobile, onBack }) {
  const [desde, setDesde] = useState(() => daysAgoIso(30));
  const [hasta, setHasta] = useState(todayIso());
  const [estado, setEstado] = useState('');
  const [metodoId, setMetodoId] = useState('');
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);
  const [modal, setModal] = useState(null); // { modo: 'detalle' | 'reabrir' | 'anular' | 'revertir', lote }
  const { toast, showSuccess, showError, hideToast } = useToast();

  const loadLotes = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ desde, hasta });
      if (estado) params.set('estado', estado);
      if (metodoId) params.set('metodo_pago_id', metodoId);
      const response = await fetch(`/api/admin/lotes-pos/?${params.toString()}`, { credentials: 'include', cache: 'no-store' });
      const json = await response.json();
      if (!response.ok || !json.ok) {
        throw new Error(json.message || 'No se pudieron cargar los lotes.');
      }
      setData(json);
    } catch (requestError) {
      setError(requestError.message || 'No se pudieron cargar los lotes.');
      setData(null);
    } finally {
      setLoading(false);
    }
  }, [desde, hasta, estado, metodoId]);

  useEffect(() => {
    loadLotes();
  }, [loadLotes]);

  const lotes = data?.lotes || [];
  const esAdmin = Boolean(data?.es_admin);

  const porAcreditar = useMemo(() => {
    const pendientes = lotes.filter((lote) => lote.estado === 'abierto' || lote.estado === 'cerrado');
    return {
      cantidad: pendientes.length,
      total: pendientes.reduce((acc, lote) => acc + Number(lote.monto_usd || 0), 0),
    };
  }, [lotes]);

  const ejecutar = async (payload, confirmacion) => {
    if (confirmacion && !window.confirm(confirmacion)) {
      return;
    }
    setWorking(true);
    try {
      const json = await postLotePos(payload);
      showSuccess(json.message || 'Listo.');
      await loadLotes();
    } catch (requestError) {
      showError(requestError.message);
    } finally {
      setWorking(false);
    }
  };

  const cerrarLote = (lote) => ejecutar(
    { action: 'cerrar_lote', lote_id: lote.id },
    `¿Cerrar ${lote.codigo} por Bs ${formatMonto(lote.monto_bs)}? Se imprimirá el detalle de cada cobro para compararlo con el cierre del punto, y los próximos cobros de ${lote.metodo_pago_nombre} abrirán un lote nuevo.`,
  );

  // Reimprime en la impresora de caja el detalle del lote (un renglon por cobro, con su nota de entrega).
  const imprimirLote = (lote) => ejecutar({ action: 'imprimir_lote', lote_id: lote.id });

  // Misma informacion en una hoja para imprimir desde la PC (si la impresora termica no esta disponible).
  const imprimirEnPc = async (lote) => {
    setWorking(true);
    try {
      const response = await fetch(`/api/admin/lotes-pos/?lote_id=${lote.id}`, { credentials: 'include', cache: 'no-store' });
      const json = await response.json();
      if (!response.ok || !json.ok) throw new Error(json.message || 'No se pudo cargar el lote.');
      imprimirLoteEnNavegador(json.lote);
    } catch (requestError) {
      showError(requestError.message);
    } finally {
      setWorking(false);
    }
  };

  const acreditarLote = (lote) => ejecutar(
    { action: 'acreditar_lote', lote_id: lote.id },
    `¿El ${lote.codigo} ya cayó en el banco? Se sumarán Bs ${formatMonto(lote.monto_bs)} ($${formatMonto(lote.monto_usd)}) al saldo de ${lote.metodo_pago_nombre}.`,
  );

  return (
    <section style={containerStyle(isMobile)}>
      <Toast toast={toast} onClose={hideToast} />

      <div className="no-print">
        <button type="button" onClick={onBack} style={backButtonStyle}>← Volver a Contabilidad</button>
      </div>

      <div>
        <h2 style={titleStyle(isMobile)}>Lotes de punto de venta</h2>
        <p style={subtitleStyle}>
          El dinero cobrado por punto de venta no suma a la cuenta hasta que el lote se acredita. Cierra el lote y, cuando revises el punto
          o el banco y el lote haya caído, toca <strong>Acreditar</strong>: el monto se suma de una vez al saldo.
        </p>
      </div>

      <section style={panelStyle}>
        <div className="no-print" style={filtrosStyle(isMobile)}>
          <RangoFechas
            desde={desde}
            hasta={hasta}
            onChange={(rango) => { setDesde(rango.desde); setHasta(rango.hasta); }}
          />
          <label style={fieldStyle}>Estado
            <select value={estado} onChange={(event) => setEstado(event.target.value)} style={inputStyle} className="admin-dark-select">
              {ESTADOS.map(([valor, etiqueta]) => <option key={valor} value={valor}>{etiqueta}</option>)}
            </select>
          </label>
          <label style={fieldStyle}>Método
            <select value={metodoId} onChange={(event) => setMetodoId(event.target.value)} style={inputStyle} className="admin-dark-select">
              <option value="">Todos</option>
              {(data?.metodos_pos || []).map((metodo) => <option key={metodo.id} value={metodo.id}>{metodo.nombre}</option>)}
            </select>
          </label>
        </div>
        <div style={{ color: 'var(--vg-f-c8bbbb)', fontSize: 13 }}>
          {porAcreditar.cantidad} lote(s) sin acreditar · <strong style={{ color: 'var(--vg-f-ffe3a3)' }}>${formatMonto(porAcreditar.total)}</strong> por acreditar
          <span style={{ color: 'var(--vg-f-a89999)' }}> (los lotes abiertos o cerrados siempre se muestran, sin importar el rango)</span>
        </div>

        {loading ? <div style={emptyStyle}>Cargando lotes...</div> : null}
        {!loading && error ? <div style={noticeStyle}>{error}</div> : null}
        {!loading && !error && lotes.length === 0 ? <div style={emptyStyle}>No hay lotes en este rango.</div> : null}

        {!loading && !error && lotes.length > 0 ? (
          <div style={tableWrapStyle}>
            <div style={tableStyle}>
              <div style={headStyle}>Lote</div>
              <div style={headStyle}>Método</div>
              <div style={headStyle}>Operación</div>
              <div style={headStyle}>Movimientos</div>
              <div style={headStyle}>Monto</div>
              <div style={headStyle}>Estado</div>
              <div style={headStyle}>Acciones</div>
              {lotes.map((lote) => (
                <Fragment key={lote.id}>
                  <div style={cellStyle}><strong>{lote.codigo}</strong></div>
                  <div style={cellStyle}>
                    {lote.metodo_pago_nombre}
                    {lote.cuenta_bancaria ? <span style={mutedStyle}>{lote.cuenta_bancaria}</span> : null}
                  </div>
                  <div style={cellStyle}>{formatFecha(lote.fecha_operacion)}</div>
                  <div style={cellStyle}>{lote.num_movimientos ?? lote.num_pagos}</div>
                  <div style={cellStyle}>
                    <strong>Bs {formatMonto(lote.monto_bs)}</strong>
                    <span style={mutedStyle}>${formatMonto(lote.monto_usd)}</span>
                  </div>
                  <div style={cellStyle}>
                    <span style={{ ...badgeStyle, ...(ESTADO_LOTE_ESTILO[lote.estado] || {}) }}>{lote.estado_label}</span>
                    {lote.estado === 'acreditado' ? <span style={mutedStyle}>{formatFecha(lote.fecha_abono)}</span> : null}
                  </div>
                  <div style={cellActionsStyle}>
                    <button type="button" style={miniButtonStyle} onClick={() => setModal({ modo: 'detalle', lote })}>Ver</button>
                    {lote.estado === 'abierto' && (lote.num_movimientos ?? lote.num_pagos) > 0 ? (
                      <button type="button" style={miniButtonStyle} disabled={working} onClick={() => cerrarLote(lote)}>Cerrar lote</button>
                    ) : null}
                    {lote.estado !== 'anulado' && (lote.num_movimientos ?? lote.num_pagos) > 0 ? (
                      <button type="button" style={miniButtonStyle} disabled={working} onClick={() => imprimirLote(lote)}>Imprimir</button>
                    ) : null}
                    {lote.estado === 'cerrado' ? (
                      <button type="button" style={miniPrimaryStyle} disabled={working} onClick={() => acreditarLote(lote)}>Acreditar</button>
                    ) : null}
                    {esAdmin && lote.estado === 'cerrado' ? (
                      <>
                        <button type="button" style={miniButtonStyle} onClick={() => setModal({ modo: 'reabrir', lote })}>Reabrir</button>
                        <button type="button" style={miniDangerStyle} onClick={() => setModal({ modo: 'anular', lote })}>Anular</button>
                      </>
                    ) : null}
                    {esAdmin && lote.estado === 'acreditado' ? (
                      <button type="button" style={miniDangerStyle} onClick={() => setModal({ modo: 'revertir', lote })}>Revertir</button>
                    ) : null}
                    {esAdmin && lote.estado === 'abierto' && (lote.num_movimientos ?? lote.num_pagos) === 0 ? (
                      <button type="button" style={miniDangerStyle} onClick={() => setModal({ modo: 'anular', lote })}>Anular</button>
                    ) : null}
                  </div>
                </Fragment>
              ))}
            </div>
          </div>
        ) : null}
      </section>

      {modal ? (
        <LoteModal
          modo={modal.modo}
          lote={modal.lote}
          onClose={() => setModal(null)}
          esAdmin={esAdmin}
          onPrintLote={imprimirLote}
          onPrintPc={imprimirEnPc}
          onDone={(mensaje) => {
            setModal(null);
            showSuccess(mensaje);
            loadLotes();
          }}
        />
      ) : null}
    </section>
  );
}

// Detalle de un lote (con sus cobros) y las acciones que piden motivo
// (reabrir, anular, revertir una acreditacion).
function LoteModal({ modo, lote: loteInicial, onClose, onDone, onPrintLote, onPrintPc, esAdmin }) {
  const [lote, setLote] = useState(loteInicial);
  const [motivo, setMotivo] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [moviendo, setMoviendo] = useState(null);
  const [ingresoParaAgregar, setIngresoParaAgregar] = useState(null);
  const [metodos, setMetodos] = useState([]);
  const [notasEntrega, setNotasEntrega] = useState([]);
  const [cargandoNotas, setCargandoNotas] = useState(false);
  const [errorNotas, setErrorNotas] = useState('');
  const [notaEntregaId, setNotaEntregaId] = useState('');

  useEffect(() => {
    if (modo !== 'detalle' || !esAdmin || loteInicial.estado !== 'cerrado') return undefined;
    let cancelado = false;
    fetch('/api/metodos-pago/', { credentials: 'include', cache: 'no-store' })
      .then((response) => response.json())
      .then((json) => {
        if (!cancelado && json.ok) setMetodos(json.metodos_pago || []);
      })
      .catch(() => {});
    return () => {
      cancelado = true;
    };
  }, [modo, esAdmin, loteInicial.estado]);


  const agregarIngresoExtra = async (event) => {
    event.preventDefault();
    setError('');
    if (!motivo.trim()) {
      setError('El motivo es obligatorio.');
      return;
    }
    setSaving(true);
    try {
      const json = await postLotePos({
        action: 'agregar_ingreso_extra',
        lote_id: lote.id,
        ingreso_extra_id: ingresoParaAgregar.id,
        nota_entrega_id: notaEntregaId || null,
        motivo,
      });
      onDone(json.message || 'Ingreso extra agregado al lote.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    if (modo !== 'detalle' || !esAdmin || !['abierto', 'cerrado', 'acreditado'].includes(loteInicial.estado)) return undefined;
    let cancelado = false;
    const isoLocal = (fecha) => {
      const local = new Date(fecha.getTime() - fecha.getTimezoneOffset() * 60000);
      return local.toISOString().slice(0, 10);
    };
    const fechaOperacion = loteInicial.fecha_operacion
      ? new Date(`${loteInicial.fecha_operacion}T00:00:00`)
      : new Date();
    const desde = new Date(fechaOperacion);
    const hasta = new Date(fechaOperacion);
    desde.setDate(desde.getDate() - 30);
    hasta.setDate(hasta.getDate() + 90);
    const params = new URLSearchParams({ desde: isoLocal(desde), hasta: isoLocal(hasta) });
    setCargandoNotas(true);
    setErrorNotas('');
    fetch(`/api/notas-entrega/?${params.toString()}`, { credentials: 'include', cache: 'no-store' })
      .then(async (response) => {
        const json = await response.json();
        if (!response.ok || !json.ok) throw new Error(json.message || 'No se pudieron cargar las notas de entrega.');
        if (!cancelado) setNotasEntrega(Array.isArray(json.notas_entrega) ? json.notas_entrega : []);
      })
      .catch((requestError) => {
        if (!cancelado) setErrorNotas(requestError.message || 'No se pudieron cargar las notas de entrega.');
      })
      .finally(() => {
        if (!cancelado) setCargandoNotas(false);
      });
    return () => {
      cancelado = true;
    };
  }, [modo, esAdmin, loteInicial.estado, loteInicial.fecha_operacion]);

  useEffect(() => {
    if (modo !== 'detalle') return undefined;
    let cancelado = false;
    fetch(`/api/admin/lotes-pos/?lote_id=${loteInicial.id}`, { credentials: 'include', cache: 'no-store' })
      .then((response) => response.json())
      .then((json) => {
        if (cancelado) return;
        if (json.ok) setLote(json.lote);
        else setError(json.message || 'No se pudo cargar el detalle.');
      })
      .catch(() => { if (!cancelado) setError('No se pudo cargar el detalle del lote.'); });
    return () => {
      cancelado = true;
    };
  }, [modo, loteInicial.id]);

  const submit = async (event) => {
    event.preventDefault();
    setError('');
    if (!motivo.trim()) {
      setError('El motivo es obligatorio.');
      return;
    }
    const action = { reabrir: 'reabrir_lote', anular: 'anular_lote', revertir: 'revertir_acreditacion' }[modo];
    setSaving(true);
    try {
      const json = await postLotePos({ action, lote_id: lote.id, motivo });
      onDone(json.message || 'Listo.');
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };

  const puedeMover = esAdmin && ['abierto', 'cerrado'].includes(lote.estado);
  const abrirTraslado = (registro) => {
    setIngresoParaAgregar(null);
    setError('');
    setMoviendo(registro);
  };
  if (moviendo) {
    return (
      <TrasladoModal lote={lote} registro={moviendo} metodos={metodos}
        onCancel={() => setMoviendo(null)} onDone={onDone} />
    );
  }

  return (
    <div style={backdropStyle} onClick={saving ? undefined : onClose}>
      <div style={modalCardStyle} onClick={(event) => event.stopPropagation()}>
        <div style={modalTitleStyle}>{modo === 'detalle' ? `${lote.codigo} — detalle` : `${MOTIVO_TITULOS[modo]} ${lote.codigo}`}</div>
        <div style={{ color: 'var(--vg-f-c8bbbb)', fontSize: 13 }}>
          {lote.metodo_pago_nombre}{lote.cuenta_bancaria ? ` · ${lote.cuenta_bancaria}` : ''} · operado el {formatFecha(lote.fecha_operacion)} · {lote.num_movimientos ?? lote.num_pagos} movimiento(s)
        </div>
        <div style={{ color: 'var(--vg-text-strong)', fontWeight: 800, fontSize: 20 }}>
          Bs {formatMonto(lote.monto_bs)} <span style={{ color: 'var(--vg-f-c8bbbb)', fontSize: 14, fontWeight: 600 }}>· ${formatMonto(lote.monto_usd)}</span>
        </div>

        {modo === 'detalle' ? (
          <div style={{ display: 'grid', gap: 10 }}>
            <div style={{ color: 'var(--vg-f-c8bbbb)', fontSize: 12.5 }}>
              {lote.estado === 'anulado' ? 'Anulado' : lote.fecha_cierre ? `Cerrado ${formatFechaHora(lote.fecha_cierre)}${lote.cerrado_por ? ` por ${lote.cerrado_por}` : ''}` : 'Abierto'}
              {lote.estado === 'acreditado' ? ` · Acreditado ${formatFechaHora(lote.fecha_acreditacion)}${lote.acreditado_por ? ` por ${lote.acreditado_por}` : ''}` : ''}
            </div>
            {error && !ingresoParaAgregar && <div style={noticeStyle}>{error}</div>}
            {lote.notas && (
              <details style={{ color: 'var(--vg-f-d2c3c3)', fontSize: 12.5, whiteSpace: 'pre-wrap' }}>
                <summary style={{ cursor: 'pointer' }}>Notas del lote</summary>
                {lote.notas}
              </details>
            )}
            {lote.traslados?.length > 0 && <HistorialTraslados traslados={lote.traslados} />}
            {lote.pagos?.length > 0 ? (
              <div style={{ display: 'grid', gap: 4 }}>
                <div style={sectionLabelStyle}>Cobros del lote</div>
                {lote.pagos.map((pago) => (
                  <div
                    key={pago.id}
                    style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13, color: pago.estado === 'anulado' ? 'var(--vg-f-8c7f7f)' : 'var(--vg-f-f2e6e6)', textDecoration: pago.estado === 'anulado' ? 'line-through' : 'none' }}
                  >
                    <span>{pago.origen} · {formatFechaHora(pago.fecha_pago)}{pago.referencia ? ` · ${pago.referencia}` : ''}</span>
                    <span>
                      {pago.monto_bs ? <strong>{`Bs ${formatMonto(pago.monto_bs)}`}</strong> : null}{pago.monto_bs ? ' · ' : ''}${formatMonto(pago.monto_usd)}
                      {puedeMover && pago.estado === 'completado' && (
                        <button type="button" style={moverButtonStyle} disabled={saving}
                          onClick={() => abrirTraslado({ ...pago, tipo: 'pago', tipo_label: 'Cobro' })}>
                          Mover
                        </button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
            {lote.ingresos_extra?.length ? (
              <div style={{ display: 'grid', gap: 4 }}>
                <div style={sectionLabelStyle}>Propinas y pagos extra del lote</div>
                {lote.ingresos_extra.map((ingreso) => (
                  <div key={`ingreso-${ingreso.id}`} style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: 13, color: 'var(--vg-f-f2e6e6)' }}>
                    <span>
                      {ingreso.tipo_label} · {formatFechaHora(ingreso.fecha_creacion)}
                      {ingreso.nota_entrega_codigo ? ` · Nota ${ingreso.nota_entrega_codigo}` : ''}
                      {ingreso.descripcion ? ` · ${ingreso.descripcion}` : ''}
                    </span>
                    <span>
                      {ingreso.monto_bs && <strong>Bs {formatMonto(ingreso.monto_bs)} · </strong>}${formatMonto(ingreso.monto_usd)}
                      {puedeMover && (
                        <button type="button" style={moverButtonStyle} disabled={saving} onClick={() => abrirTraslado(ingreso)}>Mover</button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            ) : null}
            {esAdmin && lote.ingresos_extra_disponibles?.length ? (
              <div style={{ display: 'grid', gap: 6 }}>
                <div style={sectionLabelStyle}>Ingresos extra sin lote de este día</div>
                {lote.ingresos_extra_disponibles.map((ingreso) => (
                  <div key={`disponible-${ingreso.id}`} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--vg-f-f2e6e6)' }}>
                    <span>
                      {ingreso.tipo_label}
                      {ingreso.nota_entrega_codigo ? ` · Nota ${ingreso.nota_entrega_codigo}` : ''}
                      {ingreso.descripcion ? ` · ${ingreso.descripcion}` : ''}
                      {' · '}{formatFechaHora(ingreso.fecha_creacion)}
                    </span>
                    <button
                      type="button"
                      style={moverButtonStyle}
                      onClick={() => {
                        setIngresoParaAgregar(ingreso);
                        setNotaEntregaId(ingreso.nota_entrega_id ? String(ingreso.nota_entrega_id) : '');
                        setMotivo('');
                        setError('');
                      }}
                    >
                      Agregar al lote
                    </button>
                  </div>
                ))}
              </div>
            ) : null}
            {ingresoParaAgregar ? (
              <form onSubmit={agregarIngresoExtra} style={moverFormStyle}>
                <div style={{ color: 'var(--vg-text-strong)', fontWeight: 700 }}>
                  Agregar {ingresoParaAgregar.tipo_label} de ${formatMonto(ingresoParaAgregar.monto)} al {lote.codigo}
                  {ingresoParaAgregar.nota_entrega_codigo ? ` · Nota ${ingresoParaAgregar.nota_entrega_codigo}` : ''}
                </div>
                {lote.estado === 'acreditado' ? (
                  <div style={mutedStyle}>
                    El lote ya está acreditado; se actualizará su desglose histórico sin cambiar su estado ni volver a acreditar.
                  </div>
                ) : null}
                {ingresoParaAgregar.tipo === 'pago_extra' && !ingresoParaAgregar.nota_entrega_id ? (
                  <label style={fieldStyle}>Nota de entrega (obligatoria)
                    <select
                      value={notaEntregaId}
                      onChange={(event) => setNotaEntregaId(event.target.value)}
                      style={inputStyle}
                      className="admin-dark-select"
                      disabled={cargandoNotas || Boolean(errorNotas)}
                      required
                    >
                      <option value="">{cargandoNotas ? 'Cargando notas...' : 'Selecciona una nota...'}</option>
                      {notasEntrega.map((nota) => (
                        <option key={nota.id} value={nota.id}>
                          {nota.codigo} · {new Date(nota.fecha_emision).toLocaleDateString('es-VE')}
                        </option>
                      ))}
                    </select>
                    {errorNotas ? <div style={noticeStyle}>{errorNotas}</div> : null}
                    {!cargandoNotas && !errorNotas && notasEntrega.length === 0 ? (
                      <div style={mutedStyle}>No hay notas de entrega para el período del lote.</div>
                    ) : null}
                  </label>
                ) : null}
                <label style={fieldStyle}>Motivo (obligatorio, queda anotado)
                  <input type="text" value={motivo} onChange={(event) => setMotivo(event.target.value)} style={inputStyle} />
                </label>
                {error ? <div style={noticeStyle}>{error}</div> : null}
                <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
                  <button type="button" onClick={() => setIngresoParaAgregar(null)} disabled={saving} style={secondaryButtonStyle}>Cancelar</button>
                  <button
                    type="submit"
                    disabled={saving || (ingresoParaAgregar.tipo === 'pago_extra' && !ingresoParaAgregar.nota_entrega_id && (!notaEntregaId || cargandoNotas || Boolean(errorNotas)))}
                    style={primaryButtonStyle}
                  >
                    {saving ? 'Agregando...' : 'Confirmar ingreso'}
                  </button>
                </div>
              </form>
            ) : null}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, flexWrap: 'wrap' }}>
              {lote.estado !== 'anulado' && (lote.num_movimientos ?? lote.num_pagos) > 0 ? (
                <>
                  <button type="button" onClick={() => onPrintLote(lote)} style={secondaryButtonStyle}>Imprimir en caja</button>
                  <button type="button" onClick={() => onPrintPc(lote)} style={secondaryButtonStyle}>Imprimir en la PC</button>
                </>
              ) : null}
              <button type="button" onClick={onClose} style={secondaryButtonStyle}>Cerrar</button>
            </div>
          </div>
        ) : (
          <form onSubmit={submit} style={{ display: 'grid', gap: 12 }}>
            <div style={{ color: 'var(--vg-f-d2c3c3)', fontSize: 13.5 }}>{MOTIVO_AYUDA[modo]}</div>
            <label style={fieldStyle}>Motivo (obligatorio, queda anotado en el lote)
              <input type="text" value={motivo} onChange={(event) => setMotivo(event.target.value)} style={inputStyle} autoFocus />
            </label>
            {error ? <div style={noticeStyle}>{error}</div> : null}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button type="button" onClick={onClose} disabled={saving} style={secondaryButtonStyle}>Cancelar</button>
              <button type="submit" disabled={saving} style={modo === 'reabrir' ? primaryButtonStyle : dangerButtonStyle}>
                {saving ? 'Guardando...' : MOTIVO_TITULOS[modo]}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}

const containerStyle = (isMobile) => ({ display: 'grid', gap: 16, padding: isMobile ? 6 : 10 });
const titleStyle = (isMobile) => ({ margin: 0, color: 'var(--vg-text-strong)', fontSize: isMobile ? 28 : 34 });
const subtitleStyle = { margin: '8px 0 0', color: 'var(--vg-f-d2c3c3)', maxWidth: 720, lineHeight: 1.6 };
const panelStyle = { display: 'grid', gap: 14, padding: 18, borderRadius: 20, border: '1px solid rgba(var(--vg-ink), 0.1)', background: 'linear-gradient(180deg, var(--vg-bg-card) 0%, var(--vg-s-080808-a980) 100%)' };
const emptyStyle = { minHeight: 80, display: 'grid', placeItems: 'center', borderRadius: 14, border: '1px dashed rgba(var(--vg-ink), 0.12)', color: 'var(--vg-f-c8bbbb)' };
const noticeStyle = { padding: '12px 14px', borderRadius: 12, border: '1px solid var(--vg-f-ff9191-a220)', background: 'rgba(255,98,98,0.12)', color: 'var(--vg-f-ffd8d8)' };
const filtrosStyle = (isMobile) => ({ display: 'grid', gridTemplateColumns: isMobile ? '1fr 1fr' : 'repeat(4, minmax(150px, 220px))', gap: 12 });
const fieldStyle = { display: 'grid', gap: 6, color: 'var(--vg-f-f2e6e6)', fontSize: 13, fontWeight: 700 };
const inputStyle = { borderRadius: 12, border: '1px solid rgba(var(--vg-ink), 0.14)', background: 'var(--vg-s-161010)', padding: '10px 12px', color: 'var(--vg-text-strong)', width: '100%', boxSizing: 'border-box' };
const mutedStyle = { color: 'var(--vg-f-a89999)', fontSize: 12, display: 'block' };
const sectionLabelStyle = { color: 'var(--vg-f-ffb0b0)', fontSize: 11.5, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.06em' };
const tableWrapStyle = { overflowX: 'auto' };
const tableStyle = { display: 'grid', gridTemplateColumns: 'minmax(110px,0.7fr) minmax(150px,1fr) minmax(100px,0.6fr) minmax(70px,0.4fr) minmax(140px,0.9fr) minmax(120px,0.7fr) minmax(260px,1.5fr)', minWidth: 950, border: '1px solid rgba(var(--vg-ink), 0.08)', borderRadius: 14, overflow: 'hidden' };
const headStyle = { padding: '12px 14px', background: 'rgba(var(--vg-ink), 0.06)', color: 'var(--vg-f-ffb0b0)', fontSize: 12, letterSpacing: '0.1em', textTransform: 'uppercase', fontWeight: 800 };
const cellStyle = { padding: '12px 14px', borderTop: '1px solid rgba(var(--vg-ink), 0.08)', color: 'var(--vg-f-f2e6e6)', display: 'grid', alignContent: 'center', gap: 2 };
const cellActionsStyle = { ...cellStyle, display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' };
const badgeStyle = { fontSize: 11, fontWeight: 800, padding: '3px 10px', borderRadius: 999, textTransform: 'uppercase', letterSpacing: '0.04em', width: 'fit-content' };
const miniButtonStyle = { border: '1px solid rgba(var(--vg-ink), 0.18)', borderRadius: 999, padding: '6px 12px', background: 'rgba(var(--vg-ink), 0.05)', color: 'var(--vg-text-strong)', fontWeight: 700, cursor: 'pointer', fontSize: 12.5 };
const miniPrimaryStyle = { ...miniButtonStyle, border: 'none', background: 'linear-gradient(90deg, #15803d 0%, #22c55e 100%)', padding: '7px 16px', fontSize: 13 };
const miniDangerStyle = { ...miniButtonStyle, border: '1px solid var(--vg-f-ff7e7e-a400)', background: 'rgba(145,33,33,0.25)', color: 'var(--vg-f-ffd3d3)' };
const secondaryButtonStyle = { border: '1px solid rgba(var(--vg-ink), 0.18)', borderRadius: 999, padding: '10px 18px', background: 'rgba(var(--vg-ink), 0.05)', color: 'var(--vg-text-strong)', fontWeight: 700, cursor: 'pointer' };
const primaryButtonStyle = { border: 'none', borderRadius: 999, padding: '10px 18px', background: 'linear-gradient(90deg, #bf1f1f 0%, var(--vg-accent-primary) 100%)', color: '#fff', fontWeight: 700, cursor: 'pointer' };
const dangerButtonStyle = { border: '1px solid var(--vg-f-ff7e7e-a400)', borderRadius: 999, padding: '10px 18px', background: 'rgba(145,33,33,0.45)', color: 'var(--vg-f-ffd3d3)', fontWeight: 700, cursor: 'pointer' };
const backButtonStyle = { display: 'inline-flex', alignItems: 'center', gap: 6, width: 'fit-content', border: 'none', borderRadius: 999, padding: '11px 18px', background: 'linear-gradient(90deg, #1d4ed8 0%, #3b82f6 100%)', color: '#fff', fontWeight: 700, cursor: 'pointer', boxShadow: '0 8px 20px rgba(37, 99, 235, 0.35)' };
const backdropStyle = { position: 'fixed', inset: 0, background: 'rgba(0, 0, 0, 0.65)', display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', placeItems: 'center', zIndex: 1000, padding: 16, overflowY: 'auto' };
const modalCardStyle = { width: 'min(640px, 100%)', maxHeight: '92vh', boxSizing: 'border-box', overflowY: 'auto', display: 'grid', gridTemplateColumns: 'minmax(0, 1fr)', gap: 14, padding: 22, borderRadius: 20, border: '1px solid rgba(var(--vg-ink), 0.14)', background: 'var(--vg-s-140b0b)', boxShadow: '0 30px 80px rgba(0, 0, 0, calc(0.6 * var(--vg-shadow-k)))' };
const moverButtonStyle = { marginLeft: 10, border: '1px solid rgba(var(--vg-ink), 0.18)', borderRadius: 999, padding: '2px 10px', background: 'rgba(var(--vg-ink), 0.05)', color: 'var(--vg-text-strong)', fontWeight: 700, cursor: 'pointer', fontSize: 12 };
const moverFormStyle = { display: 'grid', gap: 10, padding: 14, borderRadius: 14, border: '1px solid var(--vg-f-ffcf85-a350)', background: 'rgba(255,207,133,0.05)' };
const modalTitleStyle = { color: 'var(--vg-text-strong)', fontSize: 21, fontWeight: 800 };

function SaldosTraslado({ saldos, origen, destino }) {
  return (
    <div style={{ display: 'grid', gap: 10, fontSize: 13 }}>
      {['origen', 'destino'].map((lado) => (
        <div key={lado} style={{ display: 'grid', gap: 6 }}>
          <div style={sectionLabelStyle}>{lado} · {lado === 'origen' ? origen : destino}</div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
            {['antes', 'despues'].map((cuando) => (
              <div key={cuando} style={{ background: 'rgba(var(--vg-ink), 0.05)', padding: 10, borderRadius: 10, overflowWrap: 'anywhere' }}>
                <span style={mutedStyle}>{cuando === 'antes' ? 'Antes' : 'Después'}</span>
                <strong style={{ display: 'block', margin: '4px 0' }}>Bs {formatMonto(saldos[lado][cuando].bs)}</strong>
                <span style={mutedStyle}>${formatMonto(saldos[lado][cuando].usd)}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function HistorialTraslados({ traslados }) {
  return (
    <details style={{ color: 'var(--vg-text-strong)', fontSize: 13, overflowWrap: 'anywhere' }}>
      <summary style={{ cursor: 'pointer', fontWeight: 700 }}>Historial de traslados ({traslados.length})</summary>
      {traslados.map((t) => (
        <details key={t.id} style={{ padding: '10px 0', borderBottom: '1px solid rgba(var(--vg-ink), 0.12)' }}>
          <summary style={{ cursor: 'pointer' }}>
            {t.origen} → {t.destino} · {t.tipo_label} #{t.registro_id} · Bs {formatMonto(t.monto_bs)} · ${formatMonto(t.monto_usd)}
            <span style={mutedStyle}>{formatFechaHora(t.fecha)} · {t.usuario}</span>
          </summary>
          <p>{t.motivo}</p>
          <SaldosTraslado saldos={t.saldos} origen={t.origen} destino={t.destino} />
        </details>
      ))}
    </details>
  );
}

function TrasladoModal({ lote, registro, metodos, onCancel, onDone }) {
  const [cuenta, setCuenta] = useState(false);
  const [destinoId, setDestinoId] = useState('');
  const [motivo, setMotivo] = useState('');
  const [vista, setVista] = useState(null);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [revision, setRevision] = useState(0);
  const opciones = cuenta ? metodos.filter((m) => m.id !== lote.metodo_pago_id) : lote.destinos || [];
  const destino = opciones.find((d) => String(d.id) === destinoId);
  const montoBs = vista?.monto_bs ?? registro.monto_bs;
  const etiquetaDestino = (opcion) => {
    if (cuenta) return opcion.nombre;
    const actual = opcion === destino ? vista : null;
    return [
      opcion.codigo, actual?.estado_destino ?? opcion.estado_label,
      formatFecha(actual?.fecha_destino ?? opcion.fecha_operacion),
      'Bs ' + formatMonto(actual?.saldos.destino.antes.bs ?? opcion.monto_bs),
    ].join(' · ');
  };
  const datos = useMemo(() => ({
    lote_id: lote.id, registro_id: registro.id, tipo: registro.tipo, destino_id: destinoId,
  }), [lote.id, registro.id, registro.tipo, destinoId]);

  useEffect(() => {
    if (cuenta || !datos.destino_id) return undefined;
    let cancelado = false;
    postLotePos({ action: 'previsualizar_traslado', ...datos })
      .then((json) => { if (!cancelado) setVista(json.vista); })
      .catch((e) => { if (!cancelado) setError(e.message); });
    return () => { cancelado = true; };
  }, [cuenta, datos, revision]);

  const elegir = (id) => {
    setVista(null);
    setError('');
    setDestinoId(id);
  };
  const habilitado = destino && (cuenta || vista) && motivo.trim() && !saving;
  const confirmar = async (event) => {
    event.preventDefault();
    if (!habilitado) return;
    setSaving(true);
    setError('');
    try {
      const json = await postLotePos(cuenta
        ? { action: 'mover_pago', lote_id: lote.id, pago_id: registro.id, metodo_pago_id: destinoId, motivo }
        : { action: 'trasladar_movimiento', ...datos, motivo, version: vista.version });
      onDone(json.message);
    } catch (e) {
      setVista(null);
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={backdropStyle} onClick={saving ? undefined : onCancel}>
      <form role="dialog" aria-modal="true" aria-label="Mover transacción" onSubmit={confirmar}
        style={{ ...modalCardStyle, color: 'var(--vg-text-strong)', overflowWrap: 'anywhere' }}
        onClick={(event) => event.stopPropagation()}>
        <div style={modalTitleStyle}>{cuenta ? 'Cambiar cuenta' : 'Mover a otro lote'}</div>
        <div style={{ display: 'grid', gap: 5, fontSize: 14 }}>
          <strong>
            {registro.tipo_label} #{registro.id} · {montoBs && <>Bs {formatMonto(montoBs)} · </>}
            ${formatMonto(vista?.monto_usd ?? registro.monto_usd)}
          </strong>
          <span>{[registro.origen, registro.nota_entrega_codigo, registro.referencia, registro.descripcion].filter(Boolean).join(' · ')}</span>
          <span style={mutedStyle}>{lote.codigo} · {lote.metodo_pago_nombre} · {formatFechaHora(registro.fecha_pago || registro.fecha_creacion)}</span>
        </div>
        {registro.tipo === 'pago' && lote.estado === 'cerrado' && (
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {['Mover a otro lote', 'Cambiar cuenta'].map((texto, i) => (
              <button key={texto} type="button" disabled={saving} aria-pressed={cuenta === Boolean(i)}
                style={cuenta === Boolean(i) ? miniPrimaryStyle : miniButtonStyle}
                onClick={() => { setCuenta(Boolean(i)); elegir(''); }}>{texto}</button>
            ))}
          </div>
        )}
        <label style={{ ...fieldStyle, minWidth: 0 }}>
          {cuenta ? 'Nueva cuenta' : 'Lote de destino'}
          <select required autoFocus disabled={saving} value={destinoId} onChange={(event) => elegir(event.target.value)}
            style={{ ...inputStyle, minWidth: 0 }} className="admin-dark-select">
            <option value="">Selecciona {cuenta ? 'una cuenta' : 'un lote'}…</option>
            {opciones.map((d) => (
              <option key={d.id} value={d.id}>{etiquetaDestino(d)}</option>
            ))}
          </select>
        </label>
        {cuenta ? (
          <div style={mutedStyle}>El cobro saldrá de este lote. Si la cuenta es otro punto, irá a su lote abierto. En otras cuentas aumentará el saldo disponible.</div>
        ) : (
          <div aria-live="polite" style={{ display: 'grid', gap: 10 }}>
            {!opciones.length && <div style={mutedStyle}>No hay otro lote abierto o cerrado compatible con este punto, cuenta y moneda.</div>}
            {destino && !vista && !error && <span style={mutedStyle}>Calculando los saldos…</span>}
            {destino && vista && (
              <>
                <SaldosTraslado saldos={vista.saldos} origen={lote.codigo} destino={destino.id === 'nuevo' ? 'Lote nuevo' : destino.codigo} />
                {vista.fecha_origen !== vista.fecha_destino && (
                  <div style={noticeStyle}>El lote de origen es del {formatFecha(vista.fecha_origen)} y el destino del {formatFecha(vista.fecha_destino)}. Cambiarán los saldos históricos por acreditar entre ambas fechas.</div>
                )}
                {vista.anula_origen && <div style={noticeStyle}>El lote de origen quedará vacío y se anulará automáticamente.</div>}
              </>
            )}
          </div>
        )}
        <label style={fieldStyle}>Motivo obligatorio
          <input required disabled={saving} value={motivo} onChange={(event) => setMotivo(event.target.value)}
            style={inputStyle} placeholder="Indica por qué se corrige el movimiento" />
        </label>
        {error && <div role="alert" style={noticeStyle}>
          {error}
          {!cuenta && <button type="button" style={moverButtonStyle} onClick={() => {
            setError('');
            setRevision((v) => v + 1);
          }}>Actualizar vista previa</button>}
        </div>}
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 8 }}>
          <button type="button" onClick={onCancel} disabled={saving} style={secondaryButtonStyle}>Cancelar</button>
          <button type="submit" disabled={!habilitado} style={{ ...primaryButtonStyle, opacity: habilitado ? 1 : 0.55 }}>
            {saving ? 'Guardando…' : cuenta ? 'Confirmar cambio de cuenta' : 'Confirmar traslado'}
          </button>
        </div>
      </form>
    </div>
  );
}

export default LotesPOSPage;
