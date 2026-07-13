# Django LLM Guard - Setup Guide

## 5-Minute Installation

### Step 1: Install
pip install django-llm-guard

### Step 2: Add to INSTALLED_APPS
INSTALLED_APPS = [
    'llm_guard',
]

### Step 3: Run Migrations
python manage.py migrate llm_guard

### Step 4: Create Provider in Admin
Django Admin → LLM Providers → Add:
- Name: openai
- Is active: Yes

### Step 5: Set Budget in Admin
Django Admin → Budgets → Add:
- User: select user
- Provider: openai
- Daily Limit: 5.00
- Monthly Limit: 50.00
- On Daily Limit: block
- On Monthly Limit: block

### Step 6: Add to Code
from llm_guard.decorators import track_llm_cost

@track_llm_cost(provider='openai', model='gpt-4')
def call_ai(user, prompt):
    return openai.ChatCompletion.create(...) 
