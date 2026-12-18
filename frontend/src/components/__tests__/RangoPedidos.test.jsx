import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import MesasAtendidasPage from '../MesasAtendidasPage';
import DeliveryPage from '../DeliveryPage';

vi.mock('../../hooks/useExchangeRate', () => ({ default: () => null }));

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async (url) => ({
    ok: true,
    json: async () => ({
      ok: true, server_time: '2026-12-19T02:00:00Z', todas_las_mesas: true, meseros: [],
      mesas: url.includes('desde=') ? ['2026-12-17', '2026-12-18'].map((fecha, i) => ({
        fecha, mesa_id: 1, mesa_numero: 14, estado: 'abierta',
        pedidos: [{ id: i + 1, estado: 'entregado' }],
      })) : [],
      pedidos_delivery: [],
    }),
  })));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it.each([[MesasAtendidasPage, 'mesas-atendidas'], [DeliveryPage, 'delivery']])(
  'consulta hoy por defecto y permite cambiar de fecha en %s',
  async (Pagina, ruta) => {
    render(<Pagina canGestionarItems isMobile />);
    const url = '/api/pedidos/' + ruta + '/';
    await screen.findByText(/Última actualización/);
    expect(fetch).toHaveBeenCalledWith(url, expect.anything());
    expect(screen.getByLabelText(/^Desde:/).value).toBe('2026-12-18');
    fireEvent.click(screen.getByRole('button', { name: 'Ayer' }));
    expect(fetch).toHaveBeenCalledWith(url + '?desde=2026-12-17&hasta=2026-12-17', expect.anything());
    const { signal } = fetch.mock.calls.at(-1)[1];
    fireEvent.click(screen.getByRole('button', { name: 'Hoy' }));
    expect(signal.aborted).toBe(true);
    await waitFor(() => expect(fetch.mock.calls.at(-1)[0]).toBe(url));
  },
);

it('abre solo los pedidos de la fecha elegida y conserva el rango al volver', async () => {
  render(<MesasAtendidasPage canGestionarItems />);
  await screen.findByText(/Última actualización/);
  fireEvent.change(screen.getByLabelText(/^Desde:/), { target: { value: '2026-12-17' } });
  fireEvent.click(await screen.findByText('17/12/2026'));
  expect(screen.getByText('Pedido #1')).toBeTruthy();
  expect(screen.queryByText('Pedido #2')).toBeNull();
  fireEvent.click(screen.getByText('Volver a mesas'));
  expect(screen.getByLabelText(/^Desde:/).value).toBe('2026-12-17');
});

it('oculta el selector al mesero', async () => {
  render(<MesasAtendidasPage />);
  await screen.findByText(/Última actualización/);
  expect(screen.queryByLabelText(/^Desde:/)).toBeNull();
});
