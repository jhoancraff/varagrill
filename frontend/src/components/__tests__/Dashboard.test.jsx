import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import WelcomeScreen from '../WelcomeScreen';
import Dashboard, { porcentajes } from '../Dashboard';

const cifras = { ventas: '24', tickets: 2, pedidos: 3, promedio: 12, serie: [{ etiqueta: '08:00', ventas: 24, pedidos: 3, promedio: 12 }] };
const data = {
  ok: true, actualizado: '2026-12-10T08:00:00-04:00', desde: '2026-12-04', hasta: '2026-12-10',
  comparacion_desde: '2026-11-27', comparacion_hasta: '2026-12-03',
  actual: cifras, anterior: cifras, pagos: { recibidos: [], financiados: [] },
  alertas: [{ id: 44, estado: 'sin_stock', nombre: 'Harina', stock_actual: 0, stock_minimo: 1200, unidad: 'g' }],
  total_alertas: 1, mesas: { ocupadas: 2, total: 5 }, productos: [],
};
const response = (body = data) => ({ ok: true, json: async () => body });
const props = { name: 'Admin', periodo: '7d', onPeriod: vi.fn(), onNavigate: vi.fn(), onOrder: vi.fn() };
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.clearAllMocks(); vi.useRealTimers(); });

it('distribuye el redondeo y no inventa porcentajes sin base', () => {
  expect(porcentajes([1, 1, 1])).toEqual([33.34, 33.33, 33.33]);
  expect(porcentajes([0, 0])).toEqual([0, 0]);
});

it('transmite el período, abre alertas y ofrece los accesos operativos', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => response()));
  render(<Dashboard {...props}/>);
  await screen.findByText('Harina');
  expect(screen.getByText('Mín. 1,2 kg')).toBeInTheDocument();
  for (const [name, view] of [
    [/Ventas ↗/, 'contabilidad-ventas-dia'], [/Ver reporte/, 'movimiento-productos'],
    [/Mesas ocupadas/, 'mesas-atendidas'], [/Harina/, 'admin-ingredients-edit:44'],
    [/Ver todas/, 'admin-ingredients-stock-minimo'], [/Cargar compra/, 'admin-ingredients-compras-borrador'],
    [/Registrar gasto/, 'gastos-operativos'], ['Inventario', 'admin-ingredients'],
    [/Cuadre de caja/, 'contabilidad-cuadre-caja'], [/Flujo bancario/, 'flujo-bancario'],
  ]) {
    fireEvent.click(screen.getByRole('button', { name }));
    expect(props.onNavigate).toHaveBeenLastCalledWith(view, { desde: data.desde, hasta: data.hasta });
  }
  fireEvent.click(screen.getAllByText('Nuevo pedido')[0]);
  expect(props.onOrder).toHaveBeenCalledTimes(1);
});

it('cancela al cambiar de período, ignora respuestas tardías y retira datos al perder permiso', async () => {
  const requests = [];
  vi.stubGlobal('fetch', vi.fn((url, { signal }) => new Promise(resolve => requests.push({ signal, resolve }))));
  const { rerender, unmount } = render(<Dashboard {...props}/>);
  rerender(<Dashboard {...props} periodo="ayer"/>);
  expect(requests[0].signal.aborted).toBe(true);
  await act(async () => requests[1].resolve(response()));
  await act(async () => requests[0].resolve({ status: 403 }));
  expect(screen.getByText('Harina')).toBeInTheDocument();
  fireEvent(document, new Event('visibilitychange'));
  await act(async () => requests[2].resolve({ status: 403 }));
  expect(screen.queryByText('Harina')).toBeNull();
  fireEvent.click(screen.getByText('Reintentar'));
  unmount();
  expect(requests[3].signal.aborted).toBe(true);
});

it('refresca cada minuto y detiene el reloj al salir', async () => {
  vi.useFakeTimers();
  vi.stubGlobal('fetch', vi.fn(async () => response()));
  const { unmount } = render(<Dashboard {...props}/>);
  await act(async () => vi.advanceTimersByTimeAsync(60000));
  expect(fetch).toHaveBeenCalledTimes(2);
  unmount();
  await vi.advanceTimersByTimeAsync(60000);
  expect(fetch).toHaveBeenCalledTimes(2);
});

vi.mock('../../hooks/useKitchenSocket', () => ({ default: vi.fn() }));
vi.mock('../../hooks/useExchangeRate', () => ({ default: () => null }));
vi.mock('../useKitchenAlerts', () => ({ default: () => ({}) }));

it('vuelve con el período activo y no sustituye las fechas de otros reportes', async () => {
  sessionStorage.clear();
  const previo = JSON.stringify({ desde: '2025-01-01', hasta: '2025-01-10' });
  sessionStorage.setItem('contabilidad_rango_seleccionado', previo);
  vi.stubGlobal('scrollTo', vi.fn());
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  vi.stubGlobal('fetch', vi.fn(async url => url.includes('dashboard/') ? response() : response({ ok: true, notas: [] })));
  render(<WelcomeScreen name="Admin" role="administrador" isAdmin />);
  fireEvent.change(screen.getByLabelText('Período'), { target: { value: '7d' } });
  fireEvent.click(await screen.findByText('Ventas ↗'));
  expect(fetch).toHaveBeenCalledWith('/api/admin/reportes/ventas-dia/?desde=2026-12-04&hasta=2026-12-10', expect.anything());
  await act(async () => {
    const pop = new Promise(resolve => window.addEventListener('popstate', resolve, { once: true }));
    fireEvent.click(screen.getByText(/Volver a Inicio/));
    await pop;
  });
  expect(screen.getByLabelText('Período')).toHaveValue('7d');
  fireEvent.click(await screen.findByText(/Ver reporte/));
  expect(fetch).toHaveBeenCalledWith('/api/admin/reportes/movimiento-productos/?desde=2026-12-04&hasta=2026-12-10', expect.anything());
  await act(async () => {
    const pop = new Promise(resolve => window.addEventListener('popstate', resolve, { once: true }));
    window.history.back();
    await pop;
  });
  expect(screen.getByLabelText('Período')).toHaveValue('7d');
  expect(sessionStorage.getItem('contabilidad_rango_seleccionado')).toBe(previo);
  sessionStorage.clear();
});
