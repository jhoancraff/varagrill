from django.apps import apps
from django.contrib import admin
from django.db import models
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    VGUsuario, VGRol, VGMesa, VGCliente, VGCategoriaProducto, VGProducto,
    VGIngrediente, VGPreparacion, VGRecetaPreparacion, VGRecetaProducto,
    VGCompra, VGDetalleCompra, VGMovimientoInventario, VGPedido, VGDetallePedido, VGPago, VGPromocion, VGRecomendacionChef,
    VGAjusteInventario, VGDetalleAjusteInventario, VGCierreInventario,
)


class SoloConsulta:
    """Las operaciones se realizan desde la aplicación, con su auditoría y validaciones."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields) + tuple(
            field.name for field in self.model._meta.many_to_many
        )


class RegistroConsultaPanel(SoloConsulta, admin.ModelAdmin):
    actions = None
    list_per_page = 50

    def get_actions(self, request):
        # También bloquea acciones globales que pudieran agregarse al AdminSite.
        return {}

    def get_list_display(self, request):
        nombres = {field.name for field in self.model._meta.fields}
        preferidos = (
            'direccion', 'tipo', 'nombre', 'referencia', 'numero_factura', 'codigo',
            'descripcion', 'fecha', 'fecha_pago', 'monto', 'importe', 'moneda',
            'estado', 'anulado_en', 'creado_por',
        )
        columnas = [nombre for nombre in preferidos if nombre in nombres]
        return ('pk', *(columnas[:6] or ['__str__']))

    def get_list_filter(self, request):
        nombres = {field.name for field in self.model._meta.fields}
        return tuple(nombre for nombre in ('direccion', 'tipo', 'moneda', 'estado', 'anulado_en') if nombre in nombres)

    def get_search_fields(self, request):
        # Incluye referencias y motivos sin depender de relaciones de cada modelo.
        return tuple(
            field.name for field in self.model._meta.fields
            if isinstance(field, (models.CharField, models.TextField))
            and field.name not in ('password',)
        )


class RegistroConsultaSeccion(SoloConsulta, admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True


# ---------------------------------------------------------------------------
# VGUsuario ya ES el modelo de usuario (AbstractUser), así que sus campos
# extra van directo en el mismo formulario de "Agregar/editar usuario" de
# siempre — sin secciones aparte ni tablas unidas.
# (DjangoUserAdmin y admin.ModelAdmin/TabularInline son nombres del propio
# framework de Django; las clases que yo defino no usan "Admin"/"Inline".)
# ---------------------------------------------------------------------------
@admin.register(VGUsuario)
class VGUsuarioPanel(DjangoUserAdmin):
    model = VGUsuario
    list_display = DjangoUserAdmin.list_display + ("cedula", "id_role")
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Datos del restaurante", {"fields": ("cedula", "telefono", "fecha_nacimiento", "id_role")}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("Datos del restaurante", {"fields": ("cedula", "telefono", "fecha_nacimiento", "id_role")}),
    )


admin.site.register(VGRol)
admin.site.register(VGMesa)
admin.site.register(VGCliente)
admin.site.register(VGCategoriaProducto)
admin.site.register(VGMovimientoInventario, RegistroConsultaPanel)


class VGRecetaProductoSeccion(admin.TabularInline):
    model = VGRecetaProducto
    extra = 1


@admin.register(VGProducto)
class VGProductoPanel(admin.ModelAdmin):
    list_display = ("nombre", "categoria", "precio_venta", "disponible")
    list_filter = ("categoria", "disponible")
    search_fields = ("nombre",)
    inlines = [VGRecetaProductoSeccion]


class VGRecetaPreparacionSeccion(admin.TabularInline):
    model = VGRecetaPreparacion
    fk_name = "preparacion"
    extra = 1


@admin.register(VGPreparacion)
class VGPreparacionPanel(admin.ModelAdmin):
    list_display = ("nombre", "rendimiento_cantidad", "rendimiento_unidad")
    inlines = [VGRecetaPreparacionSeccion]


@admin.register(VGIngrediente)
class VGIngredientePanel(admin.ModelAdmin):
    list_display = ("nombre", "stock_actual", "stock_minimo", "unidad_medida")
    list_filter = ("unidad_medida",)


class VGDetalleCompraSeccion(RegistroConsultaSeccion):
    model = VGDetalleCompra


@admin.register(VGCompra)
class VGCompraPanel(RegistroConsultaPanel):
    list_display = ("id", "proveedor_nombre", "fecha_compra", "total", "estado")
    list_filter = ("estado",)
    inlines = [VGDetalleCompraSeccion]


class VGDetallePedidoSeccion(RegistroConsultaSeccion):
    model = VGDetallePedido


class VGPagoSeccion(RegistroConsultaSeccion):
    model = VGPago
    extra = 0


@admin.register(VGPedido)
class VGPedidoPanel(RegistroConsultaPanel):
    list_display = ("id", "mesa", "usuario", "estado", "total", "fecha_creacion")
    list_filter = ("estado", "tipo_pedido")
    inlines = [VGDetallePedidoSeccion, VGPagoSeccion]

@admin.register(VGPromocion)
class VGPromocionPanel(admin.ModelAdmin):
    list_display = ("titulo", "producto", "tipo_descuento", "valor_descuento", "fecha_inicio", "fecha_fin", "activo")
    list_filter = ("activo", "tipo_descuento")
    search_fields = ("titulo",)


@admin.register(VGRecomendacionChef)
class VGRecomendacionChefPanel(admin.ModelAdmin):
    list_display = ("producto", "fecha", "activo")
    list_filter = ("activo", "fecha")
    search_fields = ("producto__nombre",)


class VGDetalleAjusteInventarioSeccion(RegistroConsultaSeccion):
    model = VGDetalleAjusteInventario
    extra = 0


@admin.register(VGAjusteInventario)
class VGAjusteInventarioPanel(RegistroConsultaPanel):
    list_display = ("id", "anio", "mes", "estado", "fecha_creacion")
    list_filter = ("estado", "anio", "mes")
    inlines = [VGDetalleAjusteInventarioSeccion]


@admin.register(VGCierreInventario)
class VGCierreInventarioPanel(RegistroConsultaPanel):
    list_display = ("anio", "mes", "fecha_cierre")
    list_filter = ("anio", "mes")


# Los catálogos ya configurados arriba conservan sus formularios. Todo modelo
# restante se publica como consulta: documentos, saldos, abonos, lotes,
# conciliación, auditoría y configuración no deben saltarse los flujos del ERP.
# get_models() excluye modelos abstractos y tablas M2M automáticas.
for modelo in apps.get_app_config('varagrill').get_models():
    if not admin.site.is_registered(modelo):
        admin.site.register(modelo, RegistroConsultaPanel)
