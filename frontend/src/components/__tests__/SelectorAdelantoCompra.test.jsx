import { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import SelectorAdelantoCompra, { evaluarAdelanto, nuevaSeleccionAdelanto } from '../SelectorAdelantoCompra';

afterEach(() => vi.unstubAllGlobals());

it('agrupa los adelantos por proveedor y aplica automáticamente el único disponible', async () => {
  const registro = { moneda: 'USD', importe: '10.00', fecha_pago: '2026-12-20' };
  vi.stubGlobal('fetch', vi.fn(async () => ({
    ok: true,
    json: async () => ({
      ok: true,
      adelantos: [
        { ...registro, id: 1, proveedor_nombre: 'La Vega', proveedor_clave: 'la vega' },
        { ...registro, id: 2, proveedor_nombre: 'LA VEGA', proveedor_clave: 'la vega' },
        { ...registro, id: 3, proveedor_nombre: 'Centro', proveedor_clave: 'centro' },
      ],
    }),
  })));

  function Compra() {
    const [seleccion, setSeleccion] = useState(nuevaSeleccionAdelanto);
    const resultado = evaluarAdelanto(seleccion, 'USD', '25');
    return (
      <>
        <SelectorAdelantoCompra seleccion={seleccion} onChange={setSeleccion} moneda="USD" total="25" />
        <output>{resultado.payload?.adelanto_id}</output>
      </>
    );
  }

  render(<Compra />);
  fireEvent.change(screen.getByLabelText('¿Hay un adelanto para esta compra?'), { target: { value: 'si' } });
  await screen.findByRole('option', { name: 'La Vega (2)' });
  const proveedor = screen.getByLabelText('Proveedor con adelantos pendientes');
  fireEvent.change(proveedor, { target: { value: 'la vega' } });
  const adelanto = screen.getByLabelText('Adelanto pendiente');
  expect(adelanto).toHaveValue('');
  fireEvent.change(adelanto, { target: { value: '2' } });
  expect(screen.getByRole('status')).toHaveTextContent('2');

  fireEvent.change(proveedor, { target: { value: 'centro' } });
  expect(adelanto).toHaveValue('3');
  expect(screen.getByRole('status')).toHaveTextContent('3');
  fireEvent.change(screen.getByLabelText('¿Hay un adelanto para esta compra?'), { target: { value: 'no' } });
  expect(screen.queryByLabelText('Proveedor con adelantos pendientes')).toBeNull();
});
