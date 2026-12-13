


import ollama

response = ollama.chat(
    model="llama3.2:3b",
    messages=[
        {
            "role": "user",
            "content": "Explain CPU cores and CPU threads in simple language."
        }
    ]
)

print("\n===== OLLAMA RESPONSE =====")
print(response["message"]["content"])
