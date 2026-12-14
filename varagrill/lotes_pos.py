"""
Lotes de punto de venta (POS): el dinero cobrado por punto de venta (debito/
credito) no suma al saldo de la cuenta el dia del cobro. Los cobros se agrupan en
lotes —como el cierre de lote de la maquina fisica— y el saldo sube cuando el
personal revisa el punto/banco y, si el lote cayo, toca "Acreditar".

Sin parametros: no hay hora de corte, dias de abono, comisiones, retenciones ni
calendario de feriados. Acreditar suma el monto que el sistema registro (USD y Bs
con la tasa congelada de cada cobro), tal cual, con fecha de abono = hoy.

  abierto  -> recibe cada cobro POS del metodo (hay UNO por metodo)
  cerrado  -> la cajera cerro el lote (o se autoclausuro al cerrar la caja)
  acreditado -> un clic: suma al saldo de la cuenta
  anulado  -> descartado con motivo

Contabilidad LIGERA: la cuenta transitoria "POS por cobrar" es un saldo CALCULADO
(reportes.pos_por_cobrar_transitorio) — lotes abierto/cerrado. TODO FASE 7: el
motor de partida doble (asiento de acreditacion Banco / POS por cobrar).

Todo cambio de estado corre en transaction.atomic con select_for_update y es
idempotente: repetir una accion sobre un lote que ya la tiene aplicada se rechaza,
nunca duplica montos.
"""
import json
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import VGCorreccionMetodoPago, VGCorrelativoFiscal, VGIngresoExtra, VGLotePOS, VGPago, VGTrasladoLotePOS

SEIS_DECIMALES = Decimal('0.000001')
CENTIMOS = Decimal('0.01')

ESTADOS_NO_ACREDITADOS = ('abierto', 'cerrado')
SERIE_LOTE_POS = 'LOTE_POS'


class LoteError(Exception):
    """Regla de negocio incumplida al operar un lote; el mensaje es apto para mostrar al usuario."""


# ---------------------------------------------------------------------------
# Montos de un lote
# ---------------------------------------------------------------------------
def _tasa_para_fecha(fecha):
    from .reportes import tasa_para_fecha  # import tardio: reportes importa este modulo
    return tasa_para_fecha(fecha)


def _tasa_de_pago(pago):
    """Tasa con la que se cobro ese pago (la propia, la de su documento, o la del dia)."""
    return (
        pago.tasa_cambio_referencia
        or (pago.nota_entrega.tasa_cambio_referencia if pago.nota_entrega_id else None)
        or (pago.factura.tasa_cambio_referencia if pago.factura_id else None)
        or _tasa_para_fecha(timezone.localtime(pago.fecha_pago).date())
    )


def monto_bs_pago(pago):
    if pago.monto_bs_original is not None:
        return pago.monto_bs_original
    tasa = _tasa_de_pago(pago)
    return (pago.monto * tasa).quantize(CENTIMOS) if tasa else None


def _pagos_vigentes(lote):
    return lote.pagos.filter(estado='completado').select_related('nota_entrega', 'factura')


def _ingresos_extra_vigentes(lote):
    return lote.ingresos_extra.filter(tipo__in=('propina', 'pago_extra')).select_related('nota_entrega')


def _tasa_de_ingreso_extra(ingreso):
    return ingreso.tasa_cambio_referencia or _tasa_para_fecha(timezone.localtime(ingreso.fecha_creacion).date())


def monto_bs_ingreso_extra(ingreso):
    tasa = _tasa_de_ingreso_extra(ingreso)
    return (ingreso.monto * tasa).quantize(CENTIMOS) if tasa else None


def recalcular_lote(lote, forzar=False):
    """
    Vuelve a sumar los cobros e ingresos extra vigentes de un lote ABIERTO. Un
    lote ya cerrado queda congelado salvo que una accion administrativa lo fuerce.
    """
    if lote.estado != 'abierto' and not forzar:
        return lote
    bruto_usd = Decimal('0')
    bruto_bs = Decimal('0')
    for pago in _pagos_vigentes(lote):
        bruto_usd += pago.monto
        bruto_bs += monto_bs_pago(pago) or Decimal('0')
    for ingreso in _ingresos_extra_vigentes(lote):
        bruto_usd += ingreso.monto
        bruto_bs += monto_bs_ingreso_extra(ingreso) or Decimal('0')
    lote.monto_bruto_usd = bruto_usd.quantize(SEIS_DECIMALES)
    lote.monto_bruto_sistema_bs = bruto_bs
    lote.save(update_fields=['monto_bruto_usd', 'monto_bruto_sistema_bs', 'fecha_actualizacion'])
    return lote


