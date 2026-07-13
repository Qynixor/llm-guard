from django.db import models
from django.conf import settings
from django.utils import timezone
from datetime import timedelta


class LLMProvider(models.Model):
    """Supported AI providers."""
    name = models.CharField(max_length=50, unique=True)
    api_base = models.URLField(help_text="Base URL for API calls", blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "LLM Provider"
        verbose_name_plural = "LLM Providers"
    
    def __str__(self):
        return self.name


class Budget(models.Model):
    """Budget configuration for users/teams."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE,
        related_name='llm_budgets'
    )
    provider = models.ForeignKey(
        LLMProvider, 
        on_delete=models.CASCADE,
        related_name='budgets'
    )
    
    # Budget limits (in USD)
    daily_limit = models.DecimalField(
        max_digits=10, 
        decimal_places=4, 
        default=5.00,
        help_text="Maximum USD per day"
    )
    monthly_limit = models.DecimalField(
        max_digits=10, 
        decimal_places=4, 
        default=50.00,
        help_text="Maximum USD per month"
    )
    
    # Actions when limit reached
    ACTION_CHOICES = [
        ('block', 'Block requests'),
        ('warn', 'Warn but allow'),
        ('notify', 'Notify only'),
    ]
    on_daily_limit = models.CharField(
        max_length=20, 
        choices=ACTION_CHOICES, 
        default='block',
        help_text="Action when daily limit reached"
    )
    on_monthly_limit = models.CharField(
        max_length=20, 
        choices=ACTION_CHOICES, 
        default='block',
        help_text="Action when monthly limit reached"
    )
    
    # Notifications
    notify_at_percent = models.IntegerField(
        default=80, 
        help_text="Notify when usage reaches this percentage"
    )
    notification_email = models.EmailField(
        blank=True,
        help_text="Email for budget alerts"
    )
    notification_webhook = models.URLField(
        blank=True,
        help_text="Webhook URL for budget alerts"
    )
    
    # Status
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Budget"
        verbose_name_plural = "Budgets"
        unique_together = ['user', 'provider']
    
    def __str__(self):
        return f"{self.user.email} - {self.provider.name}"


class UsageLog(models.Model):
    """Track every LLM API call."""
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.CASCADE,
        related_name='llm_usage_logs'
    )
    provider = models.ForeignKey(
        LLMProvider, 
        on_delete=models.CASCADE,
        related_name='usage_logs'
    )
    
    # Request details
    model_used = models.CharField(max_length=100)
    endpoint = models.CharField(max_length=200, blank=True)
    
    # Token counts
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    
    # Cost tracking (in USD)
    cost = models.DecimalField(max_digits=10, decimal_places=6, default=0)
    
    # Status
    STATUS_CHOICES = [
        ('success', 'Success'),
        ('blocked', 'Blocked by budget'),
        ('error', 'Error'),
    ]
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='success')
    error_message = models.TextField(blank=True)
    
    # Metadata
    request_id = models.CharField(max_length=100, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "Usage Log"
        verbose_name_plural = "Usage Logs"
        indexes = [
            models.Index(fields=['user', 'timestamp']),
            models.Index(fields=['user', 'provider', 'timestamp']),
            models.Index(fields=['status', 'timestamp']),
        ]
        ordering = ['-timestamp']
    
    def __str__(self):
        return f"{self.user.email} - {self.total_tokens} tokens - ${self.cost}"
    
    @classmethod
    def get_daily_cost(cls, user, provider, date=None):
        """Calculate total cost for a given day."""
        if date is None:
            date = timezone.now().date()
        
        start = timezone.make_aware(
            timezone.datetime.combine(date, timezone.datetime.min.time())
        )
        end = start + timedelta(days=1)
        
        result = cls.objects.filter(
            user=user,
            provider=provider,
            timestamp__gte=start,
            timestamp__lt=end,
            status='success'
        ).aggregate(total=models.Sum('cost'))
        
        return result['total'] or 0
    
    @classmethod
    def get_monthly_cost(cls, user, provider, year=None, month=None):
        """Calculate total cost for a given month."""
        now = timezone.now()
        year = year or now.year
        month = month or now.month
        
        result = cls.objects.filter(
            user=user,
            provider=provider,
            timestamp__year=year,
            timestamp__month=month,
            status='success'
        ).aggregate(total=models.Sum('cost'))
        
        return result['total'] or 0