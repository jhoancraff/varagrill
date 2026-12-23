from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    VGAbonoCompra, VGAbonoGasto, VGCuentaManual, VGIngresoExtra, VGMetodoPago, VGMovimientoCuentaManual,
    VGPago, VGRol, VGTasaCambio, VGUsuario,
)
from .reportes import disponibilidad_por_cuenta, efectivo_esperado_dia, flujo_bancario_rango
from .conciliacion_bancaria import _cargar_pool


class CuentasManualesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = VGUsuario.objects.create_superuser(username='cuentas_admin', cedula='cuentas-admin')
        rol, _ = VGRol.objects.get_or_create(nombre_role='Cajera')
        cls.cajera = VGUsuario.objects.create_user(username='cuentas_caja', cedula='cuentas-caja', id_role=rol)
        cls.banco = VGMetodoPago.objects.create(nombre='Banco prueba cuentas', moneda='VES', cuenta_bancaria='Banco prueba')
        cls.caja = VGMetodoPago.objects.create(nombre='Caja prueba cuentas', moneda='USD', es_efectivo=True)

    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.admin)
        self.pagar = reverse('cuentas-manuales-por-pagar')
        self.cobrar = reverse('cuentas-manuales-por-cobrar')
        self.datos = {
            'nombre': 'Banco de prueba', 'motivo': 'Préstamo recibido', 'referencia': 'OB-321',
            'fecha': timezone.localdate().isoformat(), 'moneda': 'VES', 'monto': '12000.57',
        }
        self.client.get(self.pagar)
        self.csrf = self.client.cookies['csrftoken'].value

    def _post(self, url, **datos):
        return self.client.post(
            url, {**self.datos, **datos}, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf,
        )

    def test_crea_obligacion_y_prestamo_con_un_solo_desembolso(self):
        pagar = self._post(self.pagar)
        self.assertEqual(pagar.status_code, 201, pagar.content)
        self.assertEqual(pagar.json()['cuenta']['monto'], '12000.57')
        prestamo = {
            'tipo': 'prestamo_empleado', 'nombre': 'Empleado de prueba',
            'motivo': 'Préstamo al personal', 'moneda': 'USD', 'monto': '100.50', 'metodo_pago_id': self.caja.pk,
        }
        cobrar = self._post(self.cobrar, **prestamo)
        self.assertEqual(cobrar.status_code, 201, cobrar.content)
        self.assertEqual(self._post(self.cobrar, **prestamo).status_code, 200)
        self.assertEqual(VGMovimientoCuentaManual.objects.count(), 1)
        movimiento = VGMovimientoCuentaManual.objects.get()
        self.assertEqual((movimiento.tipo, movimiento.importe), ('desembolso', Decimal('100.50')))
        filtrado = self.client.get(self.cobrar, {'q': 'personal'}).json()['cuentas']
        self.assertEqual(filtrado, [cobrar.json()['cuenta']])
        self.assertEqual(self.client.get(self.pagar).json()['cuentas'], [pagar.json()['cuenta']])
        for modelo in (VGAbonoCompra, VGAbonoGasto, VGIngresoExtra, VGPago):
            self.assertFalse(modelo.objects.exists())

    def test_prestamo_recibe_abonos_parciales_y_refleja_los_movimientos(self):
        prestamo = {
            'tipo': 'prestamo_empleado', 'nombre': 'Empleado de prueba', 'motivo': 'Préstamo al personal',
            'monto': '1000', 'metodo_pago_id': self.banco.pk, 'tasa': '100',
        }
        sin_cuenta = self._post(self.cobrar, **{**prestamo, 'metodo_pago_id': None})
        self.assertEqual(sin_cuenta.status_code, 400)
        self.assertFalse(VGCuentaManual.objects.exists())
        creada = self._post(self.cobrar, **prestamo)
        self.assertEqual(creada.status_code, 201, creada.content)
        cuenta = creada.json()['cuenta']
        url = reverse('cuenta-manual-abono', args=[cuenta['id']])
        datos = {
            'metodo_pago_id': self.banco.pk, 'monto': '400', 'fecha': self.datos['fecha'],
            'referencia': 'PAGO-001', 'tasa': '100', 'operacion_id': str(uuid4()),
        }

        def abonar(**cambios):
            return self.client.post(
                url, {**datos, **cambios}, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf,
            )

        primero = abonar()
        self.assertEqual(primero.status_code, 201, primero.content)
        self.assertEqual(primero.json()['cuenta']['saldo_pendiente'], '600.00')
        self.assertEqual(primero.json()['cuenta']['estado'], 'pendiente')
        self.assertEqual(abonar().status_code, 200)
        self.assertEqual(abonar(monto='600.01', operacion_id=str(uuid4())).status_code, 400)
        segundo = abonar(monto='6', metodo_pago_id=self.caja.pk, referencia='CAJA-002', operacion_id=str(uuid4()))
        self.assertEqual(segundo.status_code, 201, segundo.content)
        self.assertEqual(segundo.json()['cuenta']['saldo_pendiente'], '0.00')
        self.assertEqual(segundo.json()['cuenta']['estado'], 'pagado')
        self.assertEqual(VGMovimientoCuentaManual.objects.count(), 3)
        fecha = timezone.localdate()
        flujo = flujo_bancario_rango(fecha, fecha, [self.banco.pk])
        self.assertEqual((flujo['entrada'], flujo['salida']), (Decimal('400'), Decimal('1000')))
        saldos, _ = disponibilidad_por_cuenta(fecha)
        caja = next(fila for fila in saldos if fila['id'] == self.caja.pk)
        self.assertEqual(caja['saldo_disponible'], Decimal('6'))

    def test_prestamo_en_dolares_desembolsa_el_importe_exacto_en_bolivares(self):
        datos = {
            'tipo': 'prestamo_empleado', 'nombre': 'Empleado de prueba', 'motivo': 'Préstamo al personal',
            'moneda': 'USD', 'monto': '100.01', 'metodo_pago_id': self.banco.pk,
        }
        self.assertEqual(self._post(self.cobrar, **datos).status_code, 400)
        self.assertFalse(VGCuentaManual.objects.exists())
        creada = self._post(self.cobrar, **datos, desembolso_bs='12345.67')
        self.assertEqual(creada.status_code, 201, creada.content)
        self.assertEqual(creada.json()['cuenta']['saldo_pendiente'], '100.01')
        self.assertEqual(self._post(self.cobrar, **datos, desembolso_bs='12345.67').status_code, 200)
        self.assertEqual(self._post(self.cobrar, **datos, desembolso_bs='12345.68').status_code, 409)
        movimiento = VGMovimientoCuentaManual.objects.get()
        self.assertEqual(movimiento.moneda, 'VES')
        self.assertEqual(movimiento.importe, Decimal('12345.67'))
        self.assertEqual(movimiento.monto, Decimal('100.01'))
        fecha = timezone.localdate()
        flujo = flujo_bancario_rango(fecha, fecha, [self.banco.pk])
        self.assertEqual(flujo['salida'], Decimal('12345.67'))
        self.assertEqual(flujo['saldo_final'], Decimal('-12345.67'))

    def test_descuentos_de_nomina_saldan_el_prestamo_sin_entrada_de_caja(self):
        creada = self._post(
            self.cobrar, tipo='prestamo_empleado', nombre='Empleado prueba nómina',
            moneda='USD', monto='200', metodo_pago_id=self.caja.pk,
        )
        self.assertEqual(creada.status_code, 201, creada.content)
        cuenta = creada.json()['cuenta']
        self.assertEqual(cuenta['estado'], 'pendiente')
        url = reverse('cuenta-manual-abono', args=[cuenta['id']])

        def descuento(monto, referencia):
            return self.client.post(url, {
                'tipo': 'descuento_nomina', 'fecha': self.datos['fecha'], 'monto': monto,
                'referencia': referencia, 'operacion_id': str(uuid4()),
            }, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)

        self.assertEqual(descuento('50', '').status_code, 400)
        self.assertEqual(descuento('50', 'REC-01').json()['cuenta']['saldo_pendiente'], '150.00')
        self.assertEqual(descuento('50', 'REC-01').status_code, 409)
        pendientes = self.client.get(self.cobrar, {'estado': 'pendiente'}).json()
        self.assertEqual(len(pendientes['cuentas']), 1)
        self.assertEqual(pendientes['resumen']['activas'], 1)
        importes = pendientes['resumen']['monedas']['USD']
        self.assertEqual((Decimal(importes['total']), Decimal(importes['pendiente'])), (Decimal('200'), Decimal('150')))
        self.assertEqual(descuento('150.01', 'REC-02').status_code, 400)
        pagada = descuento('150', 'REC-02').json()['cuenta']
        self.assertEqual((pagada['saldo_pendiente'], pagada['estado']), ('0.00', 'pagado'))
        self.assertEqual(self.client.get(self.cobrar, {'estado': 'pendiente'}).json()['cuentas'], [])
        pagadas = self.client.get(self.cobrar, {'estado': 'pagado'}).json()
        self.assertEqual(pagadas['cuentas'], [pagada])
        self.assertEqual(pagadas['resumen'], {'activas': 0, 'monedas': {}})
        saldos, _ = disponibilidad_por_cuenta(timezone.localdate())
        caja = next(fila for fila in saldos if fila['id'] == self.caja.pk)
        self.assertEqual(caja['saldo_disponible'], Decimal('-200'))

    def test_reintento_devuelve_la_misma_cuenta_y_conflicto_protege_la_referencia(self):
        cuenta = self._post(self.pagar).json()['cuenta']
        repetida = self._post(self.pagar, nombre=' BANCO de prueba ', referencia='ob-321')
        self.assertEqual(repetida.status_code, 200, repetida.content)
        self.assertEqual(repetida.json()['cuenta']['id'], cuenta['id'])
        self.assertEqual(self._post(self.pagar, monto='80').status_code, 409)
        self.assertEqual(VGCuentaManual.objects.count(), 1)

    def test_valida_campos_y_permisos(self):
        for datos in ({'tipo': 'prestamo_empleado'}, {'monto': 'NaN'}, {'monto': '1.001'},
                      {'moneda': 'EUR'}, {'referencia': ' '}, {'fecha': '9999-01-01'}):
            with self.subTest(datos=datos):
                self.assertEqual(self._post(self.pagar, **datos).status_code, 400)
        sin_token = self.client.post(self.pagar, self.datos, content_type='application/json')
        self.assertEqual(sin_token.status_code, 403)
        self.client.force_login(self.cajera)
        self.assertEqual(self.client.get(self.cobrar).status_code, 401)
        self.assertEqual(self._post(self.cobrar).status_code, 401)
        self.assertFalse(VGCuentaManual.objects.exists())

    def test_cuenta_por_pagar_abonos_en_bs_con_tasa_explicita_y_bcv(self):
        fecha = timezone.localdate()
        VGTasaCambio.objects.update_or_create(fecha=fecha, defaults={'tasa': Decimal('100'), 'fuente': 'BCV'})
        cuenta = self._post(self.pagar, moneda='USD', monto='100').json()['cuenta']
        url = reverse('cuenta-manual-pagar-abono', args=[cuenta['id']])
        datos = {
            'metodo_pago_id': self.banco.pk, 'monto': '4000', 'fecha': fecha.isoformat(),
            'referencia': 'AB-01', 'tasa': '200', 'operacion_id': str(uuid4()),
        }

        def abonar(**cambios):
            return self.client.post(url, {**datos, **cambios}, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)

        primero = abonar()
        self.assertEqual(primero.status_code, 201, primero.content)
        self.assertEqual(primero.json()['cuenta']['saldo_pendiente'], '80.00')
        self.assertEqual(primero.json()['cuenta']['movimientos'][0]['tasa'], '200.0000')
        self.assertEqual(abonar().status_code, 200)
        self.assertEqual(abonar(tasa='100').status_code, 409)
        for cambios in (
            {'monto': '8001', 'tasa': ''}, {'tasa': '0'}, {'tasa': 'NaN'},
            {'tipo': 'descuento_nomina', 'referencia': 'NOM-01'},
        ):
            self.assertEqual(abonar(**{**cambios, 'operacion_id': str(uuid4())}).status_code, 400)
        with patch('varagrill.cuentas_manuales_views.tasa_cambio_para_registro') as fallback:
            segundo = abonar(monto='8000', tasa='', referencia='AB-02', operacion_id=str(uuid4()))
        fallback.assert_not_called()
        self.assertEqual(segundo.status_code, 201, segundo.content)
        pagada = segundo.json()['cuenta']
        self.assertEqual((pagada['saldo_pendiente'], pagada['estado']), ('0.00', 'pagado'))
        self.assertEqual(pagada['movimientos'][1]['tasa'], '100.0000')
        self.assertEqual(self.client.get(self.pagar, {'estado': 'pendiente'}).json()['cuentas'], [])
        self.assertEqual(self.client.get(self.pagar, {'estado': 'pagado'}).json()['cuentas'], [pagada])
        self.assertEqual(VGMovimientoCuentaManual.objects.count(), 2)
        flujo = flujo_bancario_rango(fecha, fecha, [self.banco.pk])
        self.assertEqual((flujo['entrada'], flujo['salida'], flujo['saldo_final']), (Decimal('0'), Decimal('12000'), Decimal('-12000')))
        saldos, _ = disponibilidad_por_cuenta(fecha)
        banco = next(fila for fila in saldos if fila['id'] == self.banco.pk)
        self.assertEqual(banco['saldo_disponible'], Decimal('-100'))
        self.assertEqual(len([c for c in _cargar_pool('Banco prueba', fecha, fecha, False) if c.tipo == 'cuenta_manual']), 2)
        self.assertFalse([c for c in _cargar_pool('Banco prueba', fecha, fecha, True) if c.tipo == 'cuenta_manual'])
        self.assertEqual(abonar(operacion_id=str(uuid4())).status_code, 400)
        cobrar_url = reverse('cuenta-manual-abono', args=[cuenta['id']])
        self.assertEqual(self.client.post(cobrar_url, datos, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf).status_code, 404)
        self.client.force_login(self.cajera)
        self.assertEqual(abonar().status_code, 401)

    def test_abono_por_pagar_en_efectivo_disminuye_caja(self):
        cuenta = self._post(self.pagar, moneda='USD', monto='50').json()['cuenta']
        url = reverse('cuenta-manual-pagar-abono', args=[cuenta['id']])
        respuesta = self.client.post(url, {
            'metodo_pago_id': self.caja.pk, 'monto': '15', 'fecha': self.datos['fecha'],
            'operacion_id': str(uuid4()),
        }, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(respuesta.status_code, 201, respuesta.content)
        self.assertEqual(respuesta.json()['cuenta']['saldo_pendiente'], '35.00')
        self.assertEqual(efectivo_esperado_dia(timezone.localdate()), Decimal('-15'))
