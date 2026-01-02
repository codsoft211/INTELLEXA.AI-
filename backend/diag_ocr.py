import requests
import json

url = "http://localhost:8000/api/chat"
payload = {
    "chat_id": "test_chat",
    "messages": [
        {
            "id": 12345,
            "from": "user",
            "text": "ocr image"
        }
    ]
}

try:
    response = requests.post(url, json=payload, timeout=30)
    print(f"Status Code: {response.status_code}")
    if response.status_code == 200:
        print(json.dumps(response.json(), indent=2))
    else:
        print(f"Response Body: {response.text}")
except Exception as e:
    print(f"Error: {e}")
