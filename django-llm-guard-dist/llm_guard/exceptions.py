class BudgetExceededError(Exception):
    """Raised when LLM call would exceed configured budget."""
    def __init__(self, message, current_cost=None, limit=None, user=None, provider=None):
        self.message = message
        self.current_cost = current_cost
        self.limit = limit
        self.user = user
        self.provider = provider
        super().__init__(message)


class ProviderNotConfiguredError(Exception):
    """Raised when LLM provider is not set up."""
    pass


class UsageLoggingError(Exception):
    """Raised when usage logging fails."""
    pass