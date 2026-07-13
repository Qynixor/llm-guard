import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'demo_project.settings')
django.setup()

from django.contrib.auth import get_user_model
from llm_guard.decorators import track_llm_cost
from llm_guard.models import LLMProvider, Budget, UsageLog
from llm_guard.exceptions import BudgetExceededError

User = get_user_model()
user = User.objects.first()
provider, _ = LLMProvider.objects.get_or_create(
    name='openai',
    defaults={'api_base': 'https://api.openai.com', 'is_active': True}
)

# Set a very small budget for testing
budget, _ = Budget.objects.get_or_create(
    user=user,
    provider=provider,
    defaults={'daily_limit': 0.001, 'monthly_limit': 10.00}
)
budget.daily_limit = 0.001  # 0.1 cents
budget.save()

# Clear logs
UsageLog.objects.filter(user=user).delete()

print("=" * 50)
print("TEST 5: DECORATOR (CUSTOMER EXPERIENCE)")
print("=" * 50)

# Mock function that simulates an OpenAI call
@track_llm_cost(provider='openai', model='gpt-4')
def mock_openai_call(user, prompt):
    # This simulates what openai.ChatCompletion.create returns
    class MockResponse:
        usage = type('obj', (object,), {
            'prompt_tokens': 100,
            'completion_tokens': 50
        })
        id = 'mock-request-123'
    
    print(f"  → AI call executed for: {prompt[:30]}...")
    return MockResponse()

# Test 1: First call should work (under budget)
print("\nTest 1: First call (should succeed)")
try:
    response = mock_openai_call(user, "What is Django?")
    print("✅ First call succeeded")
except Exception as e:
    print(f"❌ First call failed: {e}")

# Check logs
log_count = UsageLog.objects.filter(user=user, status='success').count()
print(f"   Success logs: {log_count}")

# Test 2: This should exceed budget and block
print("\nTest 2: Second call (should be blocked - budget exceeded)")
try:
    response = mock_openai_call(user, "This should be blocked")
    print("❌ Second call should have been blocked!")
except BudgetExceededError as e:
    print(f"✅ Second call correctly blocked!")
    print(f"   Error: {e.message}")

# Check blocked logs
blocked_count = UsageLog.objects.filter(user=user, status='blocked').count()
print(f"   Blocked logs: {blocked_count}")

# Verify total logs
total_logs = UsageLog.objects.filter(user=user).count()
print(f"   Total logs: {total_logs}")

# Reset budget
budget.daily_limit = 1.00
budget.save()

print("\n" + "=" * 50)
if log_count == 1 and blocked_count == 1 and total_logs == 2:
    print("✅✅✅ ALL DECORATOR TESTS PASSED! ✅✅✅")
    print("\nYour package is READY TO SELL!")
else:
    print("❌ Some tests failed")

print("=" * 50) 
