from decimal import Decimal
import datetime
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from mantenedor.models import CalificacionTributaria, Corredora, LogAuditoria, PerfilUsuario
from services.calculo_factores import (
    calcular_factores_desde_montos,
    sanear_texto_formula,
    validar_secuencia,
)
from services.carga_masiva_csv import procesar_csv_calificaciones

User = get_user_model()


def _configurar_perfil(user, rol, corredora):
    perfil = getattr(user, "perfil", None)
    if perfil is None:
        campo_fk = next(
            (f.name for f in PerfilUsuario._meta.get_fields() if getattr(f, "related_model", None) == User),
            "usuario",
        )
        perfil = PerfilUsuario.objects.create(**{campo_fk: user, "rol": rol, "corredora": corredora})
    else:
        perfil.rol = rol
        perfil.corredora = corredora
        perfil.save()
    return perfil


class CalculoYSeguridadTests(TestCase):
    def test_calculo_hdu_ocho_decimales(self):
        montos = {f"c{i}": "0" for i in range(8, 38)}
        montos.update({
            "c8": "192770580",
            "c9": "64161878",
            "c11": "111812860",
            "c25": "71298705",
            "c30": "15837333",
        })
        factores = calcular_factores_desde_montos(montos)
        self.assertEqual(factores["f8"], Decimal("0.52277431"))
        self.assertEqual(factores["f9"], Decimal("0.17400052"))
        self.assertEqual(factores["f11"], Decimal("0.30322517"))
        self.assertEqual(factores["f25"], Decimal("0.19335488"))
        self.assertEqual(factores["f30"], Decimal("0.04294924"))

    def test_rechaza_divisor_cero_y_secuencia_invalida(self):
        with self.assertRaises(ValueError):
            calcular_factores_desde_montos({f"c{i}": "0" for i in range(8, 38)})
        with self.assertRaises(ValueError):
            validar_secuencia("10000")
        self.assertEqual(validar_secuencia("10001"), 10001)

    def test_sanea_formulas_peligrosas(self):
        self.assertEqual(sanear_texto_formula("=CMD('/c calc')"), "'=CMD('/c calc')")
        self.assertEqual(sanear_texto_formula("+1+1"), "'+1+1")
        self.assertEqual(sanear_texto_formula("-10"), "'-10")
        self.assertEqual(sanear_texto_formula("@SUM(A1)"), "'@SUM(A1)")


