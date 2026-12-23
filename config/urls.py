"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from pathlib import Path

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404
from django.urls import path, re_path
from django.views.static import serve

from varagrill.ingresos_anulacion import anular_ingreso_parcial_view
from varagrill.dashboard import dashboard_view
from varagrill.api_views import (
    LoginView,
    LogoutView,
    MesaListView,
    ProductoListView,
    SessionStatusView,
    adicionales_disponibles_view,
    admin_catalog_view,
    admin_categorias_view,
    admin_chef_recommendations_view,
    admin_compras_view,
    admin_configuracion_costeo_view,
    admin_impresora_caja_view,
    admin_ingredientes_bulk_create_view,
    admin_ingredientes_import_view,
    admin_mesas_view,
    admin_products_view,
    admin_promotions_view,
    admin_recipes_view,
    admin_users_view,
    compra_detail_view,
    kitchen_order_status_update_view,
    kitchen_orders_view,
    mesa_atendida_mover_view,
    mesas_atendidas_view,
    mesas_ocupadas_view,
    meseros_disponibles_view,
    pedido_create_view,
    pedido_detail_view,
    pedido_detalle_eliminar_view,
    pedido_detalle_mover_view,
    pedido_detalle_reimprimir_view,
    pedido_reimprimir_comanda_view,
    pedido_update_view,
    pedidos_cobro_view,
    pedidos_delivery_view,
    promociones_activas_view,
    product_image_view,
    recomendaciones_chef_activas_view,
    reporte_margen_ganancia_view,
    reporte_margen_productos_view,
    tasa_cambio_view,
)
from varagrill.categorias_inventario_views import admin_categorias_inventario_view
from varagrill.merma_ingredientes_views import admin_merma_ingredientes_view
from varagrill.stock_minimo_views import admin_stock_minimo_view
from varagrill.delivery_views import pedido_cargo_delivery_view, zonas_delivery_view
from varagrill.servicios_adicionales_views import (
    pedido_servicios_view,
    servicio_adicional_detail_view,
    servicios_adicionales_view,
)
from varagrill.reportes_pdf_views import (
    reporte_cuentas_por_cobrar_pdf_view,
    reporte_cuentas_por_pagar_pdf_view,
    reporte_facturado_pdf_view,
    reporte_flujo_bancario_pdf_view,
    reporte_conciliacion_bancaria_pdf_view,
    reporte_margen_por_plato_pdf_view,
    reporte_gastos_pdf_view,
    reporte_inventario_pdf_view,
)
from varagrill.ajustes_inventario_views import (
    admin_ajuste_inventario_actualizar_view,
    admin_ajuste_inventario_agregar_view,
    admin_ajuste_inventario_crear_view,
    admin_ajuste_inventario_descartar_view,
    admin_ajuste_inventario_detalle_view,
    admin_ajuste_inventario_editar_view,
    admin_ajuste_inventario_guardar_view,
    admin_ajuste_inventario_quitar_view,
    admin_ajuste_inventario_view,
    admin_cierre_inventario_view,
)
from varagrill.adelantos_compra_views import adelantos_compra_view
from varagrill.cuentas_manuales_views import cuenta_manual_abono_view, cuenta_manual_anular_view, cuentas_manuales_view
from varagrill.compras_views import (
    admin_compra_borrador_agregar_view,
    admin_compra_borrador_confirmar_view,
    admin_compra_borrador_descartar_view,
    admin_compra_borrador_editar_view,
    admin_compra_borrador_quitar_view,
    admin_compra_borrador_view,
    compra_abono_view,
    compra_nota_credito_anular_view,
    compra_anular_view,
    compra_nota_credito_view,
    reporte_notas_credito_compra_view,
    cuentas_por_pagar_view,
)
from varagrill.conciliacion_bancaria_views import (
    conciliacion_candidatos_view,
    conciliacion_cerrar_dia_view,
    conciliacion_cierres_view,
    conciliacion_conciliar_view,
    conciliacion_confirmar_probables_view,
    conciliacion_cuentas_view,
    conciliacion_extractos_view,
    conciliacion_importar_view,
    conciliacion_movimiento_accion_view,
    conciliacion_movimientos_view,
    conciliacion_reabrir_cierre_view,
    conciliacion_reverso_view,
)
from varagrill.contabilidad_views import (
    admin_ingresos_no_facturados_view,
    admin_metodos_pago_view,
    admin_transferencias_cuentas_view,
    ingresos_extra_view,
    metodos_pago_activos_view,
    admin_lotes_pos_view,
    reporte_conciliacion_bancaria_view,
    reporte_cuadre_caja_rango_view,
    reporte_cuadre_caja_view,
    reporte_cuentas_cobradas_dia_view,
    reporte_cuentas_por_cobrar_view,
    reporte_disponibilidad_cuentas_view,
    reporte_estado_resultados_view,
    reporte_flujo_bancario_detalle_view,
    reporte_flujo_bancario_view,
    reporte_movimiento_productos_view,
    reporte_venta_nota_detalle_view,
    reporte_ventas_dia_view,
)
from varagrill.comida_empleados_views import (
    comida_empleados_anular_view,
    comida_empleados_detalle_view,
    comida_empleados_opciones_view,
    comida_empleados_previsualizar_view,
    comida_empleados_view,
)
from varagrill.movimientos_inventario_views import (
    movimiento_inventario_nota_view,
    movimiento_inventario_pedido_view,
    reporte_movimiento_inventario_detalle_view,
    reporte_movimiento_inventario_view,
)
from varagrill.alertas_costos_views import alerta_costo_revisar_view, alertas_costos_view
from varagrill.correcciones_fecha_views import admin_correcciones_fecha_view
from varagrill.gastos_views import (
    admin_categorias_gasto_view,
    admin_gastos_view,
    gasto_abono_view,
    gasto_detail_view,
    gasto_inhabilitar_view,
)
from varagrill.devoluciones_views import (
    devolucion_crear_view,
    nota_credito_detail_view,
    notas_credito_view,
)
from varagrill.facturacion_views import (
    clientes_buscar_view,
    cuentas_por_cobrar_view,
    datos_fiscales_view,
    factura_abono_view,
    factura_anular_view,
    factura_detail_view,
    factura_reimprimir_view,
    facturas_view,
    nota_entrega_abono_view,
    nota_entrega_abono_anular_view,
    nota_entrega_cobro_reimprimir_view,
    nota_entrega_detail_view,
    nota_entrega_reimprimir_view,
    notas_entrega_view,
    prefactura_anular_view,
    prefactura_convertir_view,
    prefacturas_view,
)

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIST_DIR = BASE_DIR / 'frontend' / 'dist'


