from functools import wraps
import logging
from .utils import check_budget, log_usage
from .exceptions import BudgetExceededError

logger = logging.getLogger(__name__)


def track_llm_cost(provider='openai', model='gpt-3.5-turbo'):
    """
    Decorator to track costs for any LLM call.
    
    The decorated function MUST accept a 'user' parameter (either as first 
    argument or as a keyword argument). This user will be used for budget
    tracking and cost attribution.
    
    The decorated function should return a response object that contains
    token usage information in the format expected by the provider.
    
    Usage:
        @track_llm_cost(provider='openai', model='gpt-4')
        def call_openai(user, prompt):
            return openai.ChatCompletion.create(
                model="gpt-4",
                messages=[{"role": "user", "content": prompt}]
            )
    
    Args:
        provider: LLM provider name ('openai', 'anthropic', etc.)
        model: Specific model being used
    
    Returns:
        Decorated function
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Extract user from args or kwargs
            user = _extract_user(args, kwargs)
            
            if user is None:
                logger.warning("No user found for LLM cost tracking. Call will not be tracked.")
                return func(*args, **kwargs)
            
            # Check budget before making call
            try:
                check_budget(user, provider)
            except BudgetExceededError as e:
                log_usage(
                    user=user,
                    provider_name=provider,
                    model=model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    endpoint=func.__name__,
                    status='blocked',
                    error_message=str(e)
                )
                raise
            
            # Make the actual API call
            try:
                result = func(*args, **kwargs)
                
                # Extract token usage from result
                prompt_tokens, completion_tokens, request_id = _extract_token_usage(result, provider)
                
                # Log successful usage
                log_usage(
                    user=user,
                    provider_name=provider,
                    model=model,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    endpoint=func.__name__,
                    status='success',
                    request_id=request_id
                )
                
                return result
                
            except Exception as e:
                # Log error but re-raise the exception
                log_usage(
                    user=user,
                    provider_name=provider,
                    model=model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    endpoint=func.__name__,
                    status='error',
                    error_message=str(e)
                )
                raise
                
        return wrapper
    return decorator


def with_budget_check(provider='openai'):
    """
    Simple decorator that only checks budget without tracking usage.
    Useful when you handle usage tracking separately or want to check
    budget before an operation that doesn't have token counts.
    
    Usage:
        @with_budget_check(provider='openai')
        def my_function(user, *args, **kwargs):
            # Budget already checked, safe to proceed
            return do_something()
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            user = _extract_user(args, kwargs)
            
            if user is None:
                logger.warning("No user found for budget check.")
                return func(*args, **kwargs)
            
            check_budget(user, provider)
            return func(*args, **kwargs)
            
        return wrapper
    return decorator


def _extract_user(args, kwargs):
    """Extract user from function arguments."""
    # Check kwargs first
    if 'user' in kwargs:
        return kwargs['user']
    
    # Check if first positional arg is a user object
    if args:
        first_arg = args[0]
        if hasattr(first_arg, 'email') and hasattr(first_arg, 'pk'):
            return first_arg
    
    return None


def _extract_token_usage(result, provider):
    """
    Extract token usage from LLM API response.
    
    Supports:
        - OpenAI format: result.usage.prompt_tokens, result.usage.completion_tokens
        - Anthropic format: result.usage.input_tokens, result.usage.output_tokens
        - Dictionary format for both
    """
    prompt_tokens = 0
    completion_tokens = 0
    request_id = ''
    
    try:
        # Handle object with attributes (OpenAI SDK)
        if hasattr(result, 'usage') and result.usage:
            prompt_tokens = getattr(result.usage, 'prompt_tokens', 0)
            completion_tokens = getattr(result.usage, 'completion_tokens', 0)
        
        # Handle Anthropic format
        elif hasattr(result, 'usage'):
            prompt_tokens = getattr(result.usage, 'input_tokens', 0)
            completion_tokens = getattr(result.usage, 'output_tokens', 0)
        
        # Handle dictionary response
        elif isinstance(result, dict):
            usage = result.get('usage', {})
            prompt_tokens = usage.get('prompt_tokens', usage.get('input_tokens', 0))
            completion_tokens = usage.get('completion_tokens', usage.get('output_tokens', 0))
        
        # Extract request ID if available
        if hasattr(result, 'id'):
            request_id = result.id
        elif isinstance(result, dict):
            request_id = result.get('id', '')
            
    except Exception as e:
        logger.warning(f"Could not extract token usage: {e}")
    
    return prompt_tokens, completion_tokens, request_id