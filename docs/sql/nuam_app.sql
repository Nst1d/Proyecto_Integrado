-- Rol de ejecución de NUAM con mínimo privilegio.
--
-- NO EJECUTADO NI PROBADO. Requiere autorización: ver docs/12_plan_cierre.md.
--
-- Se ejecuta con el dueño de las tablas (postgres). No contiene contraseña:
-- después se asigna a mano, sin guardarla en archivos del proyecto:
--     ALTER ROLE nuam_app LOGIN PASSWORD '...';
--
-- La aplicación usa este rol; las migraciones y `cargar_demo` siguen usando
-- postgres. Cada migración que cree tablas exige actualizar este archivo.

BEGIN;

CREATE ROLE nuam_app
    NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;

GRANT USAGE ON SCHEMA public TO nuam_app;

-- Solo lectura.
GRANT SELECT ON
    auth_group,
    auth_group_permissions,
    auth_permission,
    auth_user_user_permissions,
    calificaciones_instrumento,
    django_content_type,
    django_migrations
TO nuam_app;

-- Auditoría de solo inserción: sin UPDATE, DELETE ni TRUNCATE.
GRANT SELECT, INSERT ON
    auditoria_auditoria,
    django_admin_log,
    calificaciones_eventocapital
TO nuam_app;

-- La eliminación de calificaciones es lógica: no se concede DELETE.
GRANT SELECT, INSERT, UPDATE ON
    auth_user,
    cuentas_corredora,
    cuentas_perfil,
    calificaciones_calificacion,
    calificaciones_detallefactor,
    cargas_cargacsv,
    cargas_filacarga
TO nuam_app;

-- Grupos de un usuario (se cambian desde /admin).
GRANT SELECT, INSERT, DELETE ON auth_user_groups TO nuam_app;

-- Sesiones y registros técnicos del bloqueo de accesos.
GRANT SELECT, INSERT, UPDATE, DELETE ON
    django_session,
    axes_accessattempt,
    axes_accessattemptexpiration,
    axes_accessfailurelog,
    axes_accesslog
TO nuam_app;

GRANT USAGE, SELECT ON SEQUENCE
    auth_user_id_seq,
    auth_user_groups_id_seq,
    axes_accessattempt_id_seq,
    axes_accessfailurelog_id_seq,
    axes_accesslog_id_seq,
    cargas_filacarga_id_seq,
    django_admin_log_id_seq
TO nuam_app;

COMMIT;

-- Comprobación (todo debe devolver false):
-- SELECT has_table_privilege('nuam_app', 'auditoria_auditoria', p)
--   FROM unnest(ARRAY['UPDATE', 'DELETE', 'TRUNCATE']) AS p;
--
-- Reversión:
-- DROP OWNED BY nuam_app;
-- DROP ROLE nuam_app;