# ---------------------------------------------------------------------------
# Lote abierto y asignacion de cobros
# ---------------------------------------------------------------------------
def obtener_o_crear_lote_abierto(metodo, usuario=None):
    """
    El lote 'abierto' del metodo (hay UNO por metodo — constraint
    un_lote_abierto_por_metodo), creandolo si no existe. Dos cajeros cobrando
    a la vez pueden intentar crearlo juntos: el segundo choca con la constraint
    y simplemente recoge el que gano.
    """
    for _ in range(3):
        with transaction.atomic():
            lote = (
                VGLotePOS.objects.select_for_update().select_related('metodo_pago')
                .filter(metodo_pago=metodo, estado='abierto').first()
            )
            if lote is not None:
                return lote
            try:
                with transaction.atomic():
                    return VGLotePOS.objects.create(
                        numero=VGCorrelativoFiscal.siguiente(SERIE_LOTE_POS),
                        metodo_pago=metodo,
                        cuenta_bancaria=metodo.cuenta_bancaria,
                        fecha_operacion=timezone.localdate(),
                        moneda=metodo.moneda,
                        creado_por=usuario,
                        actualizado_por=usuario,
                    )
            except IntegrityError:
                continue
    raise LoteError('No se pudo abrir el lote POS; intenta de nuevo.')


def asignar_pago_a_lote(pago, usuario=None):
    """
    Si el metodo del pago es punto de venta, lo mete al lote abierto del metodo
    (creandolo si hace falta) y deja el lote al dia. No hace nada con metodos
    que no son POS. Se llama justo despues de crear el VGPago.
    """
    metodo = pago.metodo_pago
    if not metodo.es_punto_venta:
        return None
    with transaction.atomic():
        lote = obtener_o_crear_lote_abierto(metodo, usuario)
        pago.lote_pos = lote
        pago.save(update_fields=['lote_pos'])
        recalcular_lote(lote)
    return lote


def asignar_ingreso_extra_a_lote(ingreso, usuario=None):
    """Asigna propinas y pagos extra de métodos POS al lote abierto del método."""
    if ingreso.tipo not in ('propina', 'pago_extra') or not ingreso.metodo_pago.es_punto_venta:
        return None
    with transaction.atomic():
        lote = obtener_o_crear_lote_abierto(ingreso.metodo_pago, usuario)
        ingreso.lote_pos = lote
        ingreso.save(update_fields=['lote_pos'])
        recalcular_lote(lote)
    return lote


def ajustar_lote_por_anulacion(pago, usuario, autorizador):
    if not pago.lote_pos_id:
        return
    lote = VGLotePOS.objects.select_for_update().get(pk=pago.lote_pos_id)
    if lote.estado not in ('abierto', 'cerrado', 'acreditado'):
        return

    monto_bs = monto_bs_pago(pago)
    campos = ['notas', 'actualizado_por', 'fecha_actualizacion']
    if lote.estado == 'abierto':
        recalcular_lote(lote)
    else:
        lote.monto_bruto_usd -= pago.monto
        lote.monto_bruto_sistema_bs -= monto_bs or Decimal('0')
        campos += ['monto_bruto_usd', 'monto_bruto_sistema_bs']
        if lote.estado == 'cerrado' and not _pagos_vigentes(lote).exists() and not _ingresos_extra_vigentes(lote).exists():
            lote.estado = 'anulado'
            campos.append('estado')

    importe = f' / Bs {monto_bs:.2f}' if monto_bs is not None else ''
    _anotar(lote, f'[{_sello()}] Cobro #{pago.pk} anulado por {_etiqueta_usuario(usuario)} '
                 f'con autorización de {_etiqueta_usuario(autorizador)}: ${pago.monto}{importe}.')
    lote.actualizado_por = usuario
    lote.save(update_fields=campos)


