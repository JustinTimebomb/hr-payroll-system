class UserAuthRouter:
    """
    A router to control all database operations on models in the
    user_auth application.
    """
    route_app_labels = {'auth', 'contenttypes', 'sessions', 'admin', 'ui'}

    def db_for_read(self, model, **hints):
        """
        Attempts to read auth models go to user_auth.
        """
        if model._meta.app_label == 'ui' and model.__name__ == 'CustomUser':
            return 'user_auth'
        return 'default'

    def db_for_write(self, model, **hints):
        """
        Attempts to write auth models go to user_auth.
        """
        if model._meta.app_label == 'ui' and model.__name__ == 'CustomUser':
            return 'user_auth'
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        """
        Allow relations if a model in the auth app is involved.
        """
        if (
            obj1._meta.app_label == 'ui' and obj1.__class__.__name__ == 'CustomUser' or
            obj2._meta.app_label == 'ui' and obj2.__class__.__name__ == 'CustomUser'
        ):
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        Make sure the auth app only appears in the 'user_auth'
        database.
        """
        if app_label == 'ui' and model_name == 'customuser':
            return db == 'user_auth'
        return db == 'default'