def serve_frontend(request, path='index.html'):
    if not FRONTEND_DIST_DIR.exists():
        raise Http404('Frontend dist not built yet.')

    final_path = path or 'index.html'
    if final_path == '':
        final_path = 'index.html'

    return serve(request, final_path, str(FRONTEND_DIST_DIR))


urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/mesas/', MesaListView.as_view(), name='mesa-list'),
    path('api/productos/', ProductoListView.as_view(), name='producto-list'),
    path('api/productos/<int:product_id>/imagen/', product_image_view, name='producto-imagen'),
    path('api/adicionales/', adicionales_disponibles_view, name='adicionales-list'),
    path('api/pedidos/', pedido_create_view, name='pedido-create'),
    path('api/admin/catalogo/', admin_catalog_view, name='admin-catalog'),
    path('api/admin/catalogo/importar/', admin_ingredientes_import_view, name='admin-catalog-import'),
    path('api/admin/catalogo/importar-simple/', admin_ingredientes_bulk_create_view, name='admin-catalog-bulk-create'),
    path('api/admin/compras/adelantos/', adelantos_compra_view, name='admin-adelantos-compra'),
    path('api/admin/compras/adelantos/<int:adelanto_id>/', adelantos_compra_view, name='admin-adelanto-compra'),
    path('api/admin/compras/', admin_compras_view, name='admin-compras'),
    path('api/admin/compras/<int:compra_id>/', compra_detail_view, name='admin-compra-detail'),
    path('api/admin/compras/<int:compra_id>/abonos/', compra_abono_view, name='admin-compra-abono'),
    path('api/admin/compras/<int:compra_id>/notas-credito/', compra_nota_credito_view, name='admin-compra-nota-credito'),
    path('api/admin/compras/<int:compra_id>/anular/', compra_anular_view, name='admin-compra-anular'),
    path('api/admin/compras/notas-credito/<int:nota_id>/anular/', compra_nota_credito_anular_view, name='admin-compra-nota-credito-anular'),
    path('api/admin/reportes/notas-credito-compra/', reporte_notas_credito_compra_view, name='admin-reporte-notas-credito-compra'),
    path('api/admin/compras/borrador/', admin_compra_borrador_view, name='admin-compra-borrador'),
    path('api/admin/compras/borrador/agregar/', admin_compra_borrador_agregar_view, name='admin-compra-borrador-agregar'),
    path('api/admin/compras/borrador/editar/', admin_compra_borrador_editar_view, name='admin-compra-borrador-editar'),
    path('api/admin/compras/borrador/quitar/', admin_compra_borrador_quitar_view, name='admin-compra-borrador-quitar'),
    path('api/admin/compras/borrador/descartar/', admin_compra_borrador_descartar_view, name='admin-compra-borrador-descartar'),
    path('api/admin/compras/borrador/confirmar/', admin_compra_borrador_confirmar_view, name='admin-compra-borrador-confirmar'),
    path('api/admin/inventario/ajuste/', admin_ajuste_inventario_view, name='admin-ajuste-inventario'),
    path('api/admin/inventario/ajuste/crear/', admin_ajuste_inventario_crear_view, name='admin-ajuste-inventario-crear'),
    path('api/admin/inventario/ajuste/actualizar/', admin_ajuste_inventario_actualizar_view, name='admin-ajuste-inventario-actualizar'),
    path('api/admin/inventario/ajuste/<int:ajuste_id>/', admin_ajuste_inventario_detalle_view, name='admin-ajuste-inventario-detalle'),
    path('api/admin/inventario/ajuste/agregar/',admin_ajuste_inventario_agregar_view, name='admin-ajuste-inventario-agregar'),
    path('api/admin/inventario/ajuste/editar/', admin_ajuste_inventario_editar_view, name='admin-ajuste-inventario-editar'),
    path('api/admin/inventario/ajuste/quitar/', admin_ajuste_inventario_quitar_view, name='admin-ajuste-inventario-quitar'),
    path('api/admin/inventario/ajuste/guardar/', admin_ajuste_inventario_guardar_view, name='admin-ajuste-inventario-guardar'),
    path('api/admin/inventario/ajuste/descartar/', admin_ajuste_inventario_descartar_view, name='admin-ajuste-inventario-descartar'),
    path('api/admin/inventario/cierre/', admin_cierre_inventario_view, name='admin-cierre-inventario'),
    path('api/cuentas-por-pagar/', cuentas_por_pagar_view, name='cuentas-por-pagar'),
    path('api/cuentas-por-pagar/manuales/', cuentas_manuales_view, {'direccion': 'pagar'}, name='cuentas-manuales-por-pagar'),
    path('api/cuentas-por-pagar/manuales/<int:cuenta_id>/anular/', cuenta_manual_anular_view, {'direccion': 'pagar'}, name='cuenta-manual-pagar-anular'),
    path('api/cuentas-por-pagar/manuales/<int:cuenta_id>/abonos/<int:movimiento_id>/anular/', cuenta_manual_anular_view, {'direccion': 'pagar'}, name='cuenta-manual-pagar-abono-anular'),
    path('api/cuentas-por-pagar/manuales/<int:cuenta_id>/abonos/', cuenta_manual_abono_view, {'direccion': 'pagar'}, name='cuenta-manual-pagar-abono'),
    path('api/admin/correcciones-fecha/', admin_correcciones_fecha_view, name='admin-correcciones-fecha'),
    path('api/admin/gastos/', admin_gastos_view, name='admin-gastos'),
    path('api/admin/gastos/<int:gasto_id>/', gasto_detail_view, name='admin-gasto-detail'),
    path('api/admin/gastos/<int:gasto_id>/abonos/', gasto_abono_view, name='admin-gasto-abono'),
    path('api/admin/gastos/<int:gasto_id>/inhabilitar/', gasto_inhabilitar_view, name='admin-gasto-inhabilitar'),
    path('api/admin/categorias-gasto/', admin_categorias_gasto_view, name='admin-categorias-gasto'),
    path('api/admin/categorias/', admin_categorias_view, name='admin-categorias'),
    path('api/admin/categorias-inventario/', admin_categorias_inventario_view, name='admin-categorias-inventario'),
    path('api/admin/merma-ingredientes/', admin_merma_ingredientes_view, name='admin-merma-ingredientes'),
    path('api/admin/dashboard/', dashboard_view, name='admin-dashboard'),
    path('api/admin/stock-minimo/', admin_stock_minimo_view, name='admin-stock-minimo'),
    path('api/admin/impresora-caja/', admin_impresora_caja_view, name='admin-impresora-caja'),
    path('api/admin/recetas/', admin_recipes_view, name='admin-recipes'),
    path('api/admin/comida-empleados/', comida_empleados_view, name='admin-comida-empleados'),
    path('api/admin/comida-empleados/opciones/', comida_empleados_opciones_view, name='admin-comida-empleados-opciones'),
    path(
        'api/admin/comida-empleados/previsualizar/', comida_empleados_previsualizar_view,
        name='admin-comida-empleados-previsualizar',
    ),
    path('api/admin/comida-empleados/<int:comida_id>/', comida_empleados_detalle_view, name='admin-comida-empleados-detalle'),
    path(
        'api/admin/comida-empleados/<int:comida_id>/anular/', comida_empleados_anular_view,
        name='admin-comida-empleados-anular',
    ),
    path('api/admin/configuracion-costeo/', admin_configuracion_costeo_view, name='admin-configuracion-costeo'),
    path('api/admin/alertas-costos/', alertas_costos_view, name='admin-alertas-costos'),
    path('api/admin/alertas-costos/<int:alerta_id>/revisar/', alerta_costo_revisar_view, name='admin-alerta-costo-revisar'),
    path('api/admin/promociones/', admin_promotions_view, name='admin-promotions'),
    path('api/admin/recomendaciones-chef/', admin_chef_recommendations_view, name='admin-chef-recommendations'),
    path('api/admin/reportes/cuadre-caja/', reporte_cuadre_caja_view, name='admin-reporte-cuadre-caja'),
    path('api/admin/reportes/cuadre-caja-rango/', reporte_cuadre_caja_rango_view, name='admin-reporte-cuadre-caja-rango'),
    path('api/admin/reportes/disponibilidad-cuentas/', reporte_disponibilidad_cuentas_view, name='admin-reporte-disponibilidad-cuentas'),
    path('api/admin/reportes/conciliacion-bancaria/', reporte_conciliacion_bancaria_view, name='admin-reporte-conciliacion-bancaria'),
    path('api/admin/reportes/ventas-dia/', reporte_ventas_dia_view, name='admin-reporte-ventas-dia'),
    path('api/admin/reportes/ventas-dia/<int:nota_id>/', reporte_venta_nota_detalle_view, name='admin-reporte-venta-nota-detalle'),
    path('api/admin/reportes/cuentas-por-cobrar/', reporte_cuentas_por_cobrar_view, name='admin-reporte-cuentas-por-cobrar'),
    path('api/admin/reportes/cuentas-cobradas-dia/', reporte_cuentas_cobradas_dia_view, name='admin-reporte-cuentas-cobradas-dia'),
    path('api/admin/reportes/margen-ganancia/', reporte_margen_ganancia_view, name='admin-reporte-margen-ganancia'),
    path('api/admin/reportes/margen-productos/', reporte_margen_productos_view, name='admin-reporte-margen-productos'),
    path('api/admin/reportes/inventario-pdf/', reporte_inventario_pdf_view, name='admin-reporte-inventario-pdf'),
    path('api/admin/conciliacion-bancaria/cuentas/', conciliacion_cuentas_view, name='conciliacion-cuentas'),
    path('api/admin/conciliacion-bancaria/importar/', conciliacion_importar_view, name='conciliacion-importar'),
    path('api/admin/conciliacion-bancaria/extractos/', conciliacion_extractos_view, name='conciliacion-extractos'),
    path('api/admin/conciliacion-bancaria/movimientos/', conciliacion_movimientos_view, name='conciliacion-movimientos'),
    path('api/admin/conciliacion-bancaria/movimientos/<int:movimiento_id>/accion/', conciliacion_movimiento_accion_view, name='conciliacion-movimiento-accion'),
    path('api/admin/conciliacion-bancaria/movimientos/<int:movimiento_id>/candidatos/', conciliacion_candidatos_view, name='conciliacion-movimiento-candidatos'),
    path('api/admin/conciliacion-bancaria/conciliar/', conciliacion_conciliar_view, name='conciliacion-conciliar'),
    path('api/admin/conciliacion-bancaria/confirmar-probables/', conciliacion_confirmar_probables_view, name='conciliacion-confirmar-probables'),
    path('api/admin/conciliacion-bancaria/reverso/', conciliacion_reverso_view, name='conciliacion-reverso'),
    path('api/admin/conciliacion-bancaria/cierres/', conciliacion_cierres_view, name='conciliacion-cierres'),
    path('api/admin/conciliacion-bancaria/cierres/cerrar/', conciliacion_cerrar_dia_view, name='conciliacion-cerrar-dia'),
    path('api/admin/conciliacion-bancaria/cierres/<int:cierre_id>/reabrir/', conciliacion_reabrir_cierre_view, name='conciliacion-reabrir-cierre'),
    path('api/admin/conciliacion-bancaria/pdf/', reporte_conciliacion_bancaria_pdf_view, name='conciliacion-pdf'),
    path('api/admin/reportes/gastos-pdf/', reporte_gastos_pdf_view, name='admin-reporte-gastos-pdf'),
    path('api/admin/reportes/facturado-pdf/', reporte_facturado_pdf_view, name='admin-reporte-facturado-pdf'),
    path(
        'api/admin/reportes/margen-por-plato-pdf/', reporte_margen_por_plato_pdf_view,
        name='admin-reporte-margen-por-plato-pdf',
    ),
    path('api/admin/reportes/cuentas-por-pagar-pdf/', reporte_cuentas_por_pagar_pdf_view, name='admin-reporte-cuentas-por-pagar-pdf'),
    path('api/admin/reportes/cuentas-por-cobrar-pdf/', reporte_cuentas_por_cobrar_pdf_view, name='admin-reporte-cuentas-por-cobrar-pdf'),
    path('api/admin/reportes/estado-resultados/', reporte_estado_resultados_view, name='admin-reporte-estado-resultados'),
    path('api/admin/reportes/movimiento-productos/', reporte_movimiento_productos_view, name='admin-reporte-movimiento-productos'),
    path(
        'api/admin/reportes/movimiento-inventario/', reporte_movimiento_inventario_view,
        name='admin-reporte-movimiento-inventario',
    ),
    path(
        'api/admin/reportes/movimiento-inventario/ingrediente/<int:ingrediente_id>/',
        reporte_movimiento_inventario_detalle_view, name='admin-reporte-movimiento-inventario-detalle',
    ),
    path(
        'api/admin/reportes/movimiento-inventario/pedido/<int:pedido_id>/', movimiento_inventario_pedido_view,
        name='admin-movimiento-inventario-pedido',
    ),
    path(
        'api/admin/reportes/movimiento-inventario/nota-entrega/<int:nota_id>/', movimiento_inventario_nota_view,
        name='admin-movimiento-inventario-nota',
    ),
    path('api/admin/reportes/flujo-bancario/', reporte_flujo_bancario_view, name='admin-reporte-flujo-bancario'),
    path('api/admin/reportes/flujo-bancario/detalle/', reporte_flujo_bancario_detalle_view, name='admin-reporte-flujo-bancario-detalle'),
    path('api/admin/reportes/flujo-bancario/pdf/', reporte_flujo_bancario_pdf_view, name='admin-reporte-flujo-bancario-pdf'),
    path('api/admin/metodos-pago/', admin_metodos_pago_view, name='admin-metodos-pago'),
    path('api/admin/lotes-pos/', admin_lotes_pos_view, name='admin-lotes-pos'),
    path('api/admin/transferencias-cuentas/', admin_transferencias_cuentas_view, name='admin-transferencias-cuentas'),
    path('api/admin/reportes/ingresos-no-facturados/', admin_ingresos_no_facturados_view, name='admin-reporte-ingresos-no-facturados'),
    path('api/metodos-pago/', metodos_pago_activos_view, name='metodos-pago-activos'),
    path('api/contabilidad/ingresos-extra/<int:ingreso_id>/anular/', anular_ingreso_parcial_view, name='ingreso-parcial-anular'),
    path('api/contabilidad/ingresos-extra/', ingresos_extra_view, name='ingresos-extra'),
    path('api/promociones/', promociones_activas_view, name='promociones-activas'),
    path('api/recomendaciones-chef/', recomendaciones_chef_activas_view, name='recomendaciones-chef-activas'),
    path('api/tasa-cambio/', tasa_cambio_view, name='tasa-cambio'),
    path('api/admin/usuarios/', admin_users_view, name='admin-users'),
    path('api/admin/mesas/', admin_mesas_view, name='admin-mesas'),
    path('api/admin/productos/', admin_products_view, name='admin-products'),
    path('api/pedidos/cocina/', kitchen_orders_view, name='kitchen-orders'),
    path('api/pedidos/mesas-atendidas/', mesas_atendidas_view, name='mesas-atendidas'),
    path('api/mesas/ocupadas/', mesas_ocupadas_view, name='mesas-ocupadas'),
    path('api/pedidos/mesas-atendidas/mover/', mesa_atendida_mover_view, name='mesas-atendidas-mover'),
    path('api/pedidos/delivery/', pedidos_delivery_view, name='pedidos-delivery'),
    path('api/pedidos/cobro/', pedidos_cobro_view, name='pedidos-cobro'),
    path('api/pedidos/<int:pedido_id>/', pedido_detail_view, name='pedido-detail'),
    path('api/pedidos/<int:pedido_id>/actualizar/', pedido_update_view, name='pedido-update'),
    path('api/pedidos/<int:pedido_id>/items/<int:detalle_id>/eliminar/', pedido_detalle_eliminar_view, name='pedido-detalle-eliminar'),
    path('api/pedidos/<int:pedido_id>/items/<int:detalle_id>/mover/', pedido_detalle_mover_view, name='pedido-detalle-mover'),
    path('api/pedidos/<int:pedido_id>/items/<int:detalle_id>/reimprimir/', pedido_detalle_reimprimir_view, name='pedido-detalle-reimprimir'),
    path('api/pedidos/meseros-disponibles/', meseros_disponibles_view, name='meseros-disponibles'),
    path('api/pedidos/<int:pedido_id>/estado/', kitchen_order_status_update_view, name='kitchen-order-status-update'),
    path('api/pedidos/<int:pedido_id>/reimprimir-comanda/', pedido_reimprimir_comanda_view, name='pedido-reimprimir-comanda'),
    path('api/clientes/buscar/', clientes_buscar_view, name='clientes-buscar'),
    path('api/delivery/zonas/', zonas_delivery_view, name='delivery-zonas'),
    path('api/servicios-adicionales/', servicios_adicionales_view, name='servicios-adicionales'),
    path('api/servicios-adicionales/<int:servicio_id>/', servicio_adicional_detail_view, name='servicio-adicional-detalle'),
    path('api/pedidos/<int:pedido_id>/servicios/', pedido_servicios_view, name='pedido-servicios'),
    path('api/pedidos/<int:pedido_id>/delivery/', pedido_cargo_delivery_view, name='pedido-cargo-delivery'),
    path('api/admin/datos-fiscales/', datos_fiscales_view, name='admin-datos-fiscales'),
    path('api/prefacturas/', prefacturas_view, name='prefacturas'),
    path('api/prefacturas/<int:prefactura_id>/convertir/', prefactura_convertir_view, name='prefactura-convertir'),
    path('api/prefacturas/<int:prefactura_id>/anular/', prefactura_anular_view, name='prefactura-anular'),
    path('api/facturas/', facturas_view, name='facturas'),
    path('api/facturas/<int:factura_id>/', factura_detail_view, name='factura-detail'),
    path('api/facturas/<int:factura_id>/abonos/', factura_abono_view, name='factura-abono'),
    path('api/facturas/<int:factura_id>/anular/', factura_anular_view, name='factura-anular'),
    path('api/facturas/<int:factura_id>/reimprimir/', factura_reimprimir_view, name='factura-reimprimir'),
    path('api/notas-entrega/', notas_entrega_view, name='notas-entrega'),
    path('api/notas-entrega/<int:nota_id>/', nota_entrega_detail_view, name='nota-entrega-detail'),
    path('api/notas-entrega/<int:nota_id>/abonos/<int:pago_id>/anular/', nota_entrega_abono_anular_view, name='nota-entrega-abono-anular'),
    path('api/notas-entrega/<int:nota_id>/abonos/', nota_entrega_abono_view, name='nota-entrega-abono'),
    path('api/notas-entrega/<int:nota_id>/reimprimir/', nota_entrega_reimprimir_view, name='nota-entrega-reimprimir'),
    path('api/notas-entrega/<int:nota_id>/abonos/<int:pago_id>/reimprimir/', nota_entrega_cobro_reimprimir_view, name='nota-entrega-cobro-reimprimir'),
    path('api/cuentas-por-cobrar/', cuentas_por_cobrar_view, name='cuentas-por-cobrar'),
    path('api/cuentas-por-cobrar/manuales/', cuentas_manuales_view, {'direccion': 'cobrar'}, name='cuentas-manuales-por-cobrar'),
    path('api/cuentas-por-cobrar/manuales/<int:cuenta_id>/anular/', cuenta_manual_anular_view, {'direccion': 'cobrar'}, name='cuenta-manual-cobrar-anular'),
    path('api/cuentas-por-cobrar/manuales/<int:cuenta_id>/abonos/<int:movimiento_id>/anular/', cuenta_manual_anular_view, {'direccion': 'cobrar'}, name='cuenta-manual-cobrar-abono-anular'),
    path('api/cuentas-por-cobrar/manuales/<int:cuenta_id>/abonos/', cuenta_manual_abono_view, name='cuenta-manual-abono'),
    path('api/devoluciones/', devolucion_crear_view, name='devolucion-crear'),
    path('api/notas-credito/', notas_credito_view, name='notas-credito'),
    path('api/notas-credito/<int:nota_credito_id>/', nota_credito_detail_view, name='nota-credito-detail'),
    path('api/auth/login/', LoginView.as_view(), name='login'),
    path('api/auth/status/', SessionStatusView.as_view(), name='session-status'),
    path('api/auth/logout/', LogoutView.as_view(), name='logout'),
]

if FRONTEND_DIST_DIR.exists():
    urlpatterns.append(re_path(r'^(?P<path>.*)$', serve_frontend))

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
