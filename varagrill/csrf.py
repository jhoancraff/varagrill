"""Respuestas de sesión legibles para React, manteniendo la protección CSRF."""
from django.views.csrf import csrf_failure

from .auth_helpers import _auth_response


def csrf_failure_view(request, reason=''):
    if request.path.startswith('/api/'):
        return _auth_response({
            'ok': False,
            'code': 'csrf_failed',
            'message': (
                'La protección de sesión (CSRF) rechazó la solicitud. Recarga la página '
                'e inténtalo de nuevo. Si continúa, revisa el origen HTTPS y la configuración '
                'CSRF del servidor.'
            ),
        }, status=403)
    return csrf_failure(request, reason=reason)
