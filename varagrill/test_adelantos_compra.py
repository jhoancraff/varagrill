from datetime import datetime, time, timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from . import conciliacion_bancaria, reportes
from .models import (
    VGAbonoCompra, VGAdelantoCompra, VGCierreConciliacion, VGCompra, VGCompraBorrador,
    VGConciliacionMovimiento, VGExtractoBancario, VGIngrediente, VGIngresoExtra,
    VGMetodoPago, VGMovimientoBancario, VGMovimientoInventario, VGReintegroAdelantoCompra,
    VGTasaCambio, VGUsuario,
)


class AdelantosCompraTests(TestCase):
    url = '/api/admin/compras/adelantos/'
    proveedor = 'Distribuidora La Vega'

    @classmethod
    def setUpTestData(cls):
        cls.admin = VGUsuario.objects.create_superuser(username='admin_adelantos', cedula='pruebas-adelantos')
        cls.hoy = timezone.localdate()
        VGTasaCambio.objects.update_or_create(fecha=cls.hoy, defaults={'tasa': Decimal('123.4567'), 'fuente': 'BCV'})
        cls.banco = VGMetodoPago.objects.create(nombre='BNC adelantos', moneda='VES', cuenta_bancaria='BNC Jurídico')
        cls.otro = VGMetodoPago.objects.create(nombre='Banco alterno adelantos', moneda='VES', cuenta_bancaria='Otro Banco')
        cls.usd = VGMetodoPago.objects.create(nombre='Caja adelantos USD', moneda='USD', es_efectivo=True)
        cls.harina = VGIngrediente.objects.create(nombre='Harina anticipos', unidad_medida='g', stock_actual=10)

    def setUp(self):
        self.client.force_login(self.admin)

    def post(self, url, data, status=200):
        respuesta = self.client.post(url, data=data, content_type='application/json')
        self.assertEqual(respuesta.status_code, status, respuesta.content)
        return respuesta.json()

    def registro(self, **datos):
        return self.post(self.url, {
            'proveedor_nombre': self.proveedor, 'metodo_pago_id': self.banco.pk,
            'importe': '2000.37', 'referencia': '12345678', **datos,
        }, 201)['adelanto']

    def cambiar(self, adelanto, accion, status=200, **datos):
        return self.post(f"{self.url}{adelanto['id']}/", {'accion': accion, 'motivo': 'Prueba', **datos}, status)

    def saldo(self, cuenta=None, fecha=None):
        cuenta = cuenta or self.banco
        cuentas, _ = reportes.disponibilidad_por_cuenta(fecha or self.hoy)
        clave = 'saldo_disponible_bs' if cuenta.moneda == 'VES' else 'saldo_disponible'
        return next(fila[clave] for fila in cuentas if fila['id'] == cuenta.pk)

    def linea_manual(self):
        self.post('/api/admin/compras/borrador/agregar/', {
            'ingrediente_id': self.harina.pk, 'cantidad': '5', 'precio_total': '10',
        }, 201)

    def confirmar_manual(self, adelanto, status=201, **datos):
        return self.post('/api/admin/compras/borrador/confirmar/', {
            'proveedor_nombre': self.proveedor, 'total_a_pagar_bs': '4000.99',
            'tiene_adelanto': True, 'adelanto_id': adelanto['id'], **datos,
        }, status)

    def test_anulacion_restauracion_exacta_sin_movimientos_de_inventario(self):
        VGIngresoExtra.objects.create(metodo_pago=self.banco, monto=Decimal('100'), tasa_cambio_referencia=Decimal('100'))
        self.assertEqual(self.saldo(), Decimal('10000'))
        adelanto = self.registro()
        self.assertEqual(self.saldo(), Decimal('7999.63'))
        self.assertFalse(VGCompra.objects.exists())
        self.assertFalse(VGMovimientoInventario.objects.exists())
        anulado = self.cambiar(adelanto, 'anular')['adelanto']
        self.assertEqual(self.saldo(), Decimal('10000'))
        self.assertEqual(anulado['historial'][-1]['anterior']['importe'], '2000.37')
        self.assertFalse(VGReintegroAdelantoCompra.objects.exists())

    def test_listado_para_compra_devuelve_solo_adelantos_pendientes(self):
        primero = self.registro(proveedor_nombre='Distribuidora  La Vega')
        segundo = self.registro(proveedor_nombre='DISTRIBUIDORA LA VEGA')
        otro = self.registro(proveedor_nombre='Otro proveedor')
        anulado = self.registro()
        self.cambiar(anulado, 'anular')

        respuesta = self.client.get(self.url, {'pendientes': '1'})
        self.assertEqual(respuesta.status_code, 200)
        registros = respuesta.json()['adelantos']
        self.assertEqual({a['id'] for a in registros}, {primero['id'], segundo['id'], otro['id']})

        respuesta = self.client.get(self.url, {'pendientes': '1', 'proveedor': self.proveedor})
        registros = respuesta.json()['adelantos']
        self.assertEqual({a['id'] for a in registros}, {primero['id'], segundo['id']})
        self.assertEqual({a['proveedor_clave'] for a in registros}, {'distribuidora la vega'})

    def test_edicion_y_reintegro_registran_importes_y_cuentas_reales(self):
        ayer = self.hoy - timedelta(days=1)
        adelanto = self.registro(fecha_pago=ayer.isoformat())
        editado = self.cambiar(adelanto, 'editar', importe='1900.22', proveedor_nombre=self.proveedor,
                               metodo_pago_id=self.banco.pk, fecha_pago=ayer.isoformat())['adelanto']
        self.assertEqual(editado['historial'][-1]['anterior']['importe'], '2000.37')
        reintegrado = self.cambiar(editado, 'reintegrar', importe='2390.18',
                                   metodo_pago_id=self.otro.pk, fecha_pago=self.hoy.isoformat())['adelanto']
        self.assertEqual(reintegrado['estado'], 'reintegrado')
        self.assertEqual(self.saldo(fecha=ayer), Decimal('-1900.22'))
        self.assertEqual(self.saldo(), Decimal('-1900.22'))
        self.assertEqual(self.saldo(self.otro), Decimal('2390.18'))
        self.cambiar(adelanto, 'reintegrar', 409)

    def test_flujo_bancario_ubica_adelanto_y_reintegro_en_sus_fechas(self):
        ayer = self.hoy - timedelta(days=1)
        adelanto = self.registro(fecha_pago=ayer.isoformat())
        self.cambiar(adelanto, 'reintegrar', importe='1970.49', metodo_pago_id=self.banco.pk)
        banco = self.banco.cuenta_bancaria
        for fecha, tipo, importe in (
            (ayer, 'salida', Decimal('2000.37')),
            (self.hoy, 'entrada', Decimal('1970.49')),
        ):
            with self.subTest(tipo=tipo):
                detalle = reportes.detalle_flujo_bancario_dia(fecha, banco, tipo)
                self.assertEqual([(m['documento_id'], m['monto_bs']) for m in detalle], [(adelanto['id'], importe)])
                mes = reportes.flujo_bancario_mensual(fecha.year, fecha.month, banco)
                dia = next(d for d in mes['dias'] if d['fecha'] == fecha)
                self.assertEqual(dia[f'{tipo}_bs'], importe)

    def test_pdf_flujo_bancario_exporta_adelanto_y_reintegro(self):
        ayer = self.hoy - timedelta(days=1)
        adelanto = self.registro(fecha_pago=ayer.isoformat())
        self.cambiar(adelanto, 'reintegrar', importe='1970.49', metodo_pago_id=self.banco.pk)
        flujo = reportes.flujo_bancario_rango(ayer, self.hoy, [self.banco.pk])
        self.assertEqual(
            [(m['fecha'], m['tipo'], m['monto_bs']) for m in flujo['movimientos']],
            [(ayer, 'salida', Decimal('2000.37')), (self.hoy, 'entrada', Decimal('1970.49'))],
        )
        self.assertEqual(flujo['movimientos'][0]['registrado_en'].date(), self.hoy)
        self.assertEqual(flujo['saldo_inicial'], Decimal('0'))
        self.assertEqual(flujo['neto'], Decimal('-29.88'))
        self.assertEqual(flujo['saldo_final'], Decimal('-29.88'))

        url = '/api/admin/reportes/flujo-bancario/pdf/'
        params = {'banco': self.banco.cuenta_bancaria, 'desde': ayer.isoformat(), 'hasta': self.hoy.isoformat()}
        respuesta = self.client.get(url, params)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta['Content-Type'], 'application/pdf')
        self.assertTrue(respuesta['Content-Disposition'].startswith('attachment; filename="flujo-bancario-bnc-juridico-'))
        self.assertTrue(respuesta.content.startswith(b'%PDF-'))
        self.assertEqual(self.client.get(url, {**params, 'banco': f'__metodo_{self.usd.pk}'}).status_code, 400)
        self.assertEqual(self.client.get(url, {**params, 'hasta': (ayer - timedelta(days=1)).isoformat()}).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get(url, params).status_code, 401)

    def test_manual_baja_deuda_y_bloquea_doble_aplicacion(self):
        adelanto = self.registro()
        self.linea_manual()
        self.confirmar_manual(adelanto, 400, proveedor_nombre='Otro proveedor')
        self.assertTrue(VGCompraBorrador.objects.exists())
        self.assertFalse(VGCompra.objects.exists())
        compra = self.confirmar_manual(adelanto)['compra']
        self.assertEqual(Decimal(compra['saldo_pendiente_bs']), Decimal('2000.62'))
        self.assertEqual(self.saldo(), Decimal('-2000.37'))
        self.assertFalse(VGAbonoCompra.objects.exists())
        self.cambiar(adelanto, 'anular', 409)
        self.linea_manual()
        self.confirmar_manual(adelanto, 409)
        self.harina.refresh_from_db()
        self.assertEqual(self.harina.stock_actual, Decimal('15'))
        resultado = self.post(f"/api/admin/compras/{compra['id']}/abonos/", {
            'metodo_pago_id': self.banco.pk, 'monto_bs': '2000.62',
        }, 201)
        self.assertEqual(resultado['compra']['estado_pago'], 'pagada')

    def test_excel_exige_tasa_pactada_y_revierte_stock_si_el_adelanto_no_procede(self):
        adelanto = self.registro(importe='3000')
        url = '/api/admin/catalogo/importar/'
        base = {
            'action': 'confirm', 'proveedor_nombre': self.proveedor, 'factura_total_usd': '20',
            'tiene_adelanto': True, 'adelanto_id': adelanto['id'],
            'items': [{'nombre': self.harina.nombre, 'unidad': 'g', 'cantidad': '5', 'precio_total': '10'}],
        }
        self.post(url, base, 400)
        self.post(url, {**base, 'tasa_adelanto': '100'}, 400)
        self.assertFalse(VGMovimientoInventario.objects.exists())
        compra = self.post(url, {**base, 'tasa_adelanto': '150'})['compra']
        self.assertEqual(compra['estado_pago'], 'pagada')
        self.assertEqual(Decimal(compra['adelanto']['tasa_aplicacion']), Decimal('150'))
        self.assertEqual(self.saldo(), Decimal('-3000'))

    def test_anular_compra_libera_adelanto_sin_devolver_dinero(self):
        adelanto = self.registro(importe='10', metodo_pago_id=self.usd.pk)
        self.linea_manual()
        compra = self.confirmar_manual(adelanto, total_a_pagar_bs='2000', tasa_adelanto='126.7893')['compra']
        self.assertEqual(Decimal(compra['saldo_pendiente_bs']), Decimal('732.11'))
        url = f"/api/admin/compras/{compra['id']}/anular/"
        avisos = self.client.get(url).json()['advertencias']
        self.post(url, {'motivo': 'Factura equivocada del proveedor', 'aceptadas': [a['codigo'] for a in avisos]})
        fila = VGAdelantoCompra.objects.get(pk=adelanto['id'])
        self.assertEqual(fila.estado, 'pendiente')
        self.assertIsNone(fila.compra_id)
        self.assertEqual(self.saldo(self.usd), Decimal('-10'))

    def test_conciliacion_importes_exactos_y_cierre_protegido(self):
        adelanto = self.registro()
        cuenta = self.banco.cuenta_bancaria
        extracto = VGExtractoBancario.objects.create(cuenta_bancaria=cuenta)
        movimiento = VGMovimientoBancario.objects.create(
            cuenta_bancaria=cuenta, extracto=extracto, fecha=timezone.make_aware(datetime.combine(self.hoy, time(12))),
            tipo='debito', clase='transferencia_enviada', monto=Decimal('2000.37'), referencia='12345678', huella='adelanto-1',
        )
        conciliacion_bancaria.conciliar(cuenta, self.hoy, self.hoy, self.admin, solo_movimientos=[movimiento])
        vinculo = VGConciliacionMovimiento.objects.get(movimiento=movimiento)
        self.assertEqual((vinculo.origen_tipo, vinculo.monto_sistema), ('adelanto_compra', Decimal('2000.37')))
        cierre = VGCierreConciliacion.objects.create(cuenta_bancaria=cuenta, fecha=self.hoy)
        self.cambiar(adelanto, 'anular', 409)
        cierre.estado = 'reabierto'
        cierre.save()
        self.cambiar(adelanto, 'anular')
        self.assertFalse(movimiento.vinculos.exists())
