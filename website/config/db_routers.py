class UserAuthRouter:
    """
    A router to control database operations.
    - ui.CustomUser and related auth apps (auth, contenttypes, admin, sessions) go to 'user_auth'.
    - Other models (including other models in 'ui') go to 'default'.
    """
    auth_related_apps = {'auth', 'contenttypes', 'admin', 'sessions'}

    def _is_auth_model(self, model):
        if model._meta.app_label == 'ui' and model.__name__ == 'CustomUser':
            return True
        if model._meta.app_label in self.auth_related_apps:
            return True
        return False

    def db_for_read(self, model, **hints):
        """
        Reads for CustomUser and auth-related apps go to 'user_auth'.
        Others go to 'default'.
        """
        if self._is_auth_model(model):
            return 'user_auth'
        return 'default'

    def db_for_write(self, model, **hints):
        """
        Writes for CustomUser and auth-related apps go to 'user_auth'.
        Others go to 'default'.
        """
        if self._is_auth_model(model):
            return 'user_auth'
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        """
        Allow relations if both objects are destined for the same database.
        """
        db_obj1 = 'user_auth' if self._is_auth_model(obj1.__class__) else 'default'
        db_obj2 = 'user_auth' if self._is_auth_model(obj2.__class__) else 'default'
        if db_obj1 == db_obj2:
            return True
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        """
        - ui.customuser and auth_related_apps migrate to 'user_auth'.
        - Other 'ui' models and other apps migrate to 'default'.
        """
        is_custom_user_model = (app_label == 'ui' and model_name == 'customuser')
        is_auth_related_app = app_label in self.auth_related_apps

        if db == 'user_auth':
            return is_custom_user_model or is_auth_related_app
        elif db == 'default':
            # Don't migrate auth-related apps or ui.customuser to 'default'
            if is_custom_user_model or is_auth_related_app:
                return False
            # Allow other 'ui' models and other apps to migrate to 'default'
            return True
        return None