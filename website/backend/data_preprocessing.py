import json
import os
from pathlib import Path

# Global instance of the vector store
vector_store = None

class SimpleVectorStore:
    def __init__(self):
        self.documents = []

    def similarity_search(self, query, k=3):
        return self.documents[:k]

    def add_documents(self, docs):
        self.documents.extend(docs)

def initialize_vector_store():
    """Initialize a simple in-memory vector store"""
    global vector_store
    vector_store = SimpleVectorStore()
    print("Vector store initialized")

def get_vector_store():
    global vector_store
    if vector_store is None:
        initialize_vector_store()
    return vector_store