def validar_cambio_metodo_pago(pago):
    """
    Mensaje de error si el cobro NO puede cambiar de cuenta porque ya forma parte
    de un lote POS cerrado/acreditado; None si se puede. Un lote ABIERTO si admite el cambio.
    """
    if pago.lote_pos_id:
        lote = VGLotePOS.objects.get(pk=pago.lote_pos_id)
        if lote.estado != 'abierto':
            return (
                f'Este cobro ya esta en el lote POS #{lote.numero} ({lote.get_estado_display().lower()}); '
                'un administrador debe sacarlo con "Mover cobro" en Lotes de punto de venta (detalle del lote).'
            )
    return None


def aplicar_cambio_metodo_pago(pago, usuario=None):
    """Despues de cambiar pago.metodo_pago: lo saca del lote abierto anterior y lo asigna al del metodo nuevo si es POS."""
    with transaction.atomic():
        if pago.lote_pos_id:
            lote_anterior = VGLotePOS.objects.select_related('metodo_pago').get(pk=pago.lote_pos_id)
            pago.lote_pos = None
            pago.save(update_fields=['lote_pos'])
            recalcular_lote(lote_anterior)
        if isinstance(pago, VGIngresoExtra):
            asignar_ingreso_extra_a_lote(pago, usuario)
        else:
            asignar_pago_a_lote(pago, usuario)


# ---------------------------------------------------------------------------
# Cerrar / acreditar / reabrir / anular
# ---------------------------------------------------------------------------
def _anotar(lote, texto):
    lote.notas = (lote.notas + '\n' if lote.notas else '') + texto


def _etiqueta_usuario(usuario):
    if usuario is None:
        return 'sistema'
    return usuario.get_full_name() or usuario.username


def _sello():
    return timezone.localtime().strftime('%Y-%m-%d %H:%M')


def cerrar_lote(lote, usuario, ahora=None):
    """
    Cierre (parcial) del lote abierto: recalcula el monto desde sus cobros, lo
    congela y pasa a 'cerrado'. El siguiente cobro POS de ese metodo abre un lote
    nuevo automaticamente.
    """
    with transaction.atomic():
        lote = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=lote.pk)
        if lote.estado != 'abierto':
            raise LoteError(f'El lote #{lote.numero} ya no esta abierto.')
        if not _pagos_vigentes(lote).exists() and not _ingresos_extra_vigentes(lote).exists():
            raise LoteError(f'El lote #{lote.numero} no tiene movimientos para cerrar.')
        recalcular_lote(lote)
        lote.fecha_cierre = ahora or timezone.now()
        lote.estado = 'cerrado'
        lote.cerrado_por = usuario
        lote.actualizado_por = usuario
        lote.save(update_fields=['fecha_cierre', 'estado', 'cerrado_por', 'actualizado_por', 'fecha_actualizacion'])
        return lote


def autoclausurar_lotes_abiertos(usuario, ahora=None):
    """
    Al cerrar la caja se cierran TODOS los lotes POS que sigan abiertos. Un lote
    abierto sin movimientos vigentes no tiene nada que cerrar: se marca
    'anulado' con una nota. Devuelve los lotes que quedaron 'cerrado'.
    """
    cerrados = []
    with transaction.atomic():
        for lote in VGLotePOS.objects.select_for_update().select_related('metodo_pago').filter(estado='abierto'):
            if not _pagos_vigentes(lote).exists() and not _ingresos_extra_vigentes(lote).exists():
                lote.estado = 'anulado'
                _anotar(lote, 'Autoanulado al cerrar la caja: no tenia movimientos vigentes.')
                lote.actualizado_por = usuario
                lote.save(update_fields=['estado', 'notas', 'actualizado_por', 'fecha_actualizacion'])
                continue
            cerrados.append(cerrar_lote(lote, usuario, ahora))
    return cerrados


