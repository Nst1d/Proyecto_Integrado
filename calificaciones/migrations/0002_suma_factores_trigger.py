"""Impide en la base que la suma de factores 8 a 19 supere 1 (C11 p.7, p.13).

El control es diferido: se evalúa al confirmar la transacción, para permitir
reordenar valores entre columnas dentro de una misma operación. El bloqueo de
la calificación evita que dos transacciones simultáneas superen el límite.
"""
from django.db import migrations

CREAR_FUNCION = """
CREATE FUNCTION calificaciones_validar_suma_factores() RETURNS trigger
LANGUAGE plpgsql
SET search_path FROM CURRENT
AS $$
DECLARE
    ids uuid[] := '{}';
    afectada uuid;
    suma numeric;
BEGIN
    IF TG_OP IN ('INSERT', 'UPDATE') THEN
        ids := ids || NEW.calificacion_id;
    END IF;
    IF TG_OP IN ('UPDATE', 'DELETE') THEN
        ids := ids || OLD.calificacion_id;
    END IF;

    -- Orden fijo para evitar bloqueos cruzados.
    FOR afectada IN SELECT DISTINCT u FROM unnest(ids) AS u ORDER BY u
    LOOP
        PERFORM 1 FROM calificaciones_calificacion
            WHERE id = afectada FOR NO KEY UPDATE;

        SELECT COALESCE(SUM(factor), 0) INTO suma
            FROM calificaciones_detallefactor
            WHERE calificacion_id = afectada AND columna BETWEEN 8 AND 19;

        IF suma > 1 THEN
            RAISE EXCEPTION
                'La suma de factores 8 a 19 es % y no puede superar 1', suma
                USING ERRCODE = 'check_violation',
                      CONSTRAINT = 'detalle_suma_factores_maxima';
        END IF;
    END LOOP;
    RETURN NULL;
END;
$$;
"""

CREAR_TRIGGER = """
CREATE CONSTRAINT TRIGGER detalle_suma_factores_maxima
AFTER INSERT OR UPDATE OR DELETE ON calificaciones_detallefactor
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION calificaciones_validar_suma_factores();
"""


class Migration(migrations.Migration):

    dependencies = [
        ('calificaciones', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[CREAR_FUNCION, CREAR_TRIGGER],
            reverse_sql=[
                'DROP TRIGGER detalle_suma_factores_maxima '
                'ON calificaciones_detallefactor;',
                'DROP FUNCTION calificaciones_validar_suma_factores();',
            ],
        ),
    ]
