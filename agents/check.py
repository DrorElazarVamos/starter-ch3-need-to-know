import os
from dotenv import load_dotenv
from openai import OpenAI, PermissionDeniedError

load_dotenv()
key = os.environ.get("TF_API_KEY")
model = os.environ.get("TF_MODEL")
print("key loaded:", bool(key), "| model:", repr(model))

client = OpenAI(base_url="https://api.tokenfactory.nebius.com/v1/", api_key=key)

try:
    print("models:", [m.id for m in client.models.list()][:10])
except Exception as e:
    print("models.list failed:", e)

try:
    r = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "Hello!"}],
        temperature=0.6,
    )
    print(r.choices[0].message.content)
except PermissionDeniedError as e:
    print("403 body:", e.response.text)