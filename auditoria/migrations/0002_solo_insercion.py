"""La base rechaza UPDATE, DELETE y TRUNCATE sobre la auditoría.

El trigger es por sentencia (actúa aunque no afecte filas) y queda como
ENABLE ALWAYS, para que tampoco se omita con session_replication_role.

Límite conocido: el dueño de la tabla (hoy el rol postgres, que usa la
aplicación) puede desactivar o borrar el trigger. Antes de desplegar se
requiere el rol nuam_app, sin propiedad de la tabla y solo con SELECT e INSERT.
"""
from django.db import migrations

CREAR_FUNCION = """
CREATE FUNCTION auditoria_impedir_cambios() RETURNS trigger
LANGUAGE plpgsql
SET search_path FROM CURRENT
AS $$
BEGIN
    RAISE EXCEPTION
        'La auditoría es de solo inserción: operación % no permitida', TG_OP
        USING ERRCODE = 'restrict_violation',
              CONSTRAINT = 'auditoria_solo_insercion';
END;
$$;
"""

CREAR_TRIGGER = """
CREATE TRIGGER auditoria_solo_insercion
BEFORE UPDATE OR DELETE OR TRUNCATE ON auditoria_auditoria
FOR EACH STATEMENT EXECUTE FUNCTION auditoria_impedir_cambios();
"""

ACTIVAR_SIEMPRE = """
ALTER TABLE auditoria_auditoria
ENABLE ALWAYS TRIGGER auditoria_solo_insercion;
"""


class Migration(migrations.Migration):

    dependencies = [
        ('auditoria', '0001_initial'),
    ]

    operations = [
        migrations.RunSQL(
            sql=[CREAR_FUNCION, CREAR_TRIGGER, ACTIVAR_SIEMPRE],
            reverse_sql=[
                'DROP TRIGGER auditoria_solo_insercion '
                'ON auditoria_auditoria;',
                'DROP FUNCTION auditoria_impedir_cambios();',
            ],
        ),
    ]
