import requests
import numpy as np
from pathlib import Path

OLLAMA = "http://localhost:11434"
EMBEDDING_MODEL = "nomic-embed-text"
CHAT_MODEL = "qwen2.5-coder:7b"

def embed_text(text: str) -> np.ndarray:
    """
    Embed text using the OLLAMA embedding model.

    Args:
        text (str): The text to embed.

    Returns:
        np.ndarray: The embedding vector.
    """
    response = requests.post(
        f"{OLLAMA}/api/embed",
        json={"model": EMBEDDING_MODEL, "input": text}
    )
    response.raise_for_status()
    return np.array(response.json()["embeddings"])

def ask_llm(prompt: str) -> str:
    """
    Ask the LLM a question and get a response.

    Args:
        prompt (str): The prompt to send to the LLM.
        chat_model (str): The model to use for the chat.

    Returns:
        str: The response from the LLM.
    """
    response = requests.post(
        f"{OLLAMA}/api/chat",
        json={"model": CHAT_MODEL, "stream": False, "messages": [{"role": "user", "content": prompt}]}
    )
    response.raise_for_status()
    return response.json()["message"]["content"]

chunks = []

for file in Path("docs").glob("*.md"):
    category = "general"
    current = []

    for line in file.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            if current:
                chunks.append({"category": category, "content": "\n".join(current).strip()})
                current = []
            category = line[3:].strip().lower()
        elif line.startswith("### "):
            if current:
                chunks.append({"category": category, "content": "\n".join(current).strip()})
            current = [line[4:].strip()]
        elif current:
            current.append(line)

    if current:
        chunks.append({"category": category, "content": "\n".join(current).strip()})

chunk_vectors = embed_text([chunk["content"] for chunk in chunks])
print(f"Embedded {len(chunks)} chunks into vectors of shape {chunk_vectors.shape}.")

def retrieve_relevant_chunks(query: str, top_k: int = 5) -> list:
    """
    Retrieve the most relevant chunks based on the query.

    Args:
        query (str): The query to search for.
        top_k (int): The number of top relevant chunks to return.

    Returns:
        list: A list of the most relevant chunks.
    """
    query_vector = embed_text([query])[0]
    scores = chunk_vectors @ query_vector / np.linalg.norm(chunk_vectors, axis=1) / np.linalg.norm(query_vector)
    return [chunks[i] for i in np.argsort(scores)[::-1][:top_k]]

while True:
    user_query = input("Enter your query (or 'exit' to quit): ")
    if user_query.lower() == "exit":
        break

    relevant_chunks = retrieve_relevant_chunks(user_query)
    context = "\n\n".join([f"Category: {chunk['category']}\nContent: {chunk['content']}" for chunk in relevant_chunks])
    print(f"Context:\n{context}\n")
    prompt = f"You are an automated job applying assistant. Answer in first person as if you were the job seeker who is applying for the job. Answer only using the provided context:\n\n if an answer cannot be found, say 'I don't know.'\n\n Context:\n{context}\n\nQuestion: {user_query}"
    
    answer = ask_llm(prompt)
    print(f"Answer: {answer}\n")