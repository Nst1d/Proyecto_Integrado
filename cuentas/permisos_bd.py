"""Permisos que declara docs/sql/nuam_app.sql para el rol de ejecución."""
import re

from django.conf import settings

ARCHIVO = 'docs/sql/nuam_app.sql'
PRIVILEGIOS = (
    'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'TRUNCATE', 'REFERENCES',
    'TRIGGER')


def sentencias():
    """El script sin comentarios."""
    texto = (settings.BASE_DIR / ARCHIVO).read_text(encoding='utf-8')
    return re.sub(r'--[^\n]*', '', texto)


def esperados():
    """{tabla: privilegios} según los GRANT sobre tablas."""
    permisos = {}
    for privilegios, tablas in re.findall(
            r'GRANT ([A-Z, ]+?) ON\s+([a-z_,\s]+?)\s+TO nuam_app',
            sentencias()):
        for tabla in re.findall(r'[a-z_]+', tablas):
            permisos.setdefault(tabla, set()).update(
                re.findall(r'[A-Z]+', privilegios))
    return permisos


def diferencias(cursor, rol):
    """Compara los permisos efectivos del rol con los declarados. Solo lee."""
    declarados = esperados()
    cursor.execute(
        "select c.relname, p, has_table_privilege(%s, c.oid, p) "
        'from pg_class c join pg_namespace n on n.oid = c.relnamespace '
        'cross join unnest(%s::text[]) p '
        "where n.nspname = 'public' and c.relkind in ('r','p','v','m') "
        'order by 1, 2', [rol, list(PRIVILEGIOS)])
    efectivos = {}
    for tabla, privilegio, tiene in cursor.fetchall():
        efectivos.setdefault(tabla, set())
        if tiene:
            efectivos[tabla].add(privilegio)
    problemas = []
    for tabla in sorted(set(declarados) | set(efectivos)):
        real = efectivos.get(tabla)
        debido = declarados.get(tabla, set())
        if real is None:
            problemas.append(f'{tabla}: no existe')
        elif real != debido:
            problemas.append(
                f'{tabla}: sobran {sorted(real - debido)},'
                f' faltan {sorted(debido - real)}')
    cursor.execute(
        'select rolsuper or rolcreaterole or rolcreatedb or rolreplication '
        'or rolbypassrls from pg_roles where rolname = %s', [rol])
    if cursor.fetchone()[0]:
        problemas.append(f'{rol}: tiene atributos de administración')
    cursor.execute(
        "select has_schema_privilege(%s, 'public', 'CREATE')", [rol])
    if cursor.fetchone()[0]:
        problemas.append('puede crear objetos en el esquema public')
    cursor.execute(
        'select r.rolname from pg_auth_members a '
        'join pg_roles r on r.oid = a.roleid '
        'join pg_roles m on m.oid = a.member where m.rolname = %s', [rol])
    problemas += [f'es miembro de {fila[0]}' for fila in cursor.fetchall()]
    return len(declarados), problemas