def acreditar_lote(lote, usuario, ahora=None):
    """
    El lote cayo en el banco: suma su monto al saldo de la cuenta (con fecha de
    abono = hoy). Solo desde 'cerrado'. Repetirlo se rechaza, asi un doble clic
    nunca suma dos veces.
    """
    with transaction.atomic():
        lote = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=lote.pk)
        if lote.estado == 'acreditado':
            raise LoteError(f'El lote #{lote.numero} ya esta acreditado.')
        if lote.estado != 'cerrado':
            raise LoteError('Solo se puede acreditar un lote cerrado: cierra el lote primero.')
        ahora = ahora or timezone.now()
        lote.estado = 'acreditado'
        lote.fecha_abono_real = timezone.localtime(ahora).date()
        lote.fecha_acreditacion = ahora
        lote.acreditado_por = usuario
        lote.actualizado_por = usuario
        lote.save(update_fields=[
            'estado', 'fecha_abono_real', 'fecha_acreditacion', 'acreditado_por',
            'actualizado_por', 'fecha_actualizacion',
        ])
        return lote


def revertir_acreditacion(lote, usuario, motivo):
    """Deshace una acreditacion hecha por error: el lote vuelve a 'cerrado' (motivo obligatorio, anotado)."""
    motivo = (motivo or '').strip()
    if not motivo:
        raise LoteError('El motivo es obligatorio.')
    with transaction.atomic():
        lote = VGLotePOS.objects.select_for_update().get(pk=lote.pk)
        if lote.estado != 'acreditado':
            raise LoteError('Solo se puede revertir un lote acreditado.')
        _anotar(lote, f'[{_sello()}] Acreditacion revertida por {_etiqueta_usuario(usuario)}: {motivo}')
        lote.estado = 'cerrado'
        lote.fecha_abono_real = None
        lote.fecha_acreditacion = None
        lote.acreditado_por = None
        lote.actualizado_por = usuario
        lote.save(update_fields=[
            'estado', 'fecha_abono_real', 'fecha_acreditacion', 'acreditado_por', 'notas',
            'actualizado_por', 'fecha_actualizacion',
        ])
        return lote


def _saldos(lote, usd=Decimal('0'), bs=Decimal('0')):
    return {
        'usd': str((lote.monto_bruto_usd + usd).quantize(SEIS_DECIMALES)),
        'bs': str((lote.monto_bruto_sistema_bs + bs).quantize(CENTIMOS)),
    }


def _resumen_traslado(registro, origen, destino):
    es_pago = isinstance(registro, VGPago)
    bs = monto_bs_pago(registro) if es_pago else monto_bs_ingreso_extra(registro)
    if bs is None:
        raise LoteError('No se pudo determinar el importe en bolívares de este movimiento.')
    usd = registro.monto
    pagos = _pagos_vigentes(origen)
    extras = _ingresos_extra_vigentes(origen)
    if es_pago:
        pagos = pagos.exclude(pk=registro.pk)
    else:
        extras = extras.exclude(pk=registro.pk)
    return {
        'tipo': 'pago' if es_pago else registro.tipo, 'registro_id': registro.pk,
        'monto_usd': str(usd), 'monto_bs': str(bs),
        'anula_origen': origen.estado == 'cerrado' and not pagos.exists() and not extras.exists(),
        'saldos': {
            'origen': {'antes': _saldos(origen), 'despues': _saldos(origen, -usd, -bs)},
            'destino': {'antes': _saldos(destino), 'despues': _saldos(destino, usd, bs)},
        },
    }


def _guardar_traslado(registro, origen, destino, usuario, motivo, resumen):
    """Se invoca dentro de la transacción, con los registros ya bloqueados."""
    registro.lote_pos = destino
    registro.save(update_fields=['lote_pos', 'metodo_pago'])
    etiqueta = 'cobro' if isinstance(registro, VGPago) else registro.get_tipo_display().lower()
    actor = _etiqueta_usuario(usuario)
    detalle = f'[{_sello()}] {actor} trasladó {etiqueta} #{registro.pk}'
    if destino:
        detalle += f' del lote #{origen.numero} al lote #{destino.numero}: {motivo}'
        _anotar(destino, detalle)
        recalcular_lote(destino, forzar=True)
        destino.actualizado_por = usuario
        destino.save(update_fields=['notas', 'actualizado_por', 'fecha_actualizacion'])
    else:
        detalle += f' a la cuenta {registro.metodo_pago.nombre} (fuera de lotes): {motivo}'
    _anotar(origen, detalle)
    recalcular_lote(origen, forzar=True)
    if origen.estado == 'cerrado' and not _pagos_vigentes(origen).exists() and not _ingresos_extra_vigentes(origen).exists():
        origen.estado = 'anulado'
        _anotar(origen, 'Anulado automáticamente al quedar sin movimientos.')
    origen.actualizado_por = usuario
    origen.save(update_fields=['estado', 'notas', 'actualizado_por', 'fecha_actualizacion'])
    if destino:
        saldos = resumen['saldos']
        if (_saldos(origen) != saldos['origen']['despues'] or _saldos(destino) != saldos['destino']['despues']
                or (origen.estado == 'anulado') != resumen['anula_origen']):
            raise LoteError('Los totales no coinciden con los movimientos. Revisa ambos lotes antes de continuar.')
        VGTrasladoLotePOS.objects.create(
            origen=origen, destino=destino, usuario=usuario, nombre_usuario=actor, motivo=motivo,
            tipo=resumen['tipo'], registro_id=registro.pk, monto_usd=registro.monto,
            monto_bs=Decimal(resumen['monto_bs']), saldos=saldos,
        )
    return origen


