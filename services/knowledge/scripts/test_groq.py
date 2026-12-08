
from app.core.groq_client import (
    get_groq_client,
    GROQ_MODEL
)


client = get_groq_client()


response = client.chat.completions.create(

    model=GROQ_MODEL,

    messages=[
        {
            "role": "system",
            "content": "You are a helpful technical assistant."
        },
        {
            "role": "user",
            "content": "Explain RAG in two simple sentences."
        }
    ],

    temperature=0.2,

    max_completion_tokens=200
)


answer = response.choices[0].message.content

print("\nGROQ RESPONSE:")
print(answer)

print("\nModel used:", response.model)
