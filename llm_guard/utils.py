import requests
import logging
from decimal import Decimal
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from .models import Budget, UsageLog, LLMProvider
from .exceptions import BudgetExceededError, ProviderNotConfiguredError

logger = logging.getLogger(__name__)


# Approximate pricing per 1K tokens (in USD)
PROVIDER_PRICING = {
    'openai': {
        'gpt-4': {'prompt': 0.03, 'completion': 0.06},
        'gpt-4-turbo': {'prompt': 0.01, 'completion': 0.03},
        'gpt-4o': {'prompt': 0.005, 'completion': 0.015},
        'gpt-3.5-turbo': {'prompt': 0.0015, 'completion': 0.002},
        'gpt-3.5-turbo-0125': {'prompt': 0.0005, 'completion': 0.0015},
    },
    'anthropic': {
        'claude-3-opus': {'prompt': 0.015, 'completion': 0.075},
        'claude-3-sonnet': {'prompt': 0.003, 'completion': 0.015},
        'claude-3-haiku': {'prompt': 0.00025, 'completion': 0.00125},
        'claude-3.5-sonnet': {'prompt': 0.003, 'completion': 0.015},
    },
    'google': {
        'gemini-1.5-pro': {'prompt': 0.0035, 'completion': 0.0105},
        'gemini-1.5-flash': {'prompt': 0.000075, 'completion': 0.0003},
    }
}


def calculate_cost(provider_name, model, prompt_tokens, completion_tokens=0):
    """
    Calculate cost based on token usage.
    
    Args:
        provider_name: 'openai', 'anthropic', etc.
        model: Specific model name
        prompt_tokens: Number of input tokens
        completion_tokens: Number of output tokens
    
    Returns:
        Decimal: Total cost in USD
    """
    if provider_name not in PROVIDER_PRICING:
        logger.warning(f"Provider {provider_name} not found in pricing table")
        return Decimal('0')
    
    provider_pricing = PROVIDER_PRICING[provider_name]
    
    # Try exact match first
    pricing = provider_pricing.get(model)
    
    # Fall back to partial match
    if not pricing:
        for known_model, model_pricing in provider_pricing.items():
            if model.startswith(known_model):
                pricing = model_pricing
                break
    
    if not pricing:
        logger.warning(f"Model {model} not found in pricing for {provider_name}")
        return Decimal('0')
    
    prompt_cost = (prompt_tokens / 1000.0) * pricing['prompt']
    completion_cost = (completion_tokens / 1000.0) * pricing['completion']
    
    return Decimal(str(prompt_cost + completion_cost))


def get_or_create_provider(provider_name, api_base=''):
    """Get or create an LLM provider."""
    provider, created = LLMProvider.objects.get_or_create(
        name=provider_name,
        defaults={'api_base': api_base, 'is_active': True}
    )
    return provider


def check_budget(user, provider_name, estimated_tokens=0):
    """
    Check if user has remaining budget.
    
    Args:
        user: Django User instance
        provider_name: 'openai', 'anthropic', etc.
        estimated_tokens: Estimated tokens for upcoming request (optional)
    
    Returns:
        bool: True if allowed
    
    Raises:
        BudgetExceededError: If budget exceeded and action is 'block'
    """
    try:
        provider = LLMProvider.objects.get(name=provider_name, is_active=True)
    except LLMProvider.DoesNotExist:
        # Create provider automatically
        provider = get_or_create_provider(provider_name)
    
    try:
        budget = Budget.objects.get(user=user, provider=provider, is_active=True)
    except Budget.DoesNotExist:
        # No budget configured = allow all
        logger.debug(f"No budget configured for {user.email} - {provider_name}")
        return True
    
    daily_cost = UsageLog.get_daily_cost(user, provider)
    monthly_cost = UsageLog.get_monthly_cost(user, provider)
    
    # Convert to Decimal for comparison
    daily_cost_decimal = Decimal(str(daily_cost))
    monthly_cost_decimal = Decimal(str(monthly_cost))
    
    # Check daily limit
    if daily_cost_decimal >= budget.daily_limit:
        if budget.on_daily_limit == 'block':
            raise BudgetExceededError(
                message=f"Daily budget exceeded: ${daily_cost_decimal:.4f} / ${budget.daily_limit}",
                current_cost=daily_cost_decimal,
                limit=budget.daily_limit,
                user=user,
                provider=provider
            )
        elif budget.on_daily_limit == 'notify':
            _send_limit_alert(budget, 'daily', daily_cost_decimal, budget.daily_limit)
    
    # Check monthly limit
    if monthly_cost_decimal >= budget.monthly_limit:
        if budget.on_monthly_limit == 'block':
            raise BudgetExceededError(
                message=f"Monthly budget exceeded: ${monthly_cost_decimal:.4f} / ${budget.monthly_limit}",
                current_cost=monthly_cost_decimal,
                limit=budget.monthly_limit,
                user=user,
                provider=provider
            )
        elif budget.on_monthly_limit == 'notify':
            _send_limit_alert(budget, 'monthly', monthly_cost_decimal, budget.monthly_limit)
    
    # Check threshold notifications
    _check_threshold_alerts(budget, daily_cost_decimal, monthly_cost_decimal)
    
    return True