@transaction.atomic
def trasladar_movimiento(origen_id, destino_id, tipo, registro_id, usuario, *, confirmar=False, motivo='', version=None):
    """Previsualiza sin escrituras o confirma la misma operación, incluso entre cierres."""
    if tipo not in ('pago', 'propina', 'pago_extra'):
        raise LoteError('Tipo de movimiento inválido.')
    if confirmar and (not isinstance(motivo, str) or not motivo.strip()):
        raise LoteError('El motivo es obligatorio.')
    if origen_id == destino_id:
        raise LoteError('Elige un lote de destino distinto del origen.')
    modelo = VGPago if tipo == 'pago' else VGIngresoExtra
    registro = modelo.objects.select_for_update().filter(pk=registro_id, lote_pos_id=origen_id).first()
    if not registro or (tipo != 'pago' and registro.tipo != tipo):
        raise LoteError('El movimiento no pertenece al lote indicado. Actualiza el detalle.')
    if tipo == 'pago' and registro.estado != 'completado':
        raise LoteError('Solo se pueden trasladar cobros completados.')

    # Orden estable incluso si dos usuarios mueven en sentidos opuestos.
    ids = [origen_id] if destino_id == 'nuevo' else [origen_id, destino_id]
    lotes = {lote.pk: lote for lote in VGLotePOS.objects.select_for_update().filter(pk__in=ids).order_by('pk')}
    origen = lotes[origen_id]
    metodo = registro.metodo_pago
    if origen.estado not in ESTADOS_NO_ACREDITADOS or not metodo.es_punto_venta or origen.metodo_pago_id != metodo.pk:
        raise LoteError('El movimiento debe provenir de un lote POS abierto o cerrado del mismo punto.')
    if destino_id == 'nuevo':
        if VGLotePOS.objects.filter(metodo_pago=metodo, estado='abierto').exists():
            raise LoteError('Ya existe un lote abierto. Actualiza el detalle para elegirlo.')
        destino = VGLotePOS(metodo_pago=metodo, cuenta_bancaria=metodo.cuenta_bancaria,
                            moneda=metodo.moneda, fecha_operacion=timezone.localdate())
    else:
        destino = lotes.get(destino_id)
    if not destino or destino.estado not in ESTADOS_NO_ACREDITADOS:
        raise LoteError('El destino debe ser un lote abierto o cerrado sin acreditar.')
    if (destino.metodo_pago_id != metodo.pk or destino.cuenta_bancaria != origen.cuenta_bancaria
            or destino.moneda != origen.moneda):
        raise LoteError('Ambos lotes deben corresponder al mismo punto de venta, cuenta y moneda.')

    resumen = _resumen_traslado(registro, origen, destino)
    resumen['fecha_origen'] = origen.fecha_operacion.isoformat()
    resumen['fecha_destino'] = destino.fecha_operacion.isoformat()
    resumen['estado_destino'] = destino.get_estado_display()
    # La firma vincula la confirmación al movimiento y las dos versiones mostradas.
    datos = [usuario.pk, origen.pk, destino.pk, origen.fecha_actualizacion, destino.fecha_actualizacion,
             origen.estado, destino.estado, resumen]
    firma = salted_hmac('traslado-pos', json.dumps(datos, default=str, sort_keys=True), algorithm='sha256').hexdigest()
    if not confirmar:
        return {**resumen, 'version': firma}
    if version != firma:
        raise LoteError('La vista previa cambió. Actualízala y revisa los saldos antes de confirmar.')
    if destino_id == 'nuevo':
        destino = obtener_o_crear_lote_abierto(metodo, usuario)
        if destino.pagos.exists() or destino.ingresos_extra.exists():
            raise LoteError('Se abrió otro lote. Actualiza el detalle antes de confirmar.')
    _guardar_traslado(registro, origen, destino, usuario, motivo.strip(), resumen)
    return origen, destino


