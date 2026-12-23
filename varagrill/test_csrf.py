from django.conf import settings
from django.http import JsonResponse
from django.test import Client, SimpleTestCase, override_settings
from django.urls import path
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def vista_protegida(request):
    return JsonResponse({'ok': True})


urlpatterns = [
    path('api/prueba-csrf/', vista_protegida),
    path('admin/prueba-csrf/', vista_protegida),
]


@override_settings(ROOT_URLCONF=__name__, MIDDLEWARE=['django.middleware.csrf.CsrfViewMiddleware'], ALLOWED_HOSTS=['testserver', 'varagrilladmin.com', '127.0.0.1'])
class CsrfServidorTests(SimpleTestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_dominios_publicos_son_confiables_sin_comodines(self):
        self.assertIn('https://varagrilladmin.com', settings.CSRF_TRUSTED_ORIGINS)
        self.assertIn('https://www.varagrilladmin.com', settings.CSRF_TRUSTED_ORIGINS)
        self.assertNotIn('*', settings.CSRF_TRUSTED_ORIGINS)

    def token(self, **headers):
        self.client.get('/api/prueba-csrf/', **headers)
        return self.client.cookies['csrftoken'].value

    def test_https_publico_pasa_con_cookie_y_token_aunque_proxy_informe_http(self):
        token = self.token(HTTP_HOST='varagrilladmin.com')
        response = self.client.post('/api/prueba-csrf/', {}, HTTP_HOST='varagrilladmin.com',
                                    HTTP_ORIGIN='https://varagrilladmin.com', HTTP_X_FORWARDED_PROTO='http',
                                    HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)

    def test_proxy_local_acepta_origen_del_frontend_con_token(self):
        token = self.token(HTTP_HOST='127.0.0.1:8010')
        response = self.client.post('/api/prueba-csrf/', {}, HTTP_HOST='127.0.0.1:8010',
                                    HTTP_ORIGIN='http://127.0.0.1:3000', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)

    def test_origen_ajeno_o_token_ausente_siguen_bloqueados_con_json(self):
        token = self.token()
        for headers in ({'HTTP_ORIGIN': 'https://sitio-ajeno.example', 'HTTP_X_CSRFTOKEN': token},
                        {'HTTP_ORIGIN': 'https://varagrilladmin.com'}):
            response = self.client.post('/api/prueba-csrf/', {}, **headers)
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()['code'], 'csrf_failed')
            self.assertIn('CSRF', response.json()['message'])

    def test_admin_conserva_pagina_html_de_rechazo(self):
        response = self.client.post('/admin/prueba-csrf/', {})
        self.assertEqual(response.status_code, 403)
        self.assertTrue(response['Content-Type'].startswith('text/html'))
