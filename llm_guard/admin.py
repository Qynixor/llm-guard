from django.contrib import admin
from django.utils.html import format_html
from .models import LLMProvider, Budget, UsageLog


@admin.register(LLMProvider)
class LLMProviderAdmin(admin.ModelAdmin):
    list_display = ['name', 'api_base', 'is_active', 'created_at']
    list_filter = ['is_active']
    search_fields = ['name']
    list_editable = ['is_active']


@admin.register(Budget)
class BudgetAdmin(admin.ModelAdmin):
    list_display = [
        'user', 'provider', 'daily_limit', 'monthly_limit',
        'on_daily_limit', 'on_monthly_limit', 'is_active'
    ]
    list_filter = ['provider', 'is_active', 'on_daily_limit', 'on_monthly_limit']
    search_fields = ['user__email', 'user__username']
    list_editable = ['daily_limit', 'monthly_limit', 'is_active']


@admin.register(UsageLog)
class UsageLogAdmin(admin.ModelAdmin):
    list_display = [
        'timestamp', 'user', 'provider', 'model_used', 
        'total_tokens', 'cost', 'status'
    ]
    list_filter = ['provider', 'status', 'model_used', 'timestamp']
    search_fields = ['user__email', 'request_id']
    readonly_fields = [
        'user', 'provider', 'model_used', 'endpoint', 'prompt_tokens',
        'completion_tokens', 'total_tokens', 'cost', 'status', 
        'error_message', 'request_id', 'timestamp'
    ]
    date_hierarchy = 'timestamp'
    
    def has_add_permission(self, request):
        return False
    
    def has_change_permission(self, request, obj=None):
        return False