def mover_pago_de_lote(pago, usuario, motivo, metodo_destino=None):
    """
    Saca un cobro de un lote CERRADO al que no pertenece (por ejemplo, se dieron
    cuenta al final del dia): sin reabrir el lote, aunque el metodo ya tenga otro
    lote abierto. Dos destinos:

      - mismo metodo (metodo_destino vacio): pasa al lote ABIERTO actual del metodo;
      - otro metodo: cambia la cuenta del cobro (queda auditado en
        VGCorreccionMetodoPago); si el nuevo metodo es punto de venta entra a su lote
        abierto, y si no, suma al saldo de esa cuenta de una vez.

    El lote cerrado se recalcula sin ese cobro (para que vuelva a cuadrar con el
    cierre del punto) y, si se queda sin cobros, se anula. Motivo obligatorio,
    anotado en los lotes. Un lote abierto usa "cambiar cuenta" del cuadre y uno
    acreditado se revierte primero.
    """
    motivo = (motivo or '').strip()
    if not motivo:
        raise LoteError('El motivo es obligatorio.')
    with transaction.atomic():
        origen_esperado = pago.lote_pos_id
        pago = VGPago.objects.select_for_update().select_related('metodo_pago').get(pk=pago.pk)
        if pago.lote_pos_id != origen_esperado:
            raise LoteError('El cobro cambió de lote. Actualiza el detalle.')
        if not pago.lote_pos_id:
            raise LoteError('Este cobro no esta en ningun lote.')
        if pago.estado != 'completado':
            raise LoteError('Este cobro esta anulado.')
        origen = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=pago.lote_pos_id)
        if origen.estado == 'acreditado':
            raise LoteError('El lote ya esta acreditado: reviertelo primero (se vuelve a cerrar) y luego mueve el cobro.')
        if origen.estado != 'cerrado':
            raise LoteError('Solo se mueven cobros de un lote cerrado. Si el lote esta abierto, usa "cambiar cuenta" en el cuadre de caja.')

        metodo_anterior = pago.metodo_pago
        cambia_metodo = metodo_destino is not None and metodo_destino.pk != metodo_anterior.pk
        if cambia_metodo:
            if not metodo_destino.activo:
                raise LoteError('La cuenta elegida esta desactivada.')
            VGCorreccionMetodoPago.objects.create(
                tipo='pago', registro_id=pago.id, metodo_anterior=metodo_anterior, metodo_nuevo=metodo_destino,
                motivo=motivo, creado_por=usuario, actualizado_por=usuario,
            )
            pago.metodo_pago = metodo_destino

        destino = None
        if pago.metodo_pago.es_punto_venta:
            destino = obtener_o_crear_lote_abierto(pago.metodo_pago, usuario)
            if not cambia_metodo and (origen.cuenta_bancaria != destino.cuenta_bancaria or origen.moneda != destino.moneda):
                raise LoteError('Ambos lotes deben corresponder a la misma cuenta y moneda.')
        resumen = _resumen_traslado(pago, origen, destino) if destino else None
        return _guardar_traslado(pago, origen, destino, usuario, motivo, resumen)


