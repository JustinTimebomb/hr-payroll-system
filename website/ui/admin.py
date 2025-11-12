from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .forms import CustomUserCreationForm, CustomUserChangeForm
from .models import (
    CustomUser, Personnel, Department, Position, Shift,
    StatutoryContribution, Event, Holiday, Attendance,
    BiometricDevice, BiometricEvent
)

class CustomUserAdmin(UserAdmin):
    add_form = CustomUserCreationForm
    form = CustomUserChangeForm
    model = CustomUser
    list_display = ['username', 'first_name', 'last_name', 'role', 'is_staff']

    # Define custom fieldsets to match the CustomUser model
    fieldsets = (
        (None, {'fields': ('username', 'password')}),
        ('Personal info', {'fields': ('first_name', 'last_name')}),
        ('Permissions', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Role Information', {'fields': ('role',)}),
        ('Important dates', {'fields': ('created_at',)}),
    )

    # Define custom add_fieldsets for the user creation form
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('username', 'first_name', 'last_name', 'role', 'password', 'password2'),
        }),
    )

    # Make created_at readonly
    readonly_fields = ('created_at',)

# Custom admin for BiometricDevice
class BiometricDeviceAdmin(admin.ModelAdmin):
    list_display = ['name', 'ip_address', 'port', 'is_active', 'last_poll_at']
    list_filter = ['is_active']
    search_fields = ['name', 'ip_address']

# Custom admin for BiometricEvent
class BiometricEventAdmin(admin.ModelAdmin):
    list_display = ['card_number', 'personnel', 'verified', 'event_time', 'device', 'processed']
    list_filter = ['verified', 'processed', 'device', 'event_time']
    search_fields = ['card_number', 'pin', 'personnel__name']
    readonly_fields = ['created_at']
    date_hierarchy = 'event_time'

# Register all models with the admin site
admin.site.register(CustomUser, CustomUserAdmin)
admin.site.register(Personnel)
admin.site.register(Department)
admin.site.register(Position)
admin.site.register(Shift)
admin.site.register(StatutoryContribution)
admin.site.register(Event)
admin.site.register(Holiday)
admin.site.register(Attendance)
admin.site.register(BiometricDevice, BiometricDeviceAdmin)
admin.site.register(BiometricEvent, BiometricEventAdmin)

