from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ('Event Manager', {'fields': ('role', 'phone')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Event Manager', {'fields': ('email', 'role', 'phone')}),
    )
    list_display = ('username', 'email', 'role', 'is_active')
    list_filter = UserAdmin.list_filter + ('role',)
    search_fields = ('username', 'email')


@admin.action(description="Block selected users")
def block_users(modeladmin, request, queryset):
    queryset.exclude(pk=request.user.pk).update(is_active=False)


@admin.action(description="Activate selected users")
def activate_users(modeladmin, request, queryset):
    queryset.update(is_active=True)