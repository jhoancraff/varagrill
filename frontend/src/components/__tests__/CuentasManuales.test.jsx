import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import CuentasManuales from '../CuentasManuales';
import { hoyIso } from '../../utils/fechas';

afterEach(() => vi.unstubAllGlobals());

it.each([
  ['pagar', 'Nombre del acreedor', 'general'],
  ['cobrar', 'Nombre del empleado', 'prestamo_empleado'],
])('registra y lista una cuenta manual por %s', async (direccion, etiqueta, tipo) => {
  const cuentas = [];
  const fetch = vi.fn(async (url, opciones) => {
    if (url === '/api/metodos-pago/') {
      return { ok: true, json: async () => ({ ok: true, metodos_pago: [{ id: 3, nombre: 'Banco prueba', moneda: 'VES' }] }) };
    }
    if (opciones.method === 'POST') {
      const cuenta = { id: 1, ...JSON.parse(opciones.body) };
      cuentas.push(cuenta);
      return { ok: true, json: async () => ({ ok: true, cuenta }) };
    }
    return { ok: true, json: async () => ({ ok: true, cuentas, pagina: 1, paginas: 1, cantidad: cuentas.length }) };
  });
  vi.stubGlobal('fetch', fetch);

  const fecha = hoyIso();
  const moneda = direccion === 'cobrar' ? 'USD' : 'VES';
  render(<CuentasManuales direccion={direccion} isMobile inicialmenteAbierto />);
  if (direccion === 'cobrar') fireEvent.change(screen.getByLabelText('Tipo'), { target: { value: tipo } });
  for (const [campo, value] of [
    [etiqueta, 'Nombre de prueba'], ['Número de referencia', 'REF-314'],
    ['Fecha de la deuda', fecha], ['Moneda', moneda],
    ['Monto de la deuda', '1500.47'], ['Motivo', 'Prueba de registro'],
  ]) {
    fireEvent.change(screen.getByLabelText(campo), { target: { value } });
  }
  if (direccion === 'cobrar') {
    await screen.findByRole('option', { name: 'Banco prueba · VES' });
    fireEvent.change(screen.getByLabelText('Cuenta de donde sale el dinero'), { target: { value: '3' } });
    fireEvent.change(screen.getByLabelText('Monto desembolsado en Bs'), { target: { value: '14500.37' } });
  }
  const guardar = screen.getByRole('button', { name: 'Registrar cuenta' });
  await waitFor(() => expect(guardar).toBeEnabled());
  fireEvent.click(guardar);
  await screen.findByText('Nombre de prueba');
  expect(fetch).toHaveBeenCalledWith(`/api/cuentas-por-${direccion}/manuales/`, expect.objectContaining({
    method: 'POST',
    body: JSON.stringify({
      tipo, nombre: 'Nombre de prueba', motivo: 'Prueba de registro', referencia: 'REF-314',
      fecha, moneda, monto: '1500.47',
      ...(direccion === 'cobrar' && { metodo_pago_id: '3', tasa: '', desembolso_bs: '14500.37' }),
    }),
  }));
});

it.each([['cobrar', false], ['cobrar', true], ['pagar', false]])('registra abono por %s y refresca el estado (nómina: %s)', async (direccion, porNomina) => {
  let cuenta = {
    id: 12, nombre: 'Empleado de prueba', motivo: 'Préstamo', referencia: 'P-12',
    fecha: hoyIso(), moneda: 'USD', monto: '100.00', saldo_pendiente: '100.00', tipo: direccion === 'cobrar' ? 'prestamo_empleado' : 'general',
  };
  const fetch = vi.fn(async (url, opciones) => {
    if (url === '/api/metodos-pago/') {
      return { ok: true, json: async () => ({ ok: true, metodos_pago: [{ id: 1, nombre: 'Banco', moneda: 'VES' }] }) };
    }
    if (opciones.method === 'POST') {
      cuenta = { ...cuenta, saldo_pendiente: porNomina ? '0.00' : '75.00', estado: porNomina ? 'pagado' : 'pendiente' };
      return { ok: true, json: async () => ({ ok: true, cuenta }) };
    }
    return { ok: true, json: async () => ({ ok: true, cuentas: [cuenta], pagina: 1, paginas: 1, cantidad: 1 }) };
  });
  vi.stubGlobal('fetch', fetch);

  render(<CuentasManuales direccion={direccion} isMobile />);
  fireEvent.click(await screen.findByRole('button', { name: 'Registrar abono' }));
  if (porNomina) {
    fireEvent.change(screen.getByLabelText('Forma de abono'), { target: { value: 'descuento_nomina' } });
    fireEvent.change(screen.getByLabelText('Monto descontado en USD'), { target: { value: '100' } });
    fireEvent.change(screen.getByLabelText('Referencia del recibo de nómina'), { target: { value: 'NOM-10' } });
  } else {
    await screen.findByRole('option', { name: 'Banco · VES' });
    fireEvent.change(screen.getByLabelText(direccion === 'cobrar' ? 'Cuenta que recibe el abono' : 'Cuenta de donde sale el dinero'), { target: { value: '1' } });
    fireEvent.change(screen.getByLabelText(direccion === 'cobrar' ? /Monto recibido/ : /Monto pagado/), { target: { value: '25' } });
  }
  fireEvent.click(screen.getByRole('button', { name: 'Confirmar abono' }));

  if (porNomina) {
    await screen.findByText('Pagado');
    expect(screen.getByRole('button', { name: 'Saldados' })).toHaveAttribute('aria-pressed', 'true');
  } else {
    await screen.findByRole('cell', { name: /Saldo pendiente.*75,00/ });
  }
  const [urlAbono, opciones] = fetch.mock.calls.find(([url]) => url.endsWith('/12/abonos/'));
  expect(urlAbono).toBe(`/api/cuentas-por-${direccion}/manuales/12/abonos/`);
  expect(JSON.parse(opciones.body)).toMatchObject(porNomina
    ? { tipo: 'descuento_nomina', monto: '100', referencia: 'NOM-10' }
    : { tipo: 'abono', monto: '25', metodo_pago_id: '1', tasa: '' });
});
