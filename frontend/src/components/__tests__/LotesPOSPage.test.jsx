import { afterEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import LotesPOSPage from '../LotesPOSPage';
import { imprimirLoteEnNavegador } from '../../utils/lotesPos';

const ingreso = {
  tipo: 'propina', tipo_label: 'Propina', id: 33, monto_bs: '250', monto_usd: '2.50',
  fecha_creacion: '2026-12-13T12:00:00Z',
};
const saldos = {
  origen: { antes: { bs: '250', usd: '2.5' }, despues: { bs: '0', usd: '0' } },
  destino: { antes: { bs: '100', usd: '1' }, despues: { bs: '350', usd: '3.5' } },
};
const lote = {
  id: 5, codigo: 'LOTE-000005', metodo_pago_nombre: 'Banesco', metodo_pago_id: 10,
  estado: 'cerrado', estado_label: 'Cerrado', fecha_operacion: '2026-12-13', fecha_cierre: '2026-12-13T13:00:00Z',
  monto_bs: '250', monto_usd: '2.50', num_pagos: 0, num_movimientos: 1,
  pagos: [], ingresos_extra: [ingreso],
  destinos: [{ id: 6, codigo: 'LOTE-000006', estado_label: 'Abierto', fecha_operacion: '2026-12-14', monto_bs: '100' }],
};

function simular(detalle = lote, esAdmin = true) {
  const solicitudes = [];
  vi.stubGlobal('fetch', vi.fn(async (url, init) => {
    const responder = (data) => ({ ok: true, json: async () => ({ ok: true, ...data }) });
    if (init?.body) {
      const body = JSON.parse(init.body);
      solicitudes.push(body);
      if (body.action === 'previsualizar_traslado') {
        return responder({ vista: { saldos, fecha_origen: '2026-12-13', fecha_destino: '2026-12-14',
          anula_origen: true, version: 'version-1' } });
      }
      return responder({ message: 'Traslado guardado' });
    }
    if (url.includes('lote_id=')) return responder({ lote: detalle });
    if (url.includes('metodos-pago')) return responder({ metodos_pago: [{ id: 11, nombre: 'Otra cuenta' }] });
    return responder({ lotes: [detalle], es_admin: esAdmin, metodos_pos: [] });
  }));
  render(<LotesPOSPage isMobile={false} onBack={() => {}} />);
  return solicitudes;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it('previsualiza una propina entre días y exige el motivo y la versión antes de confirmar', async () => {
  const solicitudes = simular();
  fireEvent.click(await screen.findByText('Ver'));
  fireEvent.click(await screen.findByText('Mover'));
  const confirmar = screen.getByText('Confirmar traslado');
  expect(confirmar).toBeDisabled();
  fireEvent.change(screen.getByLabelText(/Lote de destino/), { target: { value: '6' } });
  expect(await screen.findByText(/saldos históricos/)).toBeInTheDocument();
  expect(screen.getByText(/se anulará automáticamente/)).toBeInTheDocument();
  expect(screen.getByText(/Bs 350/)).toBeInTheDocument();
  expect(confirmar).toBeDisabled();
  fireEvent.change(screen.getByLabelText(/Motivo obligatorio/), { target: { value: 'Cierre físico' } });
  fireEvent.click(confirmar);
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(solicitudes[1]).toEqual({ action: 'trasladar_movimiento', lote_id: 5,
    tipo: 'propina', registro_id: 33, destino_id: '6', motivo: 'Cierre físico', version: 'version-1' });
});

it('separa el cambio de cuenta de un cobro de la selección de lote', async () => {
  const solicitudes = simular({
    ...lote, ingresos_extra: [], num_pagos: 1,
    pagos: [{ id: 99, estado: 'completado', monto_bs: '250', monto_usd: '2.50', fecha_pago: ingreso.fecha_creacion }],
  });
  fireEvent.click(await screen.findByText('Ver'));
  fireEvent.click(await screen.findByText('Mover'));
  fireEvent.click(screen.getByRole('button', { name: 'Cambiar cuenta' }));
  expect(await screen.findByText('Otra cuenta')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText(/Nueva cuenta/), { target: { value: '11' } });
  fireEvent.change(screen.getByLabelText(/Motivo obligatorio/), { target: { value: 'Otro punto' } });
  fireEvent.click(screen.getByText('Confirmar cambio de cuenta'));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(solicitudes).toEqual([{ action: 'mover_pago', lote_id: 5, pago_id: 99, metodo_pago_id: '11', motivo: 'Otro punto' }]);
});

it('conserva el historial y bloquea traslados en un lote anulado', async () => {
  simular({ ...lote, estado: 'anulado', traslados: [{
    id: 1, tipo_label: 'Propina', registro_id: 33, usuario: 'Ana', motivo: 'Cambio de turno',
    fecha: ingreso.fecha_creacion, origen: lote.codigo, destino: 'LOTE-000006', saldos,
  }] });
  fireEvent.click(await screen.findByText('Ver'));
  fireEvent.click(await screen.findByText(/Historial de traslados/));
  fireEvent.click(screen.getByText(/LOTE-000005 → LOTE-000006/));
  expect(screen.getByText('Cambio de turno')).toBeVisible();
  expect(screen.queryByText('Mover')).toBeNull();
});

it('permite cerrar e imprimir un lote con solo propinas sin ofrecer traslado a la cajera', async () => {
  simular({ ...lote, estado: 'abierto' }, false);
  expect(await screen.findByText('Cerrar lote')).toBeInTheDocument();
  fireEvent.click(screen.getByText('Ver'));
  expect(await screen.findByText(/Propinas y pagos extra/)).toBeVisible();
  expect(screen.queryByText('Mover')).toBeNull();
  const write = vi.fn();
  vi.spyOn(window, 'open').mockReturnValue({ document: { write, open: vi.fn(), close: vi.fn() } });
  imprimirLoteEnNavegador(lote);
  expect(write.mock.calls[0][0]).toContain('Propina');
  expect(write.mock.calls[0][0]).toContain('Bs 250');
});
