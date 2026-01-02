import requests
import json

url = "http://localhost:8000/api/chat"
payload = {
    "chat_id": "test_chat",
    "messages": [
        {
            "id": 12345,
            "from": "user",
            "text": "Extract text and analyze this image: test.png"
        }
    ]
}

try:
    response = requests.post(url, json=payload, timeout=30)
    print(f"Status Code: {response.status_code}")
    print(json.dumps(response.json(), indent=2))
except Exception as e:
    print(f"Error: {e}")