def _check_threshold_alerts(budget, daily_cost, monthly_cost):
    """Send alerts if usage exceeds notification threshold."""
    daily_percent = (daily_cost / budget.daily_limit * 100) if budget.daily_limit > 0 else 0
    monthly_percent = (monthly_cost / budget.monthly_limit * 100) if budget.monthly_limit > 0 else 0
    
    should_notify = False
    alert_type = None
    current_cost = None
    limit = None
    percent = None
    
    if daily_percent >= budget.notify_at_percent:
        should_notify = True
        alert_type = 'daily'
        current_cost = daily_cost
        limit = budget.daily_limit
        percent = daily_percent
    elif monthly_percent >= budget.notify_at_percent:
        should_notify = True
        alert_type = 'monthly'
        current_cost = monthly_cost
        limit = budget.monthly_limit
        percent = monthly_percent
    
    if should_notify:
        _send_threshold_alert(budget, alert_type, current_cost, limit, percent)


def _send_limit_alert(budget, period, current_cost, limit):
    """Send alert when budget limit is reached (for 'notify' action)."""
    subject = f"[Django LLM Guard] {period.title()} Limit Reached - {budget.user.email}"
    message = f"""
    User: {budget.user.email}
    Provider: {budget.provider.name}
    {period.title()} Cost: ${current_cost:.4f}
    {period.title()} Limit: ${limit:.4f}
    
    This is a notification only. Requests are still allowed based on current settings.
    """
    
    _send_notification(budget, subject, message)


def _send_threshold_alert(budget, period, current_cost, limit, percent):
    """Send alert when usage approaches the budget threshold."""
    subject = f"[Django LLM Guard] {percent:.0f}% of {period} budget used - {budget.user.email}"
    message = f"""
    User: {budget.user.email}
    Provider: {budget.provider.name}
    {period.title()} Cost: ${current_cost:.4f}
    {period.title()} Limit: ${limit:.4f}
    Usage: {percent:.1f}%
    
    You're approaching your budget limit.
    """
    
    _send_notification(budget, subject, message)


def _send_notification(budget, subject, message):
    """Send notification via email and/or webhook."""
    # Email notification
    if budget.notification_email:
        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@example.com'),
                recipient_list=[budget.notification_email],
                fail_silently=True,
            )
        except Exception as e:
            logger.error(f"Failed to send email notification: {e}")
    
    # Webhook notification
    if budget.notification_webhook:
        try:
            response = requests.post(
                budget.notification_webhook,
                json={
                    'event': 'budget_alert',
                    'user': budget.user.email,
                    'provider': budget.provider.name,
                    'subject': subject,
                    'message': message,
                    'timestamp': timezone.now().isoformat(),
                },
                timeout=5
            )
            response.raise_for_status()
        except Exception as e:
            logger.error(f"Failed to send webhook notification: {e}")


def log_usage(user, provider_name, model, prompt_tokens, completion_tokens,
              endpoint='', status='success', error_message='', request_id=''):
    """
    Log LLM API usage.
    
    Args:
        user: Django User instance
        provider_name: 'openai', 'anthropic', etc.
        model: Specific model used
        prompt_tokens: Number of input tokens
        completion_tokens: Number of output tokens
        endpoint: API endpoint called (optional)
        status: 'success', 'blocked', or 'error'
        error_message: Error details if status is 'error' or 'blocked'
        request_id: API request ID for tracking (optional)
    
    Returns:
        UsageLog instance or None if logging fails
    """
    try:
        provider = get_or_create_provider(provider_name)
        
        cost = calculate_cost(provider_name, model, prompt_tokens, completion_tokens)
        
        log_entry = UsageLog.objects.create(
            user=user,
            provider=provider,
            model_used=model,
            endpoint=endpoint,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            cost=cost,
            status=status,
            error_message=error_message,
            request_id=request_id,
        )
        
        logger.debug(f"Logged usage: {user.email} - {model} - ${cost:.6f}")
        return log_entry
        
    except Exception as e:
        logger.error(f"Failed to log usage: {e}")
        return None