class FlujoMantenedorYAuditoriaTests(TestCase):
    def setUp(self):
        self.corr_a = Corredora.objects.create(codigo="CORR-A", nombre="Corredora A")
        self.corr_b = Corredora.objects.create(codigo="CORR-B", nombre="Corredora B")

        self.user_a = User.objects.create_user(username="corredor_a", password="ClavePrueba123")
        _configurar_perfil(self.user_a, "CORREDOR", self.corr_a)

        self.user_b = User.objects.create_user(username="corredor_b", password="ClavePrueba123")
        _configurar_perfil(self.user_b, "CORREDOR", self.corr_b)

        self.admin = User.objects.create_user(username="admin_nuam", password="ClavePrueba123", is_staff=True)
        _configurar_perfil(self.admin, "ADMIN", None)

        CalificacionTributaria.objects.create(
            corredora=None,
            ejercicio=2025,
            mercado="ACN",
            instrumento="BOLSA-1",
            fecha_pago=datetime.date(2025, 5, 15),
            secuencia=10005,
            numero_dividendo=1,
            valor_historico=Decimal("100.00"),
            descripcion="Evento bolsa",
            origen="BOLSA",
            activo=True,
        )

        self.cal_a = CalificacionTributaria.objects.create(
            corredora=self.corr_a,
            ejercicio=2025,
            mercado="CFI",
            instrumento="EMPRESA-A",
            fecha_pago=datetime.date(2025, 5, 15),
            secuencia=10001,
            numero_dividendo=1,
            valor_historico=Decimal("500.00"),
            descripcion="Evento corr A",
            origen="MANUAL",
            activo=True,
        )

    def test_aislamiento_entre_corredoras_y_acceso_auditoria(self):
        self.client.login(username="corredor_b", password="ClavePrueba123")
        resp_panel = self.client.get(reverse("panel"))
        self.assertContains(resp_panel, "BOLSA-1")
        self.assertNotContains(resp_panel, "EMPRESA-A")

        resp_audit_denegada = self.client.get(reverse("auditoria"))
        self.assertEqual(resp_audit_denegada.status_code, 403)

        self.client.login(username="admin_nuam", password="ClavePrueba123")
        resp_audit_ok = self.client.get(reverse("auditoria"))
        self.assertEqual(resp_audit_ok.status_code, 200)

    def test_acceso_directo_a_calificacion_de_otra_corredora_denegado(self):
        self.client.force_login(self.user_b)

        self.assertEqual(
            self.client.get(reverse("editar_calificacion", args=[self.cal_a.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("eliminar_calificacion", args=[self.cal_a.pk])).status_code,
            403,
        )
        self.cal_a.refresh_from_db()
        self.assertTrue(self.cal_a.activo)

    def test_registros_bolsa_son_solo_lectura_incluso_para_admin(self):
        cal_bolsa = CalificacionTributaria.objects.get(corredora__isnull=True)
        self.client.force_login(self.admin)

        self.assertEqual(
            self.client.get(reverse("editar_calificacion", args=[cal_bolsa.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("eliminar_calificacion", args=[cal_bolsa.pk])).status_code,
            403,
        )
        cal_bolsa.refresh_from_db()
        self.assertTrue(cal_bolsa.activo)

    def test_rol_desconocido_no_accede_a_datos_ni_escrituras(self):
        perfil = self.user_a.perfil
        perfil.rol = "SUPERVISOR"
        perfil.save()
        self.client.force_login(self.user_a)

        resp_panel = self.client.get(reverse("panel"))
        self.assertNotContains(resp_panel, "EMPRESA-A")
        self.assertNotContains(resp_panel, "BOLSA-1")
        self.assertEqual(
            self.client.get(reverse("editar_calificacion", args=[self.cal_a.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("eliminar_calificacion", args=[self.cal_a.pk])).status_code,
            403,
        )
        self.assertEqual(self.client.get(reverse("ingreso_paso1")).status_code, 403)
        self.assertEqual(self.client.get(reverse("carga_masiva")).status_code, 403)

    def test_login_con_error_generico_y_logout_bloquea_rutas_protegidas(self):
        self.user_a.set_password("safe-test-password")
        self.user_a.save()

        resp_incorrecta = self.client.post(reverse("login"), {
            "username": "corredor_a",
            "password": "incorrecta",
        })
        self.assertEqual(resp_incorrecta.status_code, 200)
        self.assertContains(resp_incorrecta, "Usuario o contraseña incorrectos.")
        self.assertNotIn("_auth_user_id", self.client.session)

        self.user_a.is_active = False
        self.user_a.save()
        resp_inactiva = self.client.post(reverse("login"), {
            "username": "corredor_a",
            "password": "safe-test-password",
        })
        self.assertEqual(resp_inactiva.status_code, 200)
        self.assertContains(resp_inactiva, "Usuario o contraseña incorrectos.")
        self.assertNotIn("_auth_user_id", self.client.session)

        self.user_a.is_active = True
        self.user_a.save()
        resp_correcta = self.client.post(reverse("login"), {
            "username": "corredor_a",
            "password": "safe-test-password",
        })
        self.assertRedirects(resp_correcta, reverse("panel"))
        self.assertIn("_auth_user_id", self.client.session)

        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)
        resp_protegida = self.client.get(reverse("panel"))
        self.assertRedirects(resp_protegida, f"{reverse('login')}?next={reverse('panel')}")

    def test_ingreso_3_pasos_edicion_y_eliminacion_logica(self):
        self.client.login(username="corredor_a", password="ClavePrueba123")

        resp1 = self.client.post(reverse("ingreso_paso1"), {
            "mercado": "ACN",
            "instrumento": "COPEC",
            "ejercicio": "2025",
            "fecha_pago": "2025-05-20",
            "secuencia": "10002",
            "numero_dividendo": "2",
            "valor_historico": "250.00",
            "descripcion": "Dividendo prueba",
        })
        self.assertRedirects(resp1, reverse("ingreso_paso2"))

        payload_p2 = {"modo": "MONTOS", "c8": "100", "c9": "300"}
        for i in range(10, 38):
            payload_p2[f"c{i}"] = "0"
        resp2 = self.client.post(reverse("ingreso_paso2"), payload_p2)
        self.assertRedirects(resp2, reverse("ingreso_paso3"))

        resp3 = self.client.post(reverse("ingreso_paso3"), {})
        self.assertRedirects(resp3, reverse("panel"))

        creado = CalificacionTributaria.objects.get(instrumento="COPEC", secuencia=10002)
        self.assertEqual(creado.f8, Decimal("0.25000000"))
        self.assertEqual(creado.f9, Decimal("0.75000000"))
        self.assertTrue(LogAuditoria.objects.filter(accion="CREAR", registro_id=creado.id).exists())

        resp_edit = self.client.post(reverse("editar_calificacion", args=[creado.pk]), {
            "modo": "FACTORES",
            "valor_historico": "300.00",
            "descripcion": "Dividendo editado",
            "c8": "0.25000000",
            "c9": "0.75000000",
        })
        self.assertRedirects(resp_edit, reverse("panel"))
        creado.refresh_from_db()
        self.assertEqual(creado.descripcion, "Dividendo editado")
        self.assertTrue(LogAuditoria.objects.filter(accion="MODIFICAR", registro_id=creado.id).exists())

        resp_del = self.client.post(reverse("eliminar_calificacion", args=[creado.pk]))
        self.assertRedirects(resp_del, reverse("panel"))
        creado.refresh_from_db()
        self.assertFalse(creado.activo)
        self.assertTrue(LogAuditoria.objects.filter(accion="ELIMINAR", registro_id=creado.id).exists())

    def test_carga_masiva_csv_rechazo_total_y_parcial(self):
        hdr = "ejercicio,mercado,instrumento,fecha_pago,secuencia,numero_dividendo,valor_historico,descripcion," + ",".join(
            f"c{i}" for i in range(8, 38)
        )
        ok_row = "2025,ACN,ENTEL,2025-05-10,10009,1,120.00,Pago ok," + "50,50," + ",".join(["0"] * 28)
        bad_row = "2025,ACN,MALO,2025-05-10,9999,1,10.00,=CMD()," + ",".join(["0"] * 30)
        csv_bytes = (hdr + "\n" + ok_row + "\n" + bad_row + "\n").encode("utf-8")

        res_total = procesar_csv_calificaciones(csv_bytes, "MONTOS", "RECHAZO_TOTAL")
        self.assertTrue(res_total["bloqueado_por_rechazo_total"])

        res_parcial = procesar_csv_calificaciones(csv_bytes, "MONTOS", "CARGA_PARCIAL")
        self.assertFalse(res_parcial["bloqueado_por_rechazo_total"])
        self.assertEqual(len(res_parcial["filas_validas"]), 1)
        self.assertEqual(len(res_parcial["errores"]), 1)

        self.client.login(username="corredor_a", password="ClavePrueba123")
        archivo = SimpleUploadedFile("lote.csv", csv_bytes, content_type="text/csv")
        self.client.post(reverse("carga_masiva"), {
            "accion": "PREVISUALIZAR",
            "archivo_csv": archivo,
            "modo_carga": "MONTOS",
            "estrategia": "CARGA_PARCIAL",
        })
        resp_conf = self.client.post(reverse("carga_masiva"), {"accion": "CONFIRMAR_CARGA"})
        self.assertRedirects(resp_conf, reverse("panel"))
        self.assertTrue(CalificacionTributaria.objects.filter(instrumento="ENTEL", secuencia=10009, activo=True).exists())
        self.assertFalse(CalificacionTributaria.objects.filter(instrumento="MALO").exists())
        self.assertTrue(LogAuditoria.objects.filter(accion="CARGA_CSV").exists())