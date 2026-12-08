import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { afterEach, expect, it, vi } from 'vitest';
import NotasEntregaHistorialPage from '../NotasEntregaHistorialPage';

vi.mock('../../hooks/useExchangeRate', () => ({ default: () => 250 }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('cancelar deja intactos los pagos y confirmar sigue el ID del cobro elegido', async () => {
  const fecha = new Date().toISOString();
  const primero = { id: 10, metodo_pago: 'Pago móvil', moneda: 'VES', monto_bs: '1000.00', referencia: 'REF-1', fecha_pago: fecha };
  const segundo = { ...primero, id: 12, monto_bs: '2000.01', referencia: 'REF-2' };
  let nota = {
    id: 1, codigo: '00000001', estado: 'pagada', es_de_hoy: true, fecha_emision: fecha,
    total: '25', moneda: 'USD', saldo_pendiente: '0', pedidos: [20], items: [],
    pagos: [primero, segundo],
  };
  const fetchMock = vi.fn(async (url, opciones) => {
    const responder = (datos) => ({ ok: true, json: async () => ({ ok: true, ...datos }) });
    if (url.startsWith('/api/notas-entrega/?')) return responder({ notas_entrega: [nota] });
    if (url === '/api/notas-entrega/1/') return responder({ nota_entrega: nota });
    if (url === '/api/metodos-pago/') return responder({ metodos_pago: [] });
    if (url === '/api/notas-entrega/1/abonos/12/anular/' && opciones.method === 'POST') {
      nota = { ...nota, estado: 'abonada_parcial', saldo_pendiente: '5', pagos: [primero] };
      return responder({ message: 'Cobro anulado correctamente.' });
    }
    throw new Error(`URL inesperada: ${url}`);
  });
  vi.stubGlobal('fetch', fetchMock);

  render(<NotasEntregaHistorialPage embedded isMobile />);
  fireEvent.click(await screen.findByRole('button', { name: 'Ver / Abonar' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Anular nota de entrega / devolución' }));
  const modalNota = screen.getByRole('dialog', { name: 'Anular nota de entrega completa' });
  expect(within(modalNota).getByText(/emite una nota de crédito/)).toBeVisible();
  fireEvent.click(within(modalNota).getByRole('button', { name: 'Cancelar' }));

  fireEvent.click(screen.getAllByRole('button', { name: 'Anular cobro' })[0]);
  const modalCobro = screen.getByRole('dialog', { name: 'Anular cobro' });
  expect(within(modalCobro).getByText(/Pago móvil.*REF-1/)).toBeVisible();
  fireEvent.click(within(modalCobro).getByRole('button', { name: 'Cancelar' }));
  expect(fetchMock.mock.calls.some(([, opciones]) => opciones?.method === 'POST')).toBe(false);
  expect(screen.getAllByRole('button', { name: 'Anular cobro' })).toHaveLength(2);

  fireEvent.click(screen.getAllByRole('button', { name: 'Anular cobro' })[1]);
  const confirmacion = screen.getByRole('dialog', { name: 'Anular cobro' });
  expect(within(confirmacion).getByText(/Pago móvil.*2\.000,01.*REF-2/)).toBeVisible();
  const confirmar = within(confirmacion).getByRole('button', { name: 'Sí, anular cobro' });
  expect(confirmar).toBeDisabled();
  fireEvent.change(within(confirmacion).getByLabelText('Usuario del Gerente/Supervisor'), { target: { value: 'gerente' } });
  fireEvent.change(within(confirmacion).getByLabelText('Contraseña del Gerente/Supervisor'), { target: { value: 'clave' } });
  fireEvent.click(confirmar);
  expect(await screen.findByText('Cobro anulado correctamente.')).toBeVisible();
  expect(fetchMock.mock.calls.filter(([, opts]) => opts?.method === 'POST')).toEqual([
    ['/api/notas-entrega/1/abonos/12/anular/', expect.objectContaining({
      body: JSON.stringify({ autorizador_username: 'gerente', autorizador_password: 'clave' }),
    })],
  ]);
  expect(await screen.findAllByRole('button', { name: 'Anular cobro' })).toHaveLength(1);
});
