from django.db import migrations

# Los nombres se fijan aquí para que la migración no cambie si cambia el código.
ROLES = ('Administrador', 'Corredor')


def crear_grupos(apps, schema_editor):
    Group = apps.get_model('auth', 'Group')
    for nombre in ROLES:
        Group.objects.using(schema_editor.connection.alias).get_or_create(
            name=nombre)


class Migration(migrations.Migration):

    dependencies = [
        ('auth', '0012_alter_user_first_name_max_length'),
        ('cuentas', '0001_initial'),
    ]

    operations = [
        # Al revertir no se borran los grupos: podrían tener usuarios.
        migrations.RunPython(crear_grupos, migrations.RunPython.noop),
    ]
