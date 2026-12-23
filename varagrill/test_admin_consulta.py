from decimal import Decimal

from django.apps import apps
from django.contrib import admin
from django.contrib.auth.models import Permission
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .admin import RegistroConsultaPanel, RegistroConsultaSeccion
from .models import VGCuentaManual, VGIngresoExtra, VGMetodoPago, VGUsuario


class RegistroAdminTests(SimpleTestCase):
    def setUp(self):
        self.request = RequestFactory().get('/admin/')
        self.request.user = VGUsuario(username='supervisor', is_staff=True, is_superuser=True, is_active=True)

    def test_todos_los_modelos_estan_registrados(self):
        for modelo in apps.get_app_config('varagrill').get_models():
            with self.subTest(modelo=modelo.__name__):
                self.assertTrue(admin.site.is_registered(modelo))

    def test_operaciones_y_secciones_son_inmutables_incluso_para_superusuario(self):
        for modelo, panel in admin.site._registry.items():
            if not isinstance(panel, RegistroConsultaPanel):
                continue
            with self.subTest(modelo=modelo.__name__):
                self.assertTrue(panel.has_view_permission(self.request))
                self.assertFalse(panel.has_add_permission(self.request))
                self.assertFalse(panel.has_change_permission(self.request))
                self.assertFalse(panel.has_delete_permission(self.request))
                self.assertEqual(panel.get_actions(self.request), {})
                self.assertTrue({f.name for f in modelo._meta.fields}.issubset(panel.get_readonly_fields(self.request)))
                for seccion in panel.inlines:
                    self.assertTrue(issubclass(seccion, RegistroConsultaSeccion))
                    inline = seccion(modelo, admin.site)
                    self.assertFalse(inline.has_add_permission(self.request))
                    self.assertFalse(inline.has_change_permission(self.request))
                    self.assertFalse(inline.has_delete_permission(self.request))

    def test_compra_pedido_y_sus_pagos_no_tienen_vias_editables(self):
        for nombre in ('VGCompra', 'VGDetalleCompra', 'VGPedido', 'VGDetallePedido', 'VGPago',
                       'VGCuentaManual', 'VGMovimientoCuentaManual', 'VGIngresoExtra', 'VGFactura',
                       'VGGasto', 'VGAbonoCompra', 'VGAbonoGasto', 'VGConciliacionMovimiento',
                       'VGCierreCaja', 'VGLotePOS', 'VGMovimientoInventario'):
            self.assertIsInstance(admin.site._registry[apps.get_model('varagrill', nombre)], RegistroConsultaPanel)


class AdminConsultaHTTPTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superusuario = VGUsuario.objects.create_superuser(username='admin_consulta', cedula='admin-consulta')
        cls.staff = VGUsuario.objects.create_user(username='lector', cedula='lector', is_staff=True)
        cls.cuenta = VGCuentaManual.objects.create(
            direccion='pagar', tipo='general', nombre='Acreedor de prueba', motivo='Contrato',
            referencia='ADM-1', fecha=timezone.localdate(), moneda='USD', monto=Decimal('150'),
        )
        cls.metodo = VGMetodoPago.objects.create(nombre='Caja admin', moneda='USD', es_efectivo=True)
        cls.ingreso = VGIngresoExtra.objects.create(tipo='ingreso_no_facturado', monto=Decimal('50'), metodo_pago=cls.metodo)

    def setUp(self):
        self.client.force_login(self.superusuario)

    def test_index_y_listados_incluyen_todos_los_modelos(self):
        index = self.client.get(reverse('admin:index'))
        self.assertEqual(index.status_code, 200)
        for modelo in apps.get_app_config('varagrill').get_models():
            url = reverse(f'admin:varagrill_{modelo._meta.model_name}_changelist')
            with self.subTest(modelo=modelo.__name__):
                self.assertContains(index, url)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_superusuario_puede_consultar_pero_no_crear_editar_eliminar_ni_borrar_en_lote(self):
        for registro in (self.cuenta, self.ingreso):
            nombre = registro._meta.model_name
            detalle = reverse(f'admin:varagrill_{nombre}_change', args=[registro.pk])
            with self.subTest(modelo=nombre):
                pagina = self.client.get(detalle)
                self.assertEqual(pagina.status_code, 200)
                self.assertNotContains(pagina, 'name="_save"')
                self.assertNotContains(pagina, 'name="_addanother"')
                self.assertNotContains(pagina, 'class="deletelink"')
                self.assertEqual(self.client.post(detalle, {'monto': '0'}).status_code, 403)
                agregar = reverse(f'admin:varagrill_{nombre}_add')
                eliminar = reverse(f'admin:varagrill_{nombre}_delete', args=[registro.pk])
                self.assertEqual(self.client.get(agregar).status_code, 403)
                self.assertEqual(self.client.post(agregar, {'monto': '1'}).status_code, 403)
                self.assertEqual(self.client.post(eliminar, {'post': 'yes'}).status_code, 403)
                listado = reverse(f'admin:varagrill_{nombre}_changelist')
                self.client.post(listado, {'action': 'delete_selected', '_selected_action': [registro.pk], 'post': 'yes'})
                registro.refresh_from_db()
        self.assertEqual(self.cuenta.monto, Decimal('150'))
        self.assertEqual(self.ingreso.monto, Decimal('50'))

    def test_staff_necesita_permiso_de_consulta_y_no_gana_escritura(self):
        self.client.force_login(self.staff)
        url = reverse('admin:varagrill_vgcuentamanual_changelist')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.staff.user_permissions.add(Permission.objects.get(content_type__app_label='varagrill', codename='view_vgcuentamanual'))
        self.assertEqual(self.client.get(url).status_code, 200)
        detalle = reverse('admin:varagrill_vgcuentamanual_change', args=[self.cuenta.pk])
        self.assertEqual(self.client.get(detalle).status_code, 200)
        self.assertEqual(self.client.post(detalle, {'monto': '0'}).status_code, 403)
