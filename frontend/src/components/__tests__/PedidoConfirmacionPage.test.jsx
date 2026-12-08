import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { afterEach, expect, it, vi } from 'vitest';
import PedidoConfirmacionPage from '../PedidoConfirmacionPage';

vi.mock('../../hooks/useExchangeRate', () => ({ default: () => 0 }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('permite quitar un plato y cancelar el pedido sin enviar la comanda', async () => {
  const plato = { id: 7, producto_nombre: 'Solomo', cantidad: 1, subtotal: '12', adicionales: [], opciones: [] };
  let pedido = {
    id: 20, estado: 'pendiente', tipo_pedido: 'delivery', total: '17', subtotal: '17',
    items: [plato, { ...plato, id: 8, producto_nombre: 'Yuca', subtotal: '5' }],
  };
  const post = vi.fn();
  vi.stubGlobal('fetch', vi.fn(async (url, opts) => {
    if (opts.method === 'POST') {
      post(url, JSON.parse(opts.body));
      if (url.endsWith('/items/8/eliminar/')) {
        pedido = { ...pedido, total: '12', subtotal: '12', items: [plato] };
      } else if (url.endsWith('/estado/') && JSON.parse(opts.body).estado === 'cancelado') {
        pedido = { ...pedido, estado: 'cancelado' };
      } else {
        throw new Error(`Solicitud inesperada: ${url}`);
      }
    }
    return { ok: true, json: async () => ({ ok: true, pedido }) };
  }));

  render(<PedidoConfirmacionPage pedidoId={20} isMobile />);
  fireEvent.click((await screen.findAllByRole('button', { name: 'Quitar ítem' }))[1]);
  fireEvent.change(screen.getByLabelText(/Motivo/), { target: { value: 'Cliente cambió el pedido' } });
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar' }));
  await waitFor(() => expect(screen.queryByText('1x Yuca')).not.toBeInTheDocument());
  expect(screen.queryByText('1x Yuca')).not.toBeInTheDocument();
  expect(post).toHaveBeenCalledWith('/api/pedidos/20/items/8/eliminar/',
    { motivo: 'Cliente cambió el pedido', cantidad: 1, solo_pendiente: true });

  fireEvent.click(screen.getByRole('button', { name: 'Cancelar pedido' }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar', exact: true }));
  expect(post).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByRole('button', { name: 'Cancelar pedido' }));
  fireEvent.click(screen.getByRole('button', { name: 'Sí, cancelar pedido' }));
  expect(await screen.findByText('Pedido cancelado')).toBeVisible();
  expect(screen.queryByRole('button', { name: /imprimir/i })).not.toBeInTheDocument();
  expect(post).toHaveBeenLastCalledWith('/api/pedidos/20/estado/', { estado: 'cancelado', solo_pendiente: true });
  expect(post).toHaveBeenCalledTimes(2);
});
