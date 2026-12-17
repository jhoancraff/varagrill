"""Resumen operativo de solo lectura. Todas las fechas pertenecen al negocio."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncHour
from django.utils import timezone

from .alertas_stock import consulta_en_minimo
from .api_views import MESA_ABIERTA_ORDER_STATES
from .auth_helpers import _auth_response, _is_admin_user
from .models import VGDetallePedido, VGMesa, VGNotaEntrega, VGPago
from .stock_minimo_views import _serialize as serializar_alerta


def _inicio(dia):
    return timezone.make_aware(datetime.combine(dia, time.min))


def _ventas(desde, hasta, horas):
    # Igual que resumen_ventas_rango: total ya descontado, sin volver a restar
    # notas de crédito. Nunca sumar documentos luego del JOIN con pedidos.
    notas = VGNotaEntrega.objects.filter(
        fecha_emision__gte=_inicio(desde), fecha_emision__lt=_inicio(hasta + timedelta(days=1)),
    )
    agrupar = TruncHour if horas else TruncDate
    grupos = notas.order_by().values(bloque=agrupar('fecha_emision'))
    totales = grupos.annotate(ventas=Sum('total'), tickets=Count('pk'))
    pedidos = grupos.annotate(n=Count('pedidos', distinct=True))
    cantidades = {fila['bloque']: fila['n'] for fila in pedidos}
    serie = {fila['bloque']: fila for fila in totales}
    vendido = sum((fila['ventas'] for fila in serie.values()), Decimal(0))
    tickets = sum(fila['tickets'] for fila in serie.values())
    puntos = []
    for i in range(24 if horas else (hasta - desde).days + 1):
        clave = _inicio(desde) + timedelta(hours=i) if horas else desde + timedelta(days=i)
        fila = serie.get(clave, {})
        puntos.append({
            'etiqueta': clave.strftime('%H:%M' if horas else '%d/%m'),
            'ventas': fila.get('ventas', 0), 'pedidos': cantidades.get(clave, 0),
            'promedio': fila['ventas'] / fila['tickets'] if fila else 0,
        })
    return {
        'ventas': vendido, 'tickets': tickets, 'promedio': vendido / tickets if tickets else 0,
        'pedidos': notas.aggregate(n=Count('pedidos', distinct=True))['n'], 'serie': puntos,
    }


def _pagos(inicio, fin):
    # VGPago.monto ya está registrado en USD. No reconvertir con la tasa de hoy.
    filas = (VGPago.objects.filter(estado='completado', fecha_pago__gte=inicio, fecha_pago__lt=fin)
             .values('metodo_pago_id', nombre=F('metodo_pago__nombre'))
             .annotate(monto=Sum('monto')).order_by('-monto', 'nombre'))
    recibidos, financiados = [], []
    for fila in filas:
        # El catálogo de métodos es configurable, sin campo de financiamiento.
        destino = financiados if 'cashea' in fila['nombre'].casefold() else recibidos
        destino.append(fila)
    return {'recibidos': recibidos, 'financiados': financiados}


def _productos(inicio, fin):
    # Movimiento de productos usa pedidos pagados por creación. Comparar
    # porciones, no sumar kilos con unidades. Informar además el peso real.
    return list(VGDetallePedido.objects.filter(
        pedido__estado='pagado', pedido__fecha_creacion__gte=inicio, pedido__fecha_creacion__lt=fin,
        producto__isnull=False,
    ).values('producto_id', nombre=F('producto__nombre'), por_peso=F('producto__venta_por_peso'))
        .annotate(porciones=Sum('cantidad'), gramos=Sum(F('peso_gramos') * F('cantidad')))
        .order_by('-porciones', 'nombre', 'producto_id')[:5])


def resumen_inicio(periodo, ahora):
    hoy = ahora.date()
    hasta = hoy - timedelta(days=1) if periodo == 'ayer' else hoy
    dias = {'hoy': 1, 'ayer': 1, '7d': 7, '30d': 30, 'mes': hoy.day}[periodo]
    desde = hasta - timedelta(days=dias - 1)
    horas = periodo in ('hoy', 'ayer')
    salto = timedelta(days=7 if horas else dias)
    actual = _ventas(desde, hasta, horas)
    anterior = _ventas(desde - salto, hasta - salto, horas)
    if periodo == 'hoy':
        actual['serie'] = actual['serie'][:ahora.hour + 1]
    inicio, fin = _inicio(desde), _inicio(hasta + timedelta(days=1))
    mesas = VGMesa.objects.aggregate(
        total=Count('pk', distinct=True),
        ocupadas=Count('pk', distinct=True, filter=Q(
            pedidos__estado__in=MESA_ABIERTA_ORDER_STATES,
            pedidos__fecha_creacion__gte=_inicio(hoy),
            pedidos__fecha_creacion__lt=_inicio(hoy + timedelta(days=1)),
        )),
    )
    alertas = consulta_en_minimo()
    return {
        'actualizado': ahora, 'desde': desde, 'hasta': hasta, 'horas': horas,
        'comparacion_desde': desde - salto, 'comparacion_hasta': hasta - salto,
        'actual': actual, 'anterior': anterior, 'mesas': mesas,
        'pagos': _pagos(inicio, fin), 'productos': _productos(inicio, fin),
        'total_alertas': alertas.count(),
        'alertas': [serializar_alerta(fila) for fila in alertas.order_by('stock_actual', 'nombre', 'id')[:5]],
    }


def dashboard_view(request):
    if not _is_admin_user(request.user):
        return _auth_response({'ok': False, 'message': 'Acceso restringido.'}, status=403)
    if request.method != 'GET':
        return _auth_response({'ok': False, 'message': 'Método no permitido.'}, status=405)
    periodo = request.GET.get('periodo', 'hoy')
    if periodo not in ('hoy', 'ayer', '7d', '30d', 'mes'):
        return _auth_response({'ok': False, 'message': 'Período inválido.'}, status=400)
    return _auth_response({'ok': True, **resumen_inicio(periodo, timezone.localtime())})