def agregar_ingreso_extra_a_lote(ingreso, lote_destino, usuario, motivo, nota_entrega=None):
    """Añade un ingreso extra sin lote a uno no anulado, dejando auditoría."""
    motivo = (motivo or '').strip()
    if not motivo:
        raise LoteError('El motivo es obligatorio.')
    if ingreso.tipo not in ('propina', 'pago_extra'):
        raise LoteError('Solo se pueden agregar propinas o pagos extra a un lote POS.')

    with transaction.atomic():
        ingreso = VGIngresoExtra.objects.select_for_update().get(pk=ingreso.pk)
        destino = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=lote_destino.pk)
        if ingreso.lote_pos_id:
            raise LoteError('Este ingreso ya pertenece a un lote POS.')
        if ingreso.tipo == 'pago_extra':
            if nota_entrega is not None and ingreso.nota_entrega_id not in (None, nota_entrega.pk):
                raise LoteError('El excedente ya está vinculado a otra nota de entrega.')
            if nota_entrega is None and not ingreso.nota_entrega_id:
                raise LoteError('El excedente debe estar vinculado a una nota de entrega.')
        if not ingreso.metodo_pago.es_punto_venta or ingreso.metodo_pago_id != destino.metodo_pago_id:
            raise LoteError('El ingreso y el lote deben pertenecer al mismo método de punto de venta.')
        if destino.estado not in ('abierto', 'cerrado', 'acreditado'):
            raise LoteError('No se puede agregar a un lote anulado.')
        if timezone.localtime(ingreso.fecha_creacion).date() != destino.fecha_operacion:
            raise LoteError('El ingreso no corresponde a la fecha de operación de este lote.')

        ingreso.lote_pos = destino
        update_fields = ['lote_pos']
        if nota_entrega is not None and not ingreso.nota_entrega_id:
            ingreso.nota_entrega = nota_entrega
            update_fields.append('nota_entrega')
        ingreso.save(update_fields=update_fields)
        recalcular_lote(destino, forzar=destino.estado != 'abierto')
        _anotar(
            destino,
            f'[{_sello()}] {_etiqueta_usuario(usuario)} agrego el ingreso extra #{ingreso.id}: {motivo}',
        )
        update_fields = ['notas', 'fecha_actualizacion']
        if usuario is not None:
            destino.actualizado_por = usuario
            update_fields.append('actualizado_por')
        destino.save(update_fields=update_fields)
        return destino


def reabrir_lote(lote, usuario, motivo):
    """
    Devuelve un lote 'cerrado' a 'abierto' (por ejemplo, se cerro por error). Solo
    si NO esta acreditado, con motivo obligatorio anotado, y solo si el metodo no
    tiene ya otro lote abierto (habria dos).
    """
    motivo = (motivo or '').strip()
    if not motivo:
        raise LoteError('El motivo es obligatorio.')
    with transaction.atomic():
        lote = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=lote.pk)
        if lote.estado != 'cerrado':
            raise LoteError('Solo se puede reabrir un lote cerrado que aun no se ha acreditado.')
        if VGLotePOS.objects.filter(metodo_pago=lote.metodo_pago, estado='abierto').exists():
            raise LoteError('Este metodo ya tiene un lote abierto: ciérralo antes de reabrir otro.')
        _anotar(lote, f'[{_sello()}] Reabierto por {_etiqueta_usuario(usuario)}: {motivo}')
        lote.estado = 'abierto'
        lote.fecha_cierre = None
        lote.cerrado_por = None
        lote.actualizado_por = usuario
        lote.save(update_fields=['estado', 'fecha_cierre', 'cerrado_por', 'notas', 'actualizado_por', 'fecha_actualizacion'])
        recalcular_lote(lote)
        return lote


def anular_lote(lote, usuario, motivo):
    """
    Descarta un lote que aun no se acredito (motivo obligatorio anotado). Sus
    cobros no se pierden: pasan al lote abierto actual del metodo (se crea si no
    hay), asi nunca quedan cobros POS sin lote. Un lote ABIERTO solo se puede
    anular si esta vacio.
    """
    motivo = (motivo or '').strip()
    if not motivo:
        raise LoteError('El motivo es obligatorio.')
    with transaction.atomic():
        lote = VGLotePOS.objects.select_for_update().select_related('metodo_pago').get(pk=lote.pk)
        if lote.estado not in ESTADOS_NO_ACREDITADOS:
            raise LoteError('Un lote acreditado ya no se puede anular: revierte la acreditacion primero.')
        pagos = list(lote.pagos.all())
        ingresos_extra = list(_ingresos_extra_vigentes(lote))
        if lote.estado == 'abierto' and (
            any(p.estado == 'completado' for p in pagos) or ingresos_extra
        ):
            raise LoteError('Un lote abierto con movimientos no se anula: ciérralo primero.')
        destino = None
        if (pagos or ingresos_extra) and lote.estado == 'cerrado':
            lote.estado = 'anulado'  # libera la constraint antes de resolver el lote destino
            lote.save(update_fields=['estado'])
            destino = obtener_o_crear_lote_abierto(lote.metodo_pago, usuario)
            lote.pagos.update(lote_pos=destino)
            lote.ingresos_extra.update(lote_pos=destino)
            recalcular_lote(destino)
        _anotar(lote, f'[{_sello()}] Anulado por {_etiqueta_usuario(usuario)}: {motivo}'
                + (f' (cobros movidos al lote #{destino.numero})' if destino else ''))
        lote.estado = 'anulado'
        lote.actualizado_por = usuario
        lote.save(update_fields=['estado', 'notas', 'actualizado_por', 'fecha_actualizacion'])
        return lote


