from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from .dashboard import resumen_inicio
from .models import (VGCategoriaProducto, VGDetallePedido, VGIngrediente, VGMesa,
                     VGMetodoPago, VGNotaEntrega, VGPago, VGPedido, VGProducto, VGRol, VGUsuario)
from .reportes import resumen_ventas_rango


class DashboardTests(TestCase):
    def setUp(self):
        self.ahora = timezone.localtime()
        self.usuario = VGUsuario.objects.create_user(
            username='operador', cedula='97000009', email='prueba@example.test',
            id_role=VGRol.objects.get_or_create(nombre_role='Mesero')[0],
        )
        self.metodo = VGMetodoPago.objects.create(nombre='Prueba caja')
        self.url = '/api/admin/dashboard/'

    def test_acceso_y_cache(self):
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.usuario.id_role = VGRol.objects.get_or_create(nombre_role='Contador')[0]
        self.usuario.save()
        self.assertEqual(self.client.get(self.url, {'periodo': 'otro'}).status_code, 400)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('no-store', respuesta['Cache-Control'])
        self.assertEqual(respuesta.json()['actual']['tickets'], 0)

    def test_periodos_vacios_y_horas_futuras(self):
        for periodo, n, salto in [('hoy', 1, 7), ('ayer', 1, 7), ('7d', 7, 7), ('30d', 30, 30),
                                  ('mes', self.ahora.day, self.ahora.day)]:
            with self.subTest(periodo=periodo):
                d = resumen_inicio(periodo, self.ahora)
                self.assertEqual((d['hasta'] - d['desde']).days + 1, n)
                self.assertEqual((d['desde'] - d['comparacion_desde']).days, salto)
                self.assertEqual(d['actual']['promedio'], 0)
                self.assertEqual(len(d['actual']['serie']), {'hoy': self.ahora.hour + 1, 'ayer': 24}.get(periodo, n))
                self.assertEqual(d['pagos']['recibidos'], [])

    def test_documentos_pedidos_y_abonos_separados(self):
        mesa = VGMesa.objects.create(numero=401)
        pedidos = [VGPedido.objects.create(usuario=self.usuario, estado='pagado', total=10, subtotal=10, mesa=mesa)
                   for _ in range(2)]
        nota = VGNotaEntrega.objects.create(total=18, descuento_monto=2, metodo_pago=self.metodo)
        nota.pedidos.add(*pedidos)
        otra = VGNotaEntrega.objects.create(total=6, metodo_pago=self.metodo)
        otra.pedidos.add(pedidos[0])
        antigua = VGNotaEntrega.objects.create(total=8, metodo_pago=self.metodo)
        VGNotaEntrega.objects.filter(pk=antigua.pk).update(fecha_emision=self.ahora - timedelta(days=7))
        for doc, monto, estado in [(nota, 10, 'completado'), (nota, 3, 'completado'),
                                   (antigua, 5, 'completado'), (nota, 17, 'anulado')]:
            VGPago.objects.create(nota_entrega=doc, monto=monto, estado=estado, metodo_pago=self.metodo)
        VGPago.objects.create(nota_entrega=nota, monto=5, estado='completado',
                              metodo_pago=VGMetodoPago.objects.create(nombre='Cashea'))
        producto = VGProducto.objects.create(nombre='Carne', venta_por_peso=True, precio_venta=5,
                                             categoria=VGCategoriaProducto.objects.create(nombre='Parrilla'))
        VGDetallePedido.objects.create(pedido=pedidos[0], producto=producto, cantidad=2, peso_gramos=250, precio_unitario=5)
        with self.assertNumQueries(11):
            d = resumen_inicio('hoy', self.ahora)
        self.assertEqual(d['actual']['ventas'], resumen_ventas_rango(d['desde'], d['hasta'])['total_vendido'])
        self.assertEqual(d['actual']['ventas'], Decimal(24))
        self.assertEqual(d['actual']['pedidos'], 2)
        self.assertEqual(d['actual']['tickets'], 2)
        self.assertEqual(d['actual']['promedio'], 12)
        self.assertEqual(d['anterior']['ventas'], 8)
        self.assertEqual(d['pagos']['recibidos'][0]['monto'], 18)
        self.assertEqual(d['pagos']['financiados'][0]['monto'], 5)
        self.assertEqual(d['productos'][0]['gramos'], 500)
        self.assertEqual(d['productos'][0]['porciones'], 2)

    def test_mesas_y_alertas_son_actuales(self):
        mesa = VGMesa.objects.create(numero=420)
        for _ in range(2):
            VGPedido.objects.create(usuario=self.usuario, estado='pendiente', mesa=mesa, total=1, subtotal=1)
        for nombre, stock, minimo in [('Arroz', 5, 5), ('Yuca', 0, 10), ('Ajo', 0, 0)]:
            VGIngrediente.objects.create(nombre=nombre, stock_actual=stock, stock_minimo=minimo, unidad_medida='g')
        d = resumen_inicio('ayer', self.ahora)
        self.assertEqual(d['mesas']['ocupadas'], 1)
        self.assertEqual([a['nombre'] for a in d['alertas']], ['Yuca', 'Arroz'])
