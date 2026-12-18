from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from .models import (VGCategoriaProducto, VGDetallePedido, VGMesa, VGPedido,
                     VGProducto, VGRol, VGUsuario)


class RangoPedidosTests(TestCase):
    mesas = '/api/pedidos/mesas-atendidas/'
    delivery = '/api/pedidos/delivery/'

    def setUp(self):
        self.hoy = timezone.localdate()
        self.ayer = self.hoy - timedelta(days=1)
        self.rango = {'desde': self.ayer, 'hasta': self.hoy}
        self.usuarios = {}
        for i, nombre in enumerate(['Mesero', 'Administrador', 'Contador', 'Cajera']):
            rol, _ = VGRol.objects.get_or_create(nombre_role=nombre)
            self.usuarios[nombre] = VGUsuario.objects.create_user(
                username=nombre, cedula=str(78780000 + i), email=f'u{i}@example.org', id_role=rol, password='test',
            )
        self.mesa = VGMesa.objects.create(numero=56)
        self.producto = VGProducto.objects.create(
            nombre='Pabellon', categoria=VGCategoriaProducto.objects.create(nombre='Platos'),
            precio_venta='10.00', disponible=True,
        )

    def pedido(self, dias, tipo='local', estado='pendiente', rol='Mesero'):
        pedido = VGPedido.objects.create(
            usuario=self.usuarios[rol], mesa=self.mesa if tipo == 'local' else None,
            tipo_pedido=tipo, estado=estado, total=10, subtotal=10,
        )
        VGDetallePedido.objects.create(pedido=pedido, producto=self.producto, cantidad=1,
                                       precio_unitario=10, estado='pendiente')
        VGPedido.objects.filter(pk=pedido.pk).update(fecha_creacion=timezone.now() - timedelta(days=dias))
        return pedido

    def test_fechas_inclusivas_y_totales_por_dia(self):
        for dias in range(3):
            for tipo in ['local', 'delivery', 'llevar']:
                self.pedido(dias, tipo)
        self.pedido(1, estado='pagado')
        self.pedido(1, 'delivery', 'cancelado')
        for rol in ['Cajera', 'Administrador', 'Contador']:
            with self.subTest(rol=rol):
                self.client.force_login(self.usuarios[rol])
                for url, clave, cantidad in [(self.mesas, 'mesas', 1), (self.delivery, 'pedidos_delivery', 2)]:
                    actual = self.client.get(url).json()[clave]
                    self.assertEqual([p['fecha'] for p in actual], [str(self.hoy)] * cantidad)
                    grupos = self.client.get(url, self.rango).json()[clave]
                    self.assertCountEqual([p['fecha'] for p in grupos], [str(self.hoy), str(self.ayer)] * cantidad)
                    self.assertTrue(all(p['total'] == '10.00' for p in grupos))

    def test_mesero_solo_sus_pedidos_de_hoy(self):
        self.client.force_login(self.usuarios['Mesero'])
        propio = self.pedido(0)
        self.pedido(0, rol='Administrador')
        self.pedido(1)
        pedidos = self.client.get(self.mesas).json()['mesas'][0]['pedidos']
        self.assertEqual([p['id'] for p in pedidos], [propio.pk])
        self.assertEqual(self.client.get(self.mesas, self.rango).status_code, 403)
        self.assertEqual(self.client.get(self.delivery, self.rango).status_code, 401)

    def test_rango_invalido(self):
        self.client.force_login(self.usuarios['Cajera'])
        for url in [self.mesas, self.delivery]:
            for rango in [{'desde': self.ayer}, {'desde': self.hoy, 'hasta': self.ayer},
                          {'desde': 'abc', 'hasta': self.hoy},
                          {'desde': self.hoy, 'hasta': self.hoy + timedelta(days=1)}]:
                self.assertEqual(self.client.get(url, rango).status_code, 400)

    def test_mover_solo_afecta_la_fecha_seleccionada(self):
        self.client.force_login(self.usuarios['Cajera'])
        hoy = self.pedido(0, rol='Cajera')
        ayer = self.pedido(1, rol='Cajera')
        destino = VGMesa.objects.create(numero=57)
        respuesta = self.client.post(self.mesas + 'mover/', {
            'mesa_origen_id': self.mesa.pk, 'mesa_destino_id': destino.pk, 'fecha': str(self.ayer),
        }, content_type='application/json')
        self.assertEqual(respuesta.status_code, 200)
        hoy.refresh_from_db()
        ayer.refresh_from_db()
        self.assertEqual(hoy.mesa_id, self.mesa.pk)
        self.assertEqual(ayer.mesa_id, destino.pk)
