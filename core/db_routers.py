"""Database router separating `torneos` (default) and `ranking_elo`."""


class ZonaCeroDatabaseRouter:
    """Route `ranking_elo` models to the `ranking_elo` database and all other apps to `default`."""

    elo_app_labels = {"ranking_elo"}

    def db_for_read(self, model, **hints):
        if model._meta.app_label in self.elo_app_labels:
            return "ranking_elo"
        return "default"

    def db_for_write(self, model, **hints):
        if model._meta.app_label in self.elo_app_labels:
            return "ranking_elo"
        return "default"

    def allow_relation(self, obj1, obj2, **hints):
        db1 = "ranking_elo" if obj1._meta.app_label in self.elo_app_labels else "default"
        db2 = "ranking_elo" if obj2._meta.app_label in self.elo_app_labels else "default"
        return db1 == db2

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if app_label in self.elo_app_labels:
            return db == "ranking_elo"
        return db == "default"
