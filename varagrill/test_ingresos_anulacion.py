from decimal import Decimal

from django.core.cache import cache
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import VGIngresoExtra, VGMetodoPago, VGRol, VGUsuario
from .reportes import disponibilidad_por_cuenta
from .conciliacion_bancaria import AccionInvalida, _exigir_ingreso_vigente


class AnulacionIngresosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superusuario = VGUsuario.objects.create_superuser(username='autoriza', cedula='autoriza', password='ClavePrueba123')
        rol, _ = VGRol.objects.get_or_create(nombre_role='Administrador')
        cls.usuario = VGUsuario.objects.create_user(username='operador', cedula='operador', password='ClavePrueba123', id_role=rol)
        cls.staff = VGUsuario.objects.create_user(username='staff', cedula='staff', password='ClavePrueba123', is_staff=True)
        cls.caja = VGMetodoPago.objects.create(nombre='Efectivo prueba anulación', moneda='USD', es_efectivo=True)

    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.usuario)
        self.historial = '/api/admin/reportes/ingresos-no-facturados/'
        self.client.get(self.historial)
        self.csrf = self.client.cookies['csrftoken'].value
        self.ingreso = VGIngresoExtra.objects.create(tipo='ingreso_no_facturado', monto=Decimal('25'), metodo_pago=self.caja, creado_por=self.usuario)
        self.url = reverse('ingreso-parcial-anular', args=[self.ingreso.pk])

    def post(self, **datos):
        return self.client.post(self.url, {'username': 'autoriza', 'password': 'ClavePrueba123', 'motivo': 'Registro duplicado', **datos}, content_type='application/json', HTTP_X_CSRFTOKEN=self.csrf)

    def test_superusuario_autoriza_sin_cambiar_sesion_y_conserva_auditoria(self):
        antes = next(fila['saldo_disponible'] for fila in disponibilidad_por_cuenta(timezone.localdate())[0] if fila['id'] == self.caja.pk)
        self.assertEqual(self.post().status_code, 200)
        self.ingreso.refresh_from_db()
        self.assertEqual(self.ingreso.anulado_por, self.superusuario)
        self.assertEqual(self.ingreso.anulacion_solicitada_por, self.usuario)
        self.assertEqual(self.ingreso.actualizado_por, self.superusuario)
        self.assertEqual(self.ingreso.creado_por, self.usuario)
        self.assertEqual(str(self.client.session['_auth_user_id']), str(self.usuario.pk))
        despues = next(fila['saldo_disponible'] for fila in disponibilidad_por_cuenta(timezone.localdate())[0] if fila['id'] == self.caja.pk)
        self.assertEqual(despues, antes - Decimal('25'))
        fila = self.client.get(self.historial).json()
        self.assertEqual(Decimal(fila['total_usd']), 0)
        self.assertEqual(fila['ingresos'][0]['anulado_por'], 'autoriza')
        self.assertEqual(fila['ingresos'][0]['anulacion_solicitada_por'], 'operador')
        fecha = self.ingreso.anulado_en
        self.assertEqual(self.post(motivo='Segundo intento').status_code, 200)
        self.ingreso.refresh_from_db()
        self.assertEqual(self.ingreso.anulado_en, fecha)
        self.assertEqual(self.ingreso.motivo_anulacion, 'Registro duplicado')
        with self.assertRaises(AccionInvalida):
            _exigir_ingreso_vigente(self.ingreso.pk)

    def test_rechaza_claves_incorrectas_staff_e_inactivos(self):
        for datos in ({'password': 'incorrecta'}, {'username': 'operador'}, {'username': 'staff'}):
            self.assertEqual(self.post(**datos).status_code, 403)
        self.superusuario.is_active = False
        self.superusuario.save(update_fields=['is_active'])
        self.assertEqual(self.post().status_code, 403)
        self.ingreso.refresh_from_db()
        self.assertIsNone(self.ingreso.anulado_en)

    def test_limita_intentos_y_exige_csrf(self):
        self.assertEqual(self.client.post(self.url, {}, content_type='application/json').status_code, 403)
        for _ in range(5):
            self.assertEqual(self.post(password='incorrecta').status_code, 403)
        self.assertEqual(self.post().status_code, 429)

    def test_motivo_obligatorio_no_anula_propinas(self):
        self.assertEqual(self.post(motivo=' ').status_code, 400)
        self.ingreso.tipo = 'propina'
        self.ingreso.save(update_fields=['tipo'])
        self.assertEqual(self.post().status_code, 404)

    def test_cierre_impide_anulacion(self):
        from .models import VGCierreCaja
        VGCierreCaja.objects.create(fecha=timezone.localdate(), efectivo_esperado=25, efectivo_contado_final=25, diferencia=0)
        self.assertEqual(self.post().status_code, 409)
        self.ingreso.refresh_from_db()
        self.assertIsNone(self.ingreso.anulado_en)

    def test_credencial_obligatoria_incluso_para_superusuario(self):
        self.client.force_login(self.superusuario)
        self.assertEqual(self.post(password='').status_code, 400)
        anonimo = Client()
        self.assertEqual(anonimo.post(self.url, {}, content_type='application/json').status_code, 401)

    def test_banco_excluye_anulados_y_protege_conciliacion(self):
        from .models import VGConciliacionMovimiento, VGExtractoBancario, VGMovimientoBancario, VGCierreConciliacion
        from .conciliacion_bancaria import _cargar_pool, confirmar_vinculo
        from .reportes import _movimientos_flujo_bancario
        banco = VGMetodoPago.objects.create(nombre='Banco ingresos', moneda='VES', cuenta_bancaria='Banco ingresos')
        self.ingreso.metodo_pago = banco
        self.ingreso.tasa_cambio_referencia = Decimal('100')
        self.ingreso.save()
        hoy = timezone.localdate()
        self.assertEqual(len(_cargar_pool('Banco ingresos', hoy, hoy, True)), 1)
        self.assertEqual(len(_movimientos_flujo_bancario(hoy, hoy, [banco.pk], 'entrada')), 1)
        extracto = VGExtractoBancario.objects.create(cuenta_bancaria='Banco ingresos')
        mov = VGMovimientoBancario.objects.create(extracto=extracto, cuenta_bancaria='Banco ingresos', fecha=timezone.now(), tipo='credito', monto='2500', clase='otro_credito', huella='ingreso-prueba', estado='conciliado')
        vinculo = VGConciliacionMovimiento.objects.create(movimiento=mov, origen_tipo='ingreso_extra', origen_id=self.ingreso.pk, metodo='referencia', estado='confirmado')
        self.assertEqual(self.post().status_code, 409)
        vinculo.estado = 'sugerido'
        vinculo.save()
        cierre = VGCierreConciliacion.objects.create(cuenta_bancaria='Banco ingresos', fecha=hoy)
        self.assertEqual(self.post().status_code, 409)
        cierre.delete()
        self.assertEqual(self.post().status_code, 200)
        vinculo.refresh_from_db()
        mov.refresh_from_db()
        self.assertEqual((vinculo.estado, mov.estado), ('rechazado', 'pendiente'))
        self.assertEqual(_cargar_pool('Banco ingresos', hoy, hoy, True), [])
        self.assertEqual(_movimientos_flujo_bancario(hoy, hoy, [banco.pk], 'entrada'), [])
        filas, _ = disponibilidad_por_cuenta(hoy)
        self.assertEqual(next(f['saldo_disponible'] for f in filas if f['id'] == banco.pk), 0)
        vinculo.estado = 'sugerido'
        with self.assertRaises(AccionInvalida):
            confirmar_vinculo(vinculo, self.superusuario)
