# Django LLM Guard

Never wake up to a surprise AI bill again.

Track and control OpenAI, Anthropic, and Google AI costs per user.

## Features
- Daily and monthly budget limits per user
- Real-time cost tracking
- Email alerts at 80% usage
- Automatic blocking when limits reached

## Quick Start
pip install django-llm-guard

Add to INSTALLED_APPS:
'llm_guard'

python manage.py migrate llm_guard

## Usage
from llm_guard.decorators import track_llm_cost

@track_llm_cost(provider='openai', model='gpt-4')
def ask_ai(user, prompt):
    return openai.ChatCompletion.create(...)

## Requirements
- Django 3.2+
- Python 3.8+
- requests

## Support
kcollino39@gmail.com