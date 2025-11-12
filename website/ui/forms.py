from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from .models import CustomUser, Event

# Form for creating a new user in the admin panel
class CustomUserCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = CustomUser
        # Extend the default fields to include custom fields
        fields = UserCreationForm.Meta.fields + ('first_name', 'last_name', 'role')

# Form for changing an existing user in the admin panel
class CustomUserChangeForm(UserChangeForm):
    password = None  # Exclude the password fields

    class Meta:
        model = CustomUser
        # Specifies the fields to display on the change form
        fields = ('username', 'first_name', 'last_name', 'role', 'is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')

# Form for user profile (if used elsewhere)
class UserProfileForm(forms.ModelForm):
    class Meta:
        model = CustomUser
        fields = ['first_name', 'last_name']

# Form for creating/editing calendar events
class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ['title', 'event_type', 'date']
        widgets = {
            'date': forms.DateInput(
                attrs={'type': 'date', 'class': 'form-control'}
            )
        }