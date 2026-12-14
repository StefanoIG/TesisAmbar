"""Cuestionarios del docente: CRUD, propiedad, ejemplo de solo lectura, duplicado, semilla y migración."""
from sqlalchemy import create_engine, inspect, text

import cuestionarios
from base_api import ApiTestCase
from database import Base
from models import Cuestionario


class CuestionariosTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.docente = self.crear_cuenta("profe1", role="docente")
        self.otro = self.crear_cuenta("profe2", role="docente")
        self.admin = self.crear_cuenta("admin1", role="admin")
        with self.factory() as s:
            cuestionarios.seed_cuestionario_ejemplo(s)
            self.ejemplo_id = s.query(Cuestionario).filter(Cuestionario.es_ejemplo.is_(True)).one().id

    def crear(self, token, **kw):
        r = self.client.post("/docente/cuestionarios", headers=self.h(token), json=self.cuestionario_payload(**kw))
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def test_requiere_rol_docente(self):
        self.assertEqual(self.client.get("/docente/cuestionarios").status_code, 401)
        est = self.registrar("alumno")["token"]
        self.assertEqual(self.client.get("/docente/cuestionarios", headers=self.h(est)).status_code, 403)

    def test_semilla_idempotente_desde_el_banco_fijo(self):
        with self.factory() as s:
            cuestionarios.seed_cuestionario_ejemplo(s)
            cuestionarios.seed_cuestionario_ejemplo(s)
            ejemplos = s.query(Cuestionario).filter(Cuestionario.es_ejemplo.is_(True)).all()
            self.assertEqual(len(ejemplos), 1)
            self.assertEqual(ejemplos[0].titulo, "Cuestionario de ejemplo")
            self.assertEqual(len(ejemplos[0].preguntas), len(cuestionarios.PREGUNTAS_EJEMPLO))
            self.assertIsNone(ejemplos[0].docente_id)

    def test_crear_y_obtener_con_preguntas(self):
        c = self.crear(self.docente)
        self.assertEqual(c["total_preguntas"], 2)
        self.assertEqual(c["docente"], "profe1")
        self.assertFalse(c["es_ejemplo"])
        r = self.client.get(f"/docente/cuestionarios/{c['id']}", headers=self.h(self.docente))
        self.assertEqual(r.status_code, 200)
        self.assertEqual([p["enunciado"] for p in r.json()["preguntas"]], ["Pregunta 1", "Pregunta 2"])
        self.assertEqual(r.json()["preguntas"][1]["correcta_index"], 1)

    def test_validaciones_422(self):
        base = self.cuestionario_payload()
        p = base["preguntas"][0]
        casos = {
            "título": {**base, "titulo": "  "},
            "al menos una": {**base, "preguntas": []},
            "máximo 50": {**base, "preguntas": [p] * 51},
            "enunciado": {**base, "preguntas": [{**p, "enunciado": " "}]},
            "entre 2 y 4": {**base, "preguntas": [{**p, "opciones": ["solo"]}]},
            "entre 2 y 4 ": {**base, "preguntas": [{**p, "opciones": list("abcde")}]},
            "vacías": {**base, "preguntas": [{**p, "opciones": ["a", " "]}]},
            "correcta": {**base, "preguntas": [{**p, "correcta_index": 3}]},
            "correcta ": {**base, "preguntas": [{**p, "correcta_index": -1}]},
            "correcta  ": {**base, "preguntas": [{**p, "correcta_index": None}]},
        }
        for palabra, payload in casos.items():
            with self.subTest(palabra):
                r = self.client.post("/docente/cuestionarios", headers=self.h(self.docente), json=payload)
                self.assertEqual(r.status_code, 422)
                self.assertIn(palabra.strip(), r.json()["detail"].lower())
        # 50 preguntas exactas es válido
        ok = self.client.post("/docente/cuestionarios", headers=self.h(self.docente),
                              json={**base, "preguntas": [p] * 50})
        self.assertEqual(ok.status_code, 201)

    def test_listado_propios_mas_ejemplo_y_admin_ve_todo(self):
        propio = self.crear(self.docente, titulo="Propio")
        self.crear(self.otro, titulo="Ajeno")
        titulos = lambda token: {c["titulo"] for c in self.client.get("/docente/cuestionarios", headers=self.h(token)).json()}
        self.assertEqual(titulos(self.docente), {"Propio", "Cuestionario de ejemplo"})
        self.assertEqual(titulos(self.otro), {"Ajeno", "Cuestionario de ejemplo"})
        self.assertEqual(titulos(self.admin), {"Propio", "Ajeno", "Cuestionario de ejemplo"})
        self.assertEqual(self.client.get(f"/docente/cuestionarios/{propio['id']}", headers=self.h(self.otro)).status_code, 403)
        self.assertEqual(self.client.get(f"/docente/cuestionarios/{propio['id']}", headers=self.h(self.admin)).status_code, 200)
        self.assertEqual(self.client.get("/docente/cuestionarios/9999", headers=self.h(self.docente)).status_code, 404)

    def test_put_reemplaza_preguntas_solo_dueno_o_admin(self):
        c = self.crear(self.docente, n=3)
        nuevo = self.cuestionario_payload(titulo="Editado", n=1)
        self.assertEqual(self.client.put(f"/docente/cuestionarios/{c['id']}", headers=self.h(self.otro), json=nuevo).status_code, 403)
        r = self.client.put(f"/docente/cuestionarios/{c['id']}", headers=self.h(self.docente), json=nuevo)
        self.assertEqual(r.status_code, 200)
        self.assertEqual((r.json()["titulo"], r.json()["total_preguntas"]), ("Editado", 1))
        self.assertEqual(self.client.put(f"/docente/cuestionarios/{c['id']}", headers=self.h(self.docente),
                                         json={**nuevo, "preguntas": []}).status_code, 422)
        por_admin = self.client.put(f"/docente/cuestionarios/{c['id']}", headers=self.h(self.admin),
                                    json=self.cuestionario_payload(titulo="Por admin", n=2))
        self.assertEqual(por_admin.status_code, 200)
        self.assertEqual(por_admin.json()["total_preguntas"], 2)

    def test_ejemplo_es_de_solo_lectura_incluso_para_admin(self):
        url = f"/docente/cuestionarios/{self.ejemplo_id}"
        for token in (self.docente, self.admin):
            self.assertEqual(self.client.get(url, headers=self.h(token)).status_code, 200)
            self.assertEqual(self.client.put(url, headers=self.h(token), json=self.cuestionario_payload()).status_code, 403)
            self.assertEqual(self.client.delete(url, headers=self.h(token)).status_code, 403)

    def test_delete_solo_dueno_o_admin(self):
        c = self.crear(self.docente)
        url = f"/docente/cuestionarios/{c['id']}"
        self.assertEqual(self.client.delete(url, headers=self.h(self.otro)).status_code, 403)
        self.assertEqual(self.client.delete(url, headers=self.h(self.docente)).status_code, 200)
        self.assertEqual(self.client.get(url, headers=self.h(self.docente)).status_code, 404)
        otro = self.crear(self.otro)
        self.assertEqual(self.client.delete(f"/docente/cuestionarios/{otro['id']}", headers=self.h(self.admin)).status_code, 200)

    def test_duplicar_crea_copia_propia(self):
        c = self.crear(self.docente, titulo="Original")
        r = self.client.post(f"/docente/cuestionarios/{c['id']}/duplicar", headers=self.h(self.docente))
        self.assertEqual(r.status_code, 201)
        copia = r.json()
        self.assertEqual(copia["titulo"], "Copia de Original")
        self.assertNotEqual(copia["id"], c["id"])
        self.assertEqual(copia["preguntas"], c["preguntas"])
        # duplicar el ejemplo da una copia editable del que llama
        r = self.client.post(f"/docente/cuestionarios/{self.ejemplo_id}/duplicar", headers=self.h(self.otro))
        self.assertEqual(r.status_code, 201)
        self.assertFalse(r.json()["es_ejemplo"])
        self.assertEqual(r.json()["docente"], "profe2")
        self.assertEqual(
            self.client.put(f"/docente/cuestionarios/{r.json()['id']}", headers=self.h(self.otro),
                            json=self.cuestionario_payload()).status_code, 200)
        # no se puede duplicar el cuestionario privado de otro docente
        self.assertEqual(self.client.post(f"/docente/cuestionarios/{c['id']}/duplicar", headers=self.h(self.otro)).status_code, 403)


class MigracionTests(ApiTestCase):
    def test_bd_existente_se_actualiza_sin_perder_datos_y_es_idempotente(self):
        legacy = create_engine("sqlite:///:memory:")
        try:
            with legacy.begin() as c:
                c.execute(text("CREATE TABLE game_sessions (id VARCHAR PRIMARY KEY, creado_por VARCHAR NOT NULL, "
                               "estado VARCHAR, pregunta_actual_index INTEGER, creado_en DATETIME)"))
                c.execute(text("INSERT INTO game_sessions VALUES ('111111', 'admin', 'terminado', 0, '2026-01-01 00:00:00')"))
                c.execute(text("CREATE TABLE student_profiles (id INTEGER PRIMARY KEY, student_id VARCHAR, "
                               "device_key_hash VARCHAR)"))
            Base.metadata.create_all(legacy)
            Base.metadata.create_all(legacy)
            columnas = {c["name"] for c in inspect(legacy).get_columns("game_sessions")}
            self.assertTrue({"docente_id", "cuestionario_id", "titulo", "materia", "preguntas_json",
                             "tiempo_por_pregunta", "permitir_invitados", "iniciado_en", "terminado_en"} <= columnas)
            tablas = set(inspect(legacy).get_table_names())
            self.assertTrue({"cuestionarios", "preguntas_cuestionario", "participaciones_juego", "respuestas_juego"} <= tablas)
            with legacy.connect() as c:
                self.assertEqual(c.execute(text("SELECT creado_por FROM game_sessions")).scalar(), "admin")
        finally:
            legacy.dispose()
