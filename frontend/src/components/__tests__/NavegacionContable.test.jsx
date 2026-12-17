import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import WelcomeScreen from '../WelcomeScreen';

vi.mock('../../hooks/useKitchenSocket', () => ({ default: vi.fn() }));
vi.mock('../../hooks/useExchangeRate', () => ({ default: () => null }));
vi.mock('../useKitchenAlerts', () => ({ default: () => ({}) }));

const respuesta = (json) => ({ ok: true, json: async () => json });
const bancos = [{ clave: 'a', nombre: 'Banco A' }, { clave: 'b:2', nombre: 'Banco B' }];
const pendientes = [];
const boton = (name) => screen.getByRole('button', { name });
const pulsar = (name) => fireEvent.click(boton(name));

beforeEach(() => {
  sessionStorage.clear();
  pendientes.length = 0;
  vi.stubGlobal('scrollTo', vi.fn());
  vi.stubGlobal('fetch', vi.fn(async (url, options) => {
    if (url.includes('flujo-bancario/detalle/')) {
      return new Promise((resolve) => pendientes.push({ url, signal: options.signal, resolve }));
    }
    if (url.includes('flujo-bancario/')) {
      return respuesta({
        ok: true, bancos, banco: url.includes('banco=b%3A2') ? 'Banco B' : 'Banco A',
        dias: [{ fecha: '2026-01-02', entrada: 25, salida: 12 }],
      });
    }
    return respuesta({});
  }));
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

function montar(movil = false) {
  vi.stubGlobal('matchMedia', () => ({ matches: movil, addEventListener: vi.fn(), removeEventListener: vi.fn() }));
  return render(<WelcomeScreen name="Prueba" role="administrador" isAdmin />);
}

async function retroceder(botonApp) {
  await act(async () => {
    const evento = new Promise((resolve) => window.addEventListener('popstate', resolve, { once: true }));
    if (botonApp) pulsar(botonApp);
    else window.history.back();
    await evento;
  });
}

describe('Flujo bancario', () => {
  it('cancela la petición al salir por la barra lateral', async () => {
    montar();
    pulsar('Contabilidad');
    pulsar('Flujo bancario diario');
    fireEvent.click(await screen.findByRole('button', { name: /\$25/ }));
    pulsar('Panel de configuración');
    expect(pendientes[0].signal.aborted).toBe(true);
  });

  it.each([false, true])('sincroniza Atrás, filtros y cancelación (móvil: %s)', async (movil) => {
    montar(movil);
    if (movil) {
      pulsar('Abrir barra lateral');
      await retroceder();
      pulsar('Abrir barra lateral');
    }
    pulsar('Contabilidad');
    await waitFor(() => expect(window.history.state.__appView).toBe('contabilidad'));
    pulsar('Flujo bancario diario');
    await screen.findByText('Banco A — ' + screen.getByLabelText('Mes').value);
    fireEvent.change(screen.getByRole('combobox'), { target: { value: 'b:2' } });
    fireEvent.change(screen.getByLabelText('Mes'), { target: { value: '2026-01' } });
    await screen.findByText('Banco B — 2026-01');
    const push = vi.spyOn(window.history, 'pushState');
    pulsar(/\$25/);
    expect(pendientes[0].url).toContain('banco=b%3A2&tipo=entrada');
    expect(screen.getByRole('heading', { name: /Entradas del/ })).toBeInTheDocument();
    await retroceder(movil && /Volver al flujo/);
    expect(pendientes[0].signal.aborted).toBe(true);
    expect(screen.getByRole('combobox')).toHaveValue('b:2');
    expect(screen.getByLabelText('Mes')).toHaveValue('2026-01');
    expect(push).toHaveBeenCalledTimes(1);
    pulsar(/\$12/);
    expect(pendientes[1].url).toContain('tipo=salida');
    await act(async () => pendientes[0].resolve(respuesta({ ok: false, message: 'respuesta anterior' })));
    expect(screen.queryByText('respuesta anterior')).toBeNull();
    expect(screen.getByText('Cargando...')).toBeInTheDocument();
    await retroceder(!movil && /Volver al flujo/);
    expect(pendientes[1].signal.aborted).toBe(true);
    expect(screen.getByText('Banco B — 2026-01')).toBeInTheDocument();
    await retroceder(!movil && /Volver a Contabilidad/);
    expect(screen.getByText('Reportes contables')).toBeInTheDocument();
    expect(push).toHaveBeenCalledTimes(2);
  });
});

describe('Barra lateral', () => {
  it.each([
    'admin-ingredients', 'admin-ingredients-create', 'admin-ingredients-inventory',
    'admin-ingredients-categories', 'admin-ingredients-ajuste', 'admin-ingredients-ajuste:3',
    'admin-ingredients-movimientos', 'admin-ingredients-stock-minimo', 'admin-alertas-costos',
    'admin-ingredients-edit:5', 'admin-ingredients-new', 'admin-ingredients-bulk-create',
    'admin-ingredients-import', 'admin-ingredients-compras-borrador',
  ])('mantiene Contabilidad activa en %s', async (vista) => {
    sessionStorage.setItem('varagrill:viewStack', JSON.stringify(['home', 'contabilidad', vista]));
    montar();
    expect(boton('Contabilidad')).toHaveAttribute('aria-current', 'page');
    expect(boton('Panel de configuración')).not.toHaveAttribute('aria-current');
    await act(async () => {});
  });

  it('resalta configuración en su panel', async () => {
    montar();
    pulsar('Panel de configuración');
    expect(boton('Panel de configuración')).toHaveAttribute('aria-current', 'page');
    expect(boton('Contabilidad')).not.toHaveAttribute('aria-current');
    await act(async () => {});
  });
});