# ---------------------------------------------------------------------------
# Backfill historico
# ---------------------------------------------------------------------------
def backfill_historico_metodo(metodo, usuario=None):
    """
    Cuando un metodo se marca como POS, sus cobros e ingresos extra anteriores (sin lote) se agrupan
    en un VGLotePOS por dia para NO alterar los saldos que el usuario ya conoce:
    los dias que ya pasaron quedan 'acreditado' (abono = ese mismo dia, el saldo no
    cambia ni un centimo) y los de hoy entran al lote abierto actual. Idempotente:
    solo toca cobros sin lote. Devuelve cuantos lotes historicos creo.
    """
    hoy = timezone.localdate()
    operaciones_por_dia = {}
    for pago in (
        VGPago.objects.filter(metodo_pago=metodo, estado='completado', lote_pos__isnull=True)
        .select_related('nota_entrega', 'factura').order_by('fecha_pago')
    ):
        operaciones_por_dia.setdefault(timezone.localtime(pago.fecha_pago).date(), {'pagos': [], 'ingresos': []})['pagos'].append(pago)
    for ingreso in (
        VGIngresoExtra.objects.filter(
            metodo_pago=metodo, tipo__in=('propina', 'pago_extra'), lote_pos__isnull=True,
        ).order_by('fecha_creacion')
    ):
        operaciones_por_dia.setdefault(timezone.localtime(ingreso.fecha_creacion).date(), {'pagos': [], 'ingresos': []})['ingresos'].append(ingreso)

    creados = 0
    with transaction.atomic():
        for dia, operaciones in sorted(operaciones_por_dia.items()):
            pagos = operaciones['pagos']
            ingresos = operaciones['ingresos']
            if dia >= hoy:
                for pago in pagos:
                    asignar_pago_a_lote(pago, usuario)
                for ingreso in ingresos:
                    asignar_ingreso_extra_a_lote(ingreso, usuario)
                continue
            bruto_usd = sum((p.monto for p in pagos), Decimal('0')) + sum((i.monto for i in ingresos), Decimal('0'))
            bruto_usd = bruto_usd.quantize(SEIS_DECIMALES)
            bruto_bs = Decimal('0')
            for pago in pagos:
                bruto_bs += monto_bs_pago(pago) or Decimal('0')
            for ingreso in ingresos:
                tasa = _tasa_de_ingreso_extra(ingreso)
                if tasa:
                    bruto_bs += (ingreso.monto * tasa).quantize(CENTIMOS)
            lote = VGLotePOS.objects.create(
                numero=VGCorrelativoFiscal.siguiente(SERIE_LOTE_POS),
                metodo_pago=metodo, cuenta_bancaria=metodo.cuenta_bancaria, fecha_operacion=dia,
                fecha_cierre=max(
                    [p.fecha_pago for p in pagos] + [i.fecha_creacion for i in ingresos]
                ), estado='acreditado', moneda=metodo.moneda,
                monto_bruto_usd=bruto_usd, monto_bruto_sistema_bs=bruto_bs,
                fecha_abono_real=dia,
                fecha_acreditacion=max([p.fecha_pago for p in pagos] + [i.fecha_creacion for i in ingresos]),
                notas='Lote generado automaticamente a partir del historico al activar el metodo como punto de venta.',
                creado_por=usuario, actualizado_por=usuario,
            )
            VGPago.objects.filter(pk__in=[p.pk for p in pagos]).update(lote_pos=lote)
            VGIngresoExtra.objects.filter(pk__in=[i.pk for i in ingresos]).update(lote_pos=lote)
            creados += 1
    return creados
