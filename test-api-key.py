import requests
from config.settings import OPENROUTER_API_KEY, OPENROUTER_BASE_URL

# Test with Step 3.5 Flash
response = requests.post(
    url=OPENROUTER_BASE_URL,
    headers={
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    },
    json={
        "model": "openrouter/free",  # Free model!
        "messages": [
            {"role": "user", "content": "Generate a TDD overview for a Boomi Salesforce sync"}
        ],
        "max_tokens": 2000
    }
)
print(response.json())  
print(response.json()["choices"][0]["message"]["content"])