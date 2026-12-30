# Zona Cero — Sistema de Torneos de Tenis de Mesa (Django)

Sistema web full-stack en **Python + Django** para la gestión integral de torneos de tenis de mesa, con arquitectura de **doble base de datos** (`default` para torneos y `ranking_elo` para el sistema ELO) mediante `DATABASE_ROUTERS`, tema oscuro responsive móvil y **Modo Sapo** público sin cuenta.

---

## Requisitos
- Python 3.11+ (probado en Python 3.14.7 y Django 6.1.4)
- Opcional para producción: MySQL / MariaDB (`utf8mb4`) + `mysqlclient` o `PyMySQL`

---

## Instalación y configuración

1. **Activar el entorno virtual e instalar dependencias:**
   ```powershell
   .\env\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configurar variables de entorno (`.env`):**
   Copia `.env.example` como `.env` y genera una clave segura para `DJANGO_SECRET_KEY` (no existen claves por defecto en el código):
   ```powershell
   Copy-Item .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
   - **Modo desarrollo / local (doble SQLite):** deja `DB_ENGINE=sqlite` con `DB_TORNEOS_NAME=db_torneos.sqlite3` y `DB_ELO_NAME=db_ranking_elo.sqlite3`.
   - **Modo MySQL/MariaDB (`utf8mb4`):** configura `DB_ENGINE=mysql` y completa `DB_TORNEOS_*` y `DB_ELO_*` en `.env` (instalando `mysqlclient` o `PyMySQL`).

3. **Ejecutar migraciones en ambas bases de datos:**
   ```powershell
   python manage.py makemigrations
   python manage.py migrate --database=default
   python manage.py migrate --database=ranking_elo
   ```

4. **Crear el Admin Principal (sin contraseñas por defecto):**
   ```powershell
   python manage.py crear_admin_principal --username admin --email admin@zonacero.cl --nombre "Admin Principal" --institucion "Zona Cero"
   ```

5. **Iniciar el servidor de desarrollo:**
   ```powershell
   python manage.py runserver
   ```
   - **Modo Sapo (público):** `http://127.0.0.1:8000/publico/`
   - **Iniciar sesión:** `http://127.0.0.1:8000/login/`
   - **Registro de jugador:** `http://127.0.0.1:8000/registro/`
   - **Panel operativo:** `http://127.0.0.1:8000/`

---

## Pruebas automatizadas

Ejecuta la suite completa (cálculo ELO, posiciones y desempates, siembra ITTF para 1 a 30 grupos, flujos deportivos, doble BD, RBAC, sesión admin de 5 min y seguridad):

```powershell
python manage.py test torneo.tests --verbosity=2